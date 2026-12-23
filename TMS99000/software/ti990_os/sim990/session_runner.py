#!/usr/bin/env python3
"""Coordinated production monitor + owned lprip, shared runtime capture, v1.2.
Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
Remote headless Linux development; no Alpha/guest acceptance is implied.
The refactored helper retains its original preflight and launch safety checks.
"""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import types
import time

HELPER_SHA = '26b48ca34ed97c4a4a737cd7e5762ef77e6faf79418ce008b908a334881f5ccb'
CAPTURE_SHA = '5a36974f92855f633beafe567c90509bd19d546cc8dc7d55b4a52051ca41c8ea'
START_TIMEOUT = 20.0
DRAIN_TIMEOUT = 15.0
STOP_TIMEOUT = 10.0


class Refused(RuntimeError):
    pass


def need(ok, message):
    if not ok:
        raise Refused(message)


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def collector_datestamp():
    # UTC, including microseconds: no random prefix or non-date root name.
    return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')


def identity(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def fingerprint(path):
    """Stable read only, never an equality test against a promotion hash."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOATIME)
    try:
        first = os.fstat(fd)
        need(stat.S_ISREG(first.st_mode), 'not a regular fingerprint input: ' + str(path))
        h = hashlib.sha256()
        total = 0
        while total < first.st_size:
            data = os.read(fd, min(1024 * 1024, first.st_size - total))
            need(bool(data), 'input shrank during hashing: ' + str(path))
            h.update(data)
            total += len(data)
        need(identity(first) == identity(os.fstat(fd)) == identity(Path(path).lstat()),
             'input changed during hashing: ' + str(path))
        return dict(path=str(path), sha256=h.hexdigest(), bytes=total,
                    device=first.st_dev, inode=first.st_ino)
    finally:
        os.close(fd)


def private_directory(path, create=False):
    if create and not path.exists():
        path.mkdir(mode=0o700)
    st = path.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid()
         and stat.S_IMODE(st.st_mode) == 0o700 and path.resolve() == path,
         'directory must be owned, non-aliased and mode 0700; no chmod performed: ' + str(path))


def new_json(path, value):
    """New, per-session files only; no metadata/database replacement."""
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


def mount_guard(parent, spool_proof):
    """Bind the actual parent directory FD to the helper's proven spool mount."""
    need(parent.parent.resolve(strict=True) == parent.parent, 'aliased spool parent')
    probe = parent if parent.exists() else parent.parent
    if parent.exists():
        private_directory(parent)
    fd = os.open(probe, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = dict(line.split(':', 1) for line in Path(f'/proc/self/fdinfo/{fd}').read_text().splitlines())
        mid = int(info['mnt_id'].strip())
        proof = spool_proof['mount']
        need(mid == proof['mount_id'], 'collector parent is not on the verified spool FD mount')
        row = next(line for line in Path('/proc/self/mountinfo').read_text().splitlines()
                   if line.split()[0] == str(mid))
        before, after = row.split(' - ', 1)
        left, right = before.split(), after.split()
        options = set(left[5].split(',') + right[2].split(','))
        need(left[2] == proof['device'] and right[0] == 'ext4'
             and 'rw' in options and not options.intersection({'sync', 'dirsync', 'ro'}),
             'collector filesystem is not the verified writable asynchronous ext4 mount')
        import array
        flags = array.array('L', [0])
        request = (2 << 30) | (flags.itemsize << 16) | (ord('f') << 8) | 1
        fcntl.ioctl(fd, request, flags, True)
        need(not (flags[0] & (8 | 65536)), 'collector parent has sync/dirsync inode flags')
        return dict(mount_id=mid, device=left[2], options=sorted(options), inode_flags=hex(flags[0]))
    finally:
        os.close(fd)


def visible_processes(prefixes):
    found = []
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            if p.stat().st_uid != os.getuid() or int(p.name) == os.getpid():
                continue
            comm = (p / 'comm').read_text().strip().lower()
            if any(comm.startswith(name) for name in prefixes):
                found.append(dict(pid=int(p.name), comm=comm))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return found


def load_capture_library(path):
    """Load reviewed source bytes from the runtime, never an import-path fallback."""
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid()
         and st.st_nlink == 1 and not (st.st_mode & 0o022)
         and st.st_size <= 131072 and path.resolve(strict=True) == path,
         'unsafe capture module path')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(131073)
        need(identity(st) == identity(os.fstat(fd)) == identity(path.lstat())
             and len(data) == st.st_size, 'capture module changed while reading')
    finally:
        os.close(fd)
    need(hashlib.sha256(data).hexdigest() == CAPTURE_SHA,
         'capture module differs; no fallback or automatic repinning')
    module = types.ModuleType('sys300_capture')
    module.__file__ = str(path)
    exec(compile(data, str(path), 'exec'), module.__dict__)
    need(module.CAPTURE_API == 1, 'unsupported capture API')
    return module


class Paths:
    def __init__(self, home=None):
        self.home = Path.home() if home is None else Path(home)
        self.base = self.home / 'co-scientist-outputs'
        self.runtime = self.base / 'TI990 regen/host-reference-pristine-SYS300'
        self.helper = self.base / 'LP01-F1 closure and printer pace handover/LP01-restart-isolated-spool.py'
        self.disk = self.runtime / 'system.dsk'
        self.source = self.base / 'tmspool/lp01.out'
        self.collector_parent = self.base / 'tmspool/spoolripper'
        self.lprip = self.base / 'projectPurge/spoolripper/build/lprip/lprip'
        self.lpnative = self.lprip.with_name('lpnative')
        self.capture_module = self.runtime / 'sys300_capture.py'
        self.logs = self.runtime / 'sessions'


class Journal:
    def __init__(self, directory):
        self.path = directory
        self.stream = (directory / 'events.jsonl').open('x', encoding='utf-8')
        self.sequence = 0

    def emit(self, event, **fields):
        self.sequence += 1
        item = dict(seq=self.sequence, utc=utc(), monotonic_ns=time.monotonic_ns(), event=event, **fields)
        self.stream.write(json.dumps(item) + '\n')
        self.stream.flush()
        os.fsync(self.stream.fileno())

    def close(self):
        self.stream.close()


class Session:
    def __init__(self, paths=None):
        self.p = paths or Paths()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('LPRIP_')}
        self.service = None
        self.monitor = None
        self.root = None
        self.journal = None
        self.directory = None
        self.signals = []
        self.logging_errors = []

    def cleanup_event(self, event, **fields):
        try:
            self.journal.emit(event, **fields)
        except OSError as exc:
            self.logging_errors.append(str(exc))
            print('WARNING: cleanup event could not be recorded:', exc, file=sys.stderr)

    def check(self):
        need(fingerprint(self.p.helper)['sha256'] == HELPER_SHA, 'reviewed helper changed; no repinning')
        load_capture_library(self.p.capture_module)
        current = json.loads((self.p.runtime / 'CURRENT-BASELINE.json').read_text())
        if current.get('lp01_option_a_enabled') is True and current.get('lp01_wire_protocol') == 'lp01-framed-eoj/1':
            mode = 'framed-eoj'
        elif current.get('lp01_option_a_enabled') is False:
            mode = 'plain'
        else:
            raise Refused('baseline does not explicitly identify a supported LP01 mode; no guessing')
        need(not visible_processes(('lprip', 'lpnative')), 'existing same-user collector/adapter visible; no reuse or termination')
        bins = {}
        for name in ('lprip', 'lpnative'):
            path = getattr(self.p, name)
            need(path.is_file() and not path.is_symlink() and os.access(path, os.X_OK), 'missing reviewed-path executable: ' + str(path))
            bins[name] = fingerprint(path)
        result = subprocess.run([sys.executable, '-I', '-B', str(self.p.helper)],
                                capture_output=True, text=True, timeout=120)
        need(result.returncode == 0, 'existing preflight refused: ' + result.stderr.strip())
        original = json.loads(result.stdout)
        need(original['spool']['bytes'] == 0 and Path(original['spool']['target']) == self.p.source,
             'reviewed helper did not confirm the exact empty primary spool')
        need(Path(original['current_working_disk_before_restart']['path']) == self.p.disk,
             'reviewed helper selected another working disk')
        proof = mount_guard(self.p.collector_parent, original['spool'])
        need(not visible_processes(('lprip', 'lpnative')), 'collector appeared during preflight')
        return dict(schema='sim990/coordinated-preflight/1', utc=utc(), native_mode=mode,
                    baseline_history_head=current, existing_helper_preflight=original,
                    collector_binaries=bins, collector_mount=proof,
                    capture_module=fingerprint(self.p.capture_module))

    def status(self):
        result = subprocess.run([str(self.p.lprip), 'status', '--root', str(self.root), '--printer', 'LP01'],
                                env=self.env, capture_output=True, text=True, timeout=4)
        if result.returncode:
            return None
        value = json.loads(result.stdout)
        return value if isinstance(value, dict) else None

    def valid_status(self, value, mode, source):
        if not value or value.get('status') != 'READY' or value.get('fault'):
            return False
        n = value.get('native', {})
        return (value.get('input_mode') == 'native' and n.get('managed') is True
                and n.get('status') == 'FOLLOWING' and not n.get('fault')
                and n.get('native_mode') == mode and n.get('source') == str(self.p.source)
                and (n.get('source_device'), n.get('source_inode')) == (source['device'], source['inode'])
                and value.get('wire_protocol') == ('lp01-framed-eoj/1' if mode == 'framed-eoj' else 'native-plain/1'))

    def wait_ready(self, preflight):
        deadline = time.monotonic() + START_TIMEOUT
        source = preflight['existing_helper_preflight']['spool']
        while time.monotonic() < deadline:
            need(self.service.poll() is None, 'owned lprip exited before monitor startup')
            try:
                value = self.status()
            except (OSError, ValueError, subprocess.SubprocessError):
                value = None
            if self.valid_status(value, preflight['native_mode'], source):
                new_json(self.root / 'lprip-start-status.json', value)
                return value
            time.sleep(0.1)
        raise Refused('lprip not READY/FOLLOWING with the expected source identity and protocol; monitor not launched')

    def drain(self):
        deadline = time.monotonic() + DRAIN_TIMEOUT
        last = None
        while time.monotonic() < deadline and self.service.poll() is None:
            try:
                last = self.status()
                n = (last or {}).get('native', {})
                st = self.p.source.stat()
                caught = ((n.get('source_device'), n.get('source_inode')) == (st.st_dev, st.st_ino)
                          and n.get('native_captured_through') == st.st_size
                          and n.get('wire_buffered_bytes') == 0 and n.get('pending_native_bytes') == 0
                          and last.get('captured') == last.get('parsed'))
                if caught:
                    return last, True
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            time.sleep(0.1)
        return last, False

    def stop_owned_service(self):
        if self.service is None:
            return None
        if self.service.poll() is None:
            self.cleanup_event('lprip_stop_requested', pid=self.service.pid, signal='SIGTERM', forced_seal=False)
            self.service.send_signal(signal.SIGTERM)
        try:
            code = self.service.wait(timeout=STOP_TIMEOUT)
            self.cleanup_event('lprip_exit', pid=self.service.pid, returncode=code)
            return code
        except subprocess.TimeoutExpired:
            self.cleanup_event('lprip_stop_timeout', pid=self.service.pid, action='left_running_no_SIGKILL')
            return None

    def launch(self):
        need(os.isatty(0) and os.isatty(1), 'launch requires foreground terminal stdin/stdout')
        os.umask(0o077)
        lockfd = os.open(self.p.runtime / '.sim990-pristine-session.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            need(stat.S_ISREG(os.fstat(lockfd).st_mode), 'session lock is not regular')
            fcntl.flock(lockfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return self._locked_launch()
        finally:
            os.close(lockfd)

    def _locked_launch(self):
        capture_library = load_capture_library(self.p.capture_module)
        private_directory(self.p.logs, create=True)
        self.directory = capture_library.session_directory(self.p.runtime)
        self.journal = Journal(self.directory)
        j = self.journal
        result = dict(schema='sim990/coordinated-session/1', start_utc=utc(), state='INCOMPLETE',
                      session=str(self.directory), monitor_returncode=None, lprip_returncode=None,
                      baseline_database_modified=False, automatic_boot=False, guest_exit=None)
        new_json(self.directory / 'session-start.json', result)
        j.emit('session_start', pid=os.getpid(), runtime=str(self.p.runtime))
        print('SESSION:', self.directory, flush=True)
        before = None
        failed = None
        handles = []
        old_handlers = {}
        try:
            pre = self.check()
            new_json(self.directory / 'preflight.json', pre)
            before = pre['existing_helper_preflight']['current_working_disk_before_restart']
            result['primary_before'] = before
            result['native_mode'] = pre['native_mode']
            new_json(self.directory / 'baseline-history-head.json', pre['baseline_history_head'])
            private_directory(self.p.collector_parent, create=True)
            mount_guard(self.p.collector_parent, pre['existing_helper_preflight']['spool'])
            self.root = self.p.collector_parent / collector_datestamp()
            need(len(os.fsencode(str(self.root / '.run/collector-LP01.sock'))) <= 107, 'collector socket path too long; no alternate runtime chosen')
            self.root.mkdir(mode=0o700)  # Refuse collisions; never reuse a retained capture.
            result['collector_root'] = str(self.root)
            cmd = [str(self.p.lprip), 'serve', '--root', str(self.root), '--printers', 'LP01',
                   '--native-source', str(self.p.source), '--native-from', 'beginning', '--native-mode', pre['native_mode']]
            new_json(self.root / 'lprip-command.json', cmd)
            for name in ('lprip.stdout.log', 'lprip.stderr.log'):
                handles.append((self.root / name).open('xb'))
            self.service = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=handles[0], stderr=handles[1],
                                            env=self.env, start_new_session=True)
            j.emit('lprip_start', pid=self.service.pid, argv=cmd)
            self.wait_ready(pre)
            j.emit('lprip_ready', pid=self.service.pid, root=str(self.root), native_mode=pre['native_mode'])
            print('LPRIP ROOT:', self.root, flush=True)
            # The guarded helper records the actual simulator exactly once through
            # the shared runtime module, in this same session-record directory.
            monitor_cmd = [sys.executable, '-I', '-B', str(self.p.helper), '--launch',
                           '--capture-directory', str(self.directory)]
            new_json(self.directory / 'helper-command.json', monitor_cmd)
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                old_handlers[sig] = signal.signal(sig, lambda signum, frame: self.signals.append(signum))
            j.emit('monitor_start_requested', argv=monitor_cmd, automatic_input=False)
            self.monitor = subprocess.Popen(monitor_cmd, cwd=self.p.runtime)
            j.emit('monitor_helper_started', pid=self.monitor.pid, meaning='helper process, not proof of a capture, guest boot or monitor prompt')
            reported_fault = False
            while self.monitor.poll() is None:
                while self.signals:
                    sig = self.signals.pop(0)
                    j.emit('coordinator_signal_received', signal=signal.Signals(sig).name, guest_signal_forwarded=False)
                    print('\nSignal recorded; use Ctrl+E then q for an operator-controlled monitor exit.', flush=True)
                if self.service.poll() is not None and not reported_fault:
                    j.emit('lprip_unexpected_exit_while_monitor_active', returncode=self.service.returncode)
                    print('\nWARNING: collector exited; native capture remains. Stop the monitor manually and review.', flush=True)
                    reported_fault = True
                time.sleep(0.1)
            result['monitor_returncode'] = self.monitor.returncode
            j.emit('monitor_stop', pid=self.monitor.pid, returncode=self.monitor.returncode, guest_exit=None)
            capture_exit = json.loads((self.directory / 'capture-exit.json').read_text())
            need(isinstance(capture_exit, dict) and capture_exit.get('schema') == 'sys300/monitor-exit/1'
                 and capture_exit.get('status') == 'CAPTURE_PROCESS_EXITED', 'invalid monitor capture exit receipt')
            code = capture_exit['script_returncode']
            need(type(code) is int and (code if code >= 0 else 128 - code) == self.monitor.returncode,
                 'helper exit does not match the shared monitor capture receipt')
            result['monitor_capture_exit'] = capture_exit
        except (OSError, ValueError, KeyError, Refused, subprocess.SubprocessError) as exc:
            failed = str(exc)
            result['error'] = failed
            try:
                j.emit('session_error', error=failed)
            except OSError:
                pass
        finally:
            # Never terminate an active guest/capture to make cleanup look clean.
            monitor_alive = self.monitor is not None and self.monitor.poll() is None
            try:
                sim_alive = visible_processes(('sim990',))
            except OSError as exc:
                sim_alive = [{'inspection_error': str(exc)}]
            leave_service = monitor_alive or bool(sim_alive)
            result['monitor_still_running'] = monitor_alive
            result['visible_simulators_at_cleanup'] = sim_alive
            result['owned_lprip_left_running'] = False
            try:
                final, caught_up = None, False
                if self.service is not None and not leave_service:
                    try:
                        if self.service.poll() is None and self.monitor is not None:
                            final, caught_up = self.drain()
                        if final is not None:
                            new_json(self.root / 'lprip-final-status.json', final)
                    finally:
                        result['lprip_returncode'] = self.stop_owned_service()
                if self.service is not None and self.service.poll() is None:
                    result['owned_lprip_left_running'] = True
                    result['owned_lprip_pid'] = self.service.pid
                    print('WARNING: owned collector retained running; investigate PID', self.service.pid, flush=True)
                result['native_caught_up'] = caught_up
                result['transport_closed'] = bool(final and caught_up and final.get('status') == 'READY'
                    and not final.get('fault') and not final.get('native', {}).get('fault')
                    and final.get('unresolved_wire_bytes') == 0 and not final.get('held')
                    and all(final.get(name) == final.get('captured') for name in ('parsed', 'published', 'closed_through'))
                    and not final.get('aborts_this_session', 0) and not final.get('native', {}).get('aborts', 0)
                    and not final.get('input_pending') and final.get('partial_record_bytes') == 0
                    and not final.get('native', {}).get('pending_cr') and not final.get('native', {}).get('pending_page'))
                if before is not None and not leave_service:
                    result['primary_after'] = fingerprint(self.p.disk)
                    result['primary_bytes_changed'] = before['sha256'] != result['primary_after']['sha256']
                    result['native_capture_after'] = fingerprint(self.p.source)
                    j.emit('post_session_fingerprints', primary=result['primary_after'], native=result['native_capture_after'],
                           primary_bytes_changed=result['primary_bytes_changed'])
                ok = (failed is None and result['monitor_returncode'] == 0 and result['lprip_returncode'] == 0
                      and result['transport_closed'] and not leave_service and not result['owned_lprip_left_running']
                      and not self.logging_errors)
                result['state'] = 'HOST_SESSION_CLOSED' if ok else 'INCOMPLETE_OR_REVIEW_REQUIRED'
            except (OSError, ValueError, Refused, subprocess.SubprocessError) as exc:
                result['cleanup_error'] = str(exc)
                result['state'] = 'INCOMPLETE_OR_REVIEW_REQUIRED'
            finally:
                result['owned_lprip_left_running'] = self.service is not None and self.service.poll() is None
                if result['owned_lprip_left_running']:
                    result['owned_lprip_pid'] = self.service.pid
                while self.signals:
                    sig = self.signals.pop(0)
                    self.cleanup_event('coordinator_signal_received', signal=signal.Signals(sig).name,
                                       guest_signal_forwarded=False)
                if self.logging_errors:
                    result['logging_errors'] = self.logging_errors
                    result['state'] = 'INCOMPLETE_OR_REVIEW_REQUIRED'
                for sig, handler in old_handlers.items():
                    signal.signal(sig, handler)
                for stream in handles:
                    stream.close()
            result['end_utc'] = utc()
            try:
                new_json(self.directory / 'session-end.json', result)
                j.emit('session_end', state=result['state'], monitor_returncode=result['monitor_returncode'],
                       lprip_returncode=result['lprip_returncode'])
            finally:
                j.close()
        print('SESSION RESULT:', result['state'], '\nRECORDS:', self.directory, flush=True)
        if result['state'] == 'HOST_SESSION_CLOSED':
            return 0
        rc = result.get('monitor_returncode')
        return rc if isinstance(rc, int) and rc > 0 else 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    try:
        session = Session()
        if args.check:
            print(json.dumps(session.check(), indent=2))
            return 0
        return session.launch()
    except (OSError, ValueError, KeyError, Refused, subprocess.SubprocessError) as exc:
        print('STOP: coordinated session: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
