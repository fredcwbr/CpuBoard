#!/usr/bin/env python3
"""Build the reference host; boot/check a DISPOSABLE clone of one private DS300.

Only Python stdlib and GCC are required. No TI image/ROM is distributed here.
The original medium is never opened for writing. C1-only mode attaches NO C0.
Credits: Dave Pitts / sim990 contributors; Frederico Carlos Wilhelms media;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
from pathlib import Path
import argparse
import fcntl
import gzip
import hashlib
import json
import os
import pty
import re
import select
import shutil
import socket
import subprocess
import tempfile
import termios
import time

PROJECT = Path(__file__).resolve().parents[1]
VENDOR = PROJECT / 'software/ti990_os/sim990'
ROM_SHA = '3a9e977cff665e8235f0b0de5bbd99c9837c23030cfcf514e17a6655fea58d13'
DS300_BYTES = 238253328
SOURCES = ('sim990 simops simfops simeops simio simdsk simfpy simtape '
           'sim911 sim945 binloader screen ibmfloat').split()


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class Terminal:
    """Small 24x80 ANSI observation renderer, not a TI911 emulator."""
    def __init__(self):
        self.rows = [[' '] * 80 for _ in range(24)]
        self.y = self.x = 0
        self.esc = ''
        self.saved = (0, 0)

    def feed(self, data):
        for c in data.decode('latin1'):
            n = ord(c)
            if self.esc:
                self.esc += c
                if self.esc == '\x1b[':
                    continue
                if self.esc.startswith('\x1b['):
                    if not 64 <= n <= 126:
                        continue
                    seq = self.esc[2:-1]
                    try:
                        a = [int(x or 0) for x in seq.lstrip('?').split(';')]
                    except ValueError:
                        a = [0]
                    k = a[0] or 1
                    if c in 'Hf':
                        self.y = max(0, min(23, (a[0] or 1) - 1))
                        self.x = max(0, min(79, (a[1] if len(a) > 1 and a[1] else 1) - 1))
                    elif c == 'J':
                        if a[0] in (2, 3):
                            self.rows = [[' '] * 80 for _ in range(24)]
                        elif a[0] == 0:
                            self.rows[self.y][self.x:] = [' '] * (80 - self.x)
                            for j in range(self.y + 1, 24):
                                self.rows[j] = [' '] * 80
                    elif c == 'K':
                        if a[0] == 2:
                            self.rows[self.y] = [' '] * 80
                        elif a[0] == 0:
                            self.rows[self.y][self.x:] = [' '] * (80 - self.x)
                        elif a[0] == 1:
                            self.rows[self.y][:self.x + 1] = [' '] * (self.x + 1)
                    elif c == 'A': self.y = max(0, self.y - k)
                    elif c == 'B': self.y = min(23, self.y + k)
                    elif c == 'C': self.x = min(79, self.x + k)
                    elif c == 'D': self.x = max(0, self.x - k)
                    elif c == 's': self.saved = (self.y, self.x)
                    elif c == 'u': self.y, self.x = self.saved
                    self.esc = ''
                    continue
                if len(self.esc) == 2:
                    if c in '()#':
                        continue
                    if c == '7': self.saved = (self.y, self.x)
                    elif c == '8': self.y, self.x = self.saved
                self.esc = ''
                continue
            if c == '\x1b': self.esc = c
            elif c == '\r': self.x = 0
            elif c == '\n': self.linefeed()
            elif c == '\b': self.x = max(0, self.x - 1)
            elif c == '\t': self.x = min(79, 8 * (self.x // 8 + 1))
            elif 32 <= n < 127:
                if self.x >= 80:
                    self.x = 0
                    self.linefeed()
                self.rows[self.y][self.x] = c
                self.x += 1

    def linefeed(self):
        self.y += 1
        if self.y >= 24:
            self.rows.pop(0)
            self.rows.append([' '] * 80)
            self.y = 23

    def text(self):
        return '\n'.join(''.join(row).rstrip() for row in self.rows)


class Session:
    def __init__(self, executable, rom, work, slot, port, trace):
        self.trace = trace
        self.started = time.monotonic()
        self.term = Terminal()
        self.raw = bytearray()
        self.monitor = bytearray()
        self.vdt = None
        self.port = port
        self.snapshots = {}
        address, irq = (0xf800, 13) if slot == 0 else (0xf820, 12)
        # Existing vendor listeners may bind more broadly; the test client uses
        # loopback only. Refuse occupied ports rather than contact another host.
        for number in range(port, port + 4):
            with socket.socket() as check:
                check.bind(('0.0.0.0', number))
        cfg = ''.join(f'a v{i}/u >{0x100 + i * 0x20:X} 10 {port + i}\n' for i in range(4))
        cfg += ('a t0 >F980 11 NULL\na m0 >F880 9 NULL\n'
                'a p >180 14 printer.out\n'
                f'a d{slot} >{address:X} {irq} working.dsk\n')
        (work / 'session.cfg').write_text(cfg)
        self.master, slave = pty.openpty()

        def child_setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.process = subprocess.Popen(
            [str(executable), '-m', '10A', '-s', '512K', '-r', str(rom),
             '-c', 'session.cfg'], cwd=work, stdin=slave, stdout=slave,
            stderr=slave, preexec_fn=child_setup)
        os.close(slave)
        os.set_blocking(self.master, False)
        self.record('session', {'pid': self.process.pid, 'configuration': cfg})
        deadline = time.monotonic() + 8
        while self.vdt is None and time.monotonic() < deadline:
            self.pump(.1)
            if self.process.poll() is not None:
                self.close()
                raise RuntimeError('Simulator exited before terminal connected')
            try:
                self.vdt = socket.create_connection(('127.0.0.1', port), timeout=.1)
                self.vdt.setblocking(False)
            except OSError:
                self.vdt = None
        if self.vdt is None:
            self.close()
            raise RuntimeError('Terminal connection timeout')
        self.pump(.2)

    def record(self, kind, value):
        entry = {'elapsed_seconds': round(time.monotonic() - self.started, 6), 'kind': kind}
        if isinstance(value, bytes): entry['hex'] = value.hex()
        else: entry['value'] = value
        self.trace.write(json.dumps(entry) + '\n')
        self.trace.flush()

    def pump(self, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            readers = [self.master] + ([self.vdt] if self.vdt is not None else [])
            ready, _, _ = select.select(readers, [], [], min(.05, max(0, deadline - time.monotonic())))
            for reader in ready:
                try:
                    data = os.read(reader, 65536) if reader == self.master else reader.recv(65536)
                except (BlockingIOError, OSError):
                    continue
                if not data:
                    if reader != self.master:
                        self.vdt.close()
                        self.vdt = None
                    continue
                self.record('monitor_rx' if reader == self.master else 'terminal_rx', data)
                if reader == self.master: self.monitor.extend(data)
                else:
                    self.raw.extend(data)
                    self.term.feed(data)

    def send(self, data, monitor=False, delay=.18):
        self.record('monitor_tx' if monitor else 'terminal_tx', data)
        if monitor: os.write(self.master, data)
        else:
            if self.vdt is None: raise RuntimeError('Terminal disconnected')
            self.vdt.sendall(data)
        self.pump(delay)

    def text(self, value):
        for character in value.encode('ascii'):
            self.send(bytes([character]), delay=.08)

    def enter(self, value):
        self.text(value)
        self.send(b'\r', delay=.4)

    def command(self, code, title):
        # CMD can first leave a finished utility/viewer, discarding typed text.
        # Retry only opening the FORM; never resubmit a completed operation.
        for _ in range(3):
            self.send(b'\x1b[20~', delay=.4)
            self.enter(code)
            if title in self.term.text().split('\n', 4)[0:4]:
                return
            if title in '\n'.join(self.term.text().splitlines()[:4]):
                return
        raise RuntimeError(f'Expected {title!r} form; got:\n{self.term.text()}')

    def fields(self, values):
        for value in values:
            self.send(b'\x1b[23~', delay=.15)
            self.text(value)
            self.send(b'\r', delay=.4)
            last = next((line for line in reversed(self.term.text().splitlines()) if line.strip()), '')
            if re.search(r'\b(?:SVC ERROR|PARAMETER OUT OF RANGE|UNKNOWN COMMAND NAME)\b', last):
                raise RuntimeError(last)

    def wait_raw(self, predicate, offset=0, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if predicate(bytes(self.raw[offset:])):
                self.pump(.25)
                return bytes(self.raw[offset:])
            if self.process.poll() is not None:
                raise RuntimeError('Simulator exited during native check')
            self.pump(.1)
        raise RuntimeError('Native output timeout:\n' + self.term.text())

    def snapshot(self, label):
        self.snapshots[label] = self.term.text()
        self.record('screen', {'label': label, 'text': self.term.text()})

    def close(self):
        if self.process.poll() is None:
            self.send(b'\x05', monitor=True, delay=.15)
            self.send(b'q\n', monitor=True, delay=.15)
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=4)
                self.record('cleanup', 'Timed out; terminated isolated disposable host')
        self.pump(.05)
        if self.vdt is not None: self.vdt.close()
        os.close(self.master)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True, help='Private .DSK or .DSK.gz input; never modified')
    parser.add_argument('--expect-sha256', required=True, help='SHA256 of the supplied file, compressed if .gz')
    parser.add_argument('--rom', type=Path, required=True, help='Privately supplied archived 1024-byte /10 ROM')
    parser.add_argument('--boot-slot', type=int, choices=[0, 4], required=True)
    parser.add_argument('--expect-volume', required=True)
    parser.add_argument('--expect-system', default='D300')
    parser.add_argument('--base-port', type=int, default=24000)
    parser.add_argument('--rom-bootstrap', action='store_true', help='Compile existing USEDSKROM path instead of C bootstrap helper')
    parser.add_argument('--output-dir', type=Path, required=True, help='NEW private evidence directory outside the Git source project')
    args = parser.parse_args()
    image, rom, out = args.image.resolve(), args.rom.resolve(), args.output_dir.resolve()
    if PROJECT.parent.resolve() in out.parents or out == PROJECT.parent.resolve():
        raise SystemExit('Evidence must be outside the CpuBoard Git project')
    if not re.fullmatch(r'[A-Z0-9$]{1,8}', args.expect_volume):
        raise SystemExit('Expected volume must be 1..8 uppercase alphanumeric/$ characters')
    if not re.fullmatch(r'[A-Z0-9]{1,5}', args.expect_system):
        raise SystemExit('Expected system must be 1..5 uppercase alphanumeric characters')
    if not 1024 <= args.base_port <= 65532:
        raise SystemExit('Choose a base port from 1024 through 65532')
    original_sha = sha(image)
    if original_sha != args.expect_sha256.lower():
        raise SystemExit('Input SHA256 mismatch; no simulator started')
    if rom.stat().st_size != 1024 or sha(rom) != ROM_SHA:
        raise SystemExit('ROM size/SHA256 differs from the pinned archived /10 ROM')
    out.mkdir(parents=True, exist_ok=False)
    os.chmod(out, 0o700)
    result = {'success': False, 'input_file': str(args.image), 'input_sha256': original_sha,
              'input_read_only': True, 'boot_slot': args.boot_slot,
              'only_attached_disk_slot': args.boot_slot, 'other_disks_attached': False,
              'boot_route': 'existing USEDSKROM instruction path' if args.rom_bootstrap else 'reference C bootstrap helper',
              'rom_sha256': ROM_SHA, 'model': '10A', 'physical_memory_bytes': 524288,
              'expected_volume': args.expect_volume, 'expected_system': args.expect_system,
              'attribution': 'Academia Co-scientist / Academia.edu, GPT-6.1 Sol; Dave Pitts / sim990 contributors'}
    try:
        result['source_commit'] = subprocess.check_output(['git', '-C', str(PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
        source_hash = hashlib.sha256()
        for name in SOURCES:
            source_hash.update(name.encode() + b'\0' + (VENDOR / (name + '.c')).read_bytes())
        for path in sorted(VENDOR.glob('*.h')):
            source_hash.update(path.name.encode() + b'\0' + path.read_bytes())
        result['compiled_c_and_headers_sha256'] = source_hash.hexdigest()
        with tempfile.TemporaryDirectory(prefix='myti990-media-boot-') as temp:
            work = Path(temp)
            opener = gzip.open if image.suffix.lower() == '.gz' else open
            with opener(image, 'rb') as source, (work / 'working.dsk').open('xb') as target:
                count = 0
                while chunk := source.read(1024 * 1024):
                    count += len(chunk)
                    if count > DS300_BYTES: raise RuntimeError('Expanded image exceeds DS300 container size')
                    target.write(chunk)
            disk = work / 'working.dsk'
            if disk.stat().st_size != DS300_BYTES: raise RuntimeError('Wrong DS300 container length')
            with disk.open('rb') as f:
                header = f.read(16)
                label = f.read(8).decode('ascii').strip()
            if header != bytes.fromhex('00000323000000130000003d00000100'):
                raise RuntimeError('Not the expected DS300 803/19/61/256, zero-overhead header')
            if label != args.expect_volume: raise RuntimeError('Input volume label mismatch')
            result['expanded_image_sha256'] = sha(disk)
            flags = ['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-g', '-O0']
            if args.rom_bootstrap: flags.append('-DUSEDSKROM')
            executable = work / 'sim990'
            command = [*flags, '-I', str(VENDOR), *[str(VENDOR / (name + '.c')) for name in SOURCES], '-pthread', '-o', str(executable)]
            build = subprocess.run(command, capture_output=True, text=True)
            result['build_flags'] = flags[1:]
            result['build_returncode'] = build.returncode
            result['legacy_build_warning_lines'] = len(build.stderr.splitlines())
            if build.returncode:
                raise RuntimeError('Host build failed:\n' + build.stderr[-5000:])
            result['host_executable_sha256'] = sha(executable)
            with gzip.open(out / 'transactions.jsonl.gz', 'wt', encoding='utf8') as trace:
                session = None
                try:
                    session = Session(executable, rom, work, args.boot_slot, args.base_port, trace)
                    session.send(f'b d{args.boot_slot}\n'.encode(), monitor=True, delay=.4)
                    banner = re.compile(rb'DX10 "' + re.escape(args.expect_system.encode()) + rb'\s*" SYSTEM IPL')
                    session.wait_raw(lambda b: bool(banner.search(b)), seconds=12)
                    session.snapshot('IPL banner')
                    session.send(b'\x1b[21~', delay=.2)
                    session.send(b'!', delay=.4)
                    offset = len(session.raw)
                    session.command('SVS', 'SHOW VOLUME STATUS')
                    session.fields([args.expect_volume, '', 'ST01', 'NO'])
                    address = b'F800' if args.boot_slot == 0 else b'F820'
                    needles = [b'VOLUME NAME: ' + args.expect_volume.encode(), b'ADUS: 62045',
                               b'BYTES/ADU: 3840', b'CONTROLLER ERRORS : 0', b'DEVICE NAME: DS01',
                               b'TILINE ADDRESS :     ' + address]
                    observed = session.wait_raw(lambda b: all(n in b for n in needles), offset, seconds=15)
                    result['native_svs_verified_strings'] = [n.decode() for n in needles]
                    result['runtime_boot_drive'] = 'DS01'
                    result['runtime_tiline'] = address.decode()
                    session.snapshot('native SVS long form')
                    offset = len(session.raw)
                    session.command('CKD', 'CHECK DISK FOR CONSISTENCY')
                    session.fields(['DS01', 'ST01'])
                    observed = session.wait_raw(lambda b: b'0000 MULTIPLY ALLOCATED ADUS' in b, offset, seconds=35)
                    errors = [s.decode() for s in [b'BAD DIRECTORY', b'ALLOCATED BUT NOT USED', b'USED BUT NOT ALLOCATED'] if s in observed]
                    if errors: raise RuntimeError('Native CKD errors: ' + ', '.join(errors))
                    result['native_ckd_multiply_allocated_adus'] = 0
                    result['native_ckd_error_markers'] = errors
                    session.snapshot('native CKD completion')
                    result['success'] = True
                finally:
                    if session is not None:
                        result['screens'] = session.snapshots
                        session.close()
            result['closed_disposable_image_sha256'] = sha(disk)
    except Exception as error:
        result['error'] = str(error)
    finally:
        result['input_sha256_after'] = sha(image)
        if result['input_sha256_after'] != original_sha:
            result['success'] = False
            result['error'] = 'Original input changed unexpectedly'
        (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        os.chmod(out / 'result.json', 0o600)
        if (out / 'transactions.jsonl.gz').exists(): os.chmod(out / 'transactions.jsonl.gz', 0o600)
    print(json.dumps({k: v for k, v in result.items() if k != 'screens'}, indent=2))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
