#!/usr/bin/env python3
"""Guarded native SPI / MPI negative probes on a private disposable SYS300.

NOT a date installer. No accepted replacement stream is provided. The optional
negative control requests a distinct word with intentionally wrong verification;
the clone is discarded regardless. Original media are never opened for writing.
Only bounded evidence is exported, not raw private captures or guest binaries.
Credits: Frederico Carlos Wilhelms; Dave Pitts / original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
import run_media_boot as boot
from dx10_image import Image, bounded_words, SIZE

TASKS = [(0x19, 'IDT', 'e8d4f372cc668f6ed1bc84206a621a78c376ee3e4e2726415f3aaf33cb3b7008', 0x846),
         (0x83, 'TINFO', 'a88a2c94196d5ee819deb27003f8ee967b6aee4a7860a810b863dfe05956688e', 0x1374)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path, required=True)
    p.add_argument('--expect-sha256', required=True)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--evidence', type=Path, required=True, help='New JSON file outside source project')
    p.add_argument('--base-port', type=int, default=24800)
    p.add_argument('--negative-verification', action='store_true')
    a = p.parse_args()
    image, rom, evidence = a.image.resolve(), a.rom.resolve(), a.evidence.resolve()
    if evidence.exists() or boot.PROJECT.parent.resolve() in evidence.parents:
        p.error('Evidence must be a NEW file outside CpuBoard')
    if not 1024 <= a.base_port <= 65532:
        p.error('Invalid base port')
    before = boot.sha(image)
    if before != a.expect_sha256 or boot.sha(rom) != boot.ROM_SHA or rom.stat().st_size != 1024:
        p.error('Input image or pinned ROM hash/size mismatch; no clone/host started')
    result = {'success': False, 'input_sha256': before, 'original_opened_for_write': False,
              'negative_verification_requested': a.negative_verification,
              'scope': 'Native address/readback and optional guard control; NOT date correction acceptance',
              'rom_sha256': boot.ROM_SHA, 'probes': [],
              'attribution': 'Frederico Carlos Wilhelms; Dave Pitts / original contributors; Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux'}
    try:
        with tempfile.TemporaryDirectory(prefix='dx10-native-probe-') as temp:
            work = Path(temp)
            disk = work / 'working.dsk'
            opener = gzip.open if image.suffix.lower() == '.gz' else open
            with opener(image, 'rb') as source, disk.open('xb') as dest:
                size = 0
                while chunk := source.read(1024 * 1024):
                    size += len(chunk)
                    if size > SIZE: raise ValueError('Expanded media too large')
                    dest.write(chunk)
            original = Image(disk, boot.sha(disk), 'SYS300')
            expected = []
            for task_id, name, sha, offset in TASKS:
                data, meta = original.task(task_id, sha)
                words = bounded_words(data, offset, 8)
                address = meta['link_origin'] + offset
                expected.append((name, address, words))
                result['probes'].append(dict(meta, name=name, task_offset=offset, native_address=address, expected_words=words))
            exe = work / 'sim990'
            command = ['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0',
                       '-I', str(boot.VENDOR), *[str(boot.VENDOR / (s + '.c')) for s in boot.SOURCES],
                       '-pthread', '-o', str(exe)]
            build = subprocess.run(command, capture_output=True, text=True)
            result['build_returncode'] = build.returncode
            result['legacy_warning_lines'] = len(build.stderr.splitlines())
            if build.returncode: raise RuntimeError('Fresh reference build failed: ' + build.stderr[-2000:])
            result['executable_sha256'] = boot.sha(exe)
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            source_hash = hashlib.sha256()
            for name in boot.SOURCES:
                source_hash.update(name.encode() + b'\0' + (boot.VENDOR / (name + '.c')).read_bytes())
            for header in sorted(boot.VENDOR.glob('*.h')):
                source_hash.update(header.name.encode() + b'\0' + header.read_bytes())
            result['compiled_c_and_headers_sha256'] = source_hash.hexdigest()
            result['probe_source_sha256'] = {name: boot.sha(Path(__file__).with_name(name)) for name in
                                             ['run_dx10_native_probe.py', 'dx10_image.py', 'run_media_boot.py']}
            # Private raw traffic is temporary, not exported with the evidence.
            with (work / 'trace.jsonl').open('w') as trace:
                s = None
                try:
                    s = boot.Session(exe, rom, work, 0, a.base_port, trace)
                    s.send(b'b d0\n', monitor=True, delay=.4)
                    s.wait_raw(lambda b: b'DX10 "D300 ' in b and b'SYSTEM IPL' in b)
                    s.send(b'\x1b[21~', delay=.2); s.send(b'!', delay=.4)
                    start = len(s.raw)
                    s.command('SVS', 'SHOW VOLUME STATUS')
                    s.fields(['SYS300', '', 'ST01', 'NO'])
                    markers = [b'VOLUME NAME: SYS300', b'DEVICE NAME: DS01', b'TILINE ADDRESS :     F800']
                    s.wait_raw(lambda b: all(n in b for n in markers), start)
                    result['runtime_identity'] = [n.decode() for n in markers]
                    for name, address, words in expected:
                        start = len(s.raw)
                        s.command('SPI', 'SHOW PROGRAM IMAGE')
                        s.fields(['SYS300.S$PROGA', 'ST01', 'T', name, f'>{address:04X}', '8'])
                        needle = (f'{address:04X}   ' + ' '.join(words)).encode()
                        s.wait_raw(lambda b: needle in b, start)
                        result['probes'][0 if name == 'IDT' else 1]['native_spi_verified'] = True
                    if a.negative_verification:
                        start = len(s.raw)
                        s.command('MPI', 'MODIFY PROGRAM IMAGE')
                        s.fields(['SYS300.S$PROGA', 'ST01', 'T', 'IDT', '>192E', '>FFFF', '>0833', '>0833', 'NO'])
                        raw = s.wait_raw(lambda b: b'0004  VERIFICATION ERROR' in b, start)
                        result['negative_control'] = {'address': '192E', 'actual': '07CF', 'verification': 'FFFF',
                                                      'requested': '0833', 'checksum': '0833',
                                                      'observed': '0004  VERIFICATION ERROR',
                                                      'warning': '0833 is a rejected control value, NOT an accepted correction'}
                        if b'NEW IMAGE:' in raw: raise RuntimeError('Unexpected modification report')
                finally:
                    if s is not None:
                        try: s.close()
                        finally:
                            if s.process.poll() is None:
                                s.process.terminate(); s.process.wait(timeout=4)
            closed = Image(disk, boot.sha(disk), 'SYS300')
            for task_id, name, sha, _ in TASKS:
                closed.task(task_id, sha)
            result['closed_complete_idt_tinfo_hashes_unchanged'] = True
            result['program_file_unchanged'] = original.records() == closed.records()
            if not result['program_file_unchanged']: raise RuntimeError('Program file changed during guard-only trial')
            result['success'] = True
    except Exception as error:
        result['error'] = str(error)
    finally:
        result['input_sha256_after'] = boot.sha(image)
        if result['input_sha256_after'] != before:
            result.update(success=False, error='Original input changed')
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'success': result['success'], 'error': result.get('error')}))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
