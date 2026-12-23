"""Reusable monitor recording, installed in the main SYS300 runtime.
Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
Remote headless Linux. TI, Dave Pitts and original contributor credits retained.
This library records activity; it does not clone, isolate, boot, or approve it.
Callers remain responsible for preflight, foreground TTY and launch locking.
"""
import datetime as dt
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys

CAPTURE_API = 1


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _directory(path, private=False):
    path = Path(path)
    st = path.lstat()
    if (not path.is_absolute() or path.resolve(strict=True) != path
            or not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid()
            or (private and stat.S_IMODE(st.st_mode) != 0o700)):
        raise ValueError('capture directory must be owned, non-aliased' +
                         (' and mode 0700: ' if private else ': ') + str(path))
    return path


def session_directory(runtime, directory=None):
    """Create a fresh log directory, or validate one reserved by a coordinator.

    The optional directory must be an existing direct child of runtime/sessions.
    It is not an alternative machine runtime and cannot redirect media.
    """
    runtime = _directory(runtime)
    parent = runtime / 'sessions'
    if not parent.exists() and not parent.is_symlink():
        parent.mkdir(mode=0o700)
    _directory(parent, private=True)
    if directory is None:
        stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        directory = parent / ('session-' + stamp)
        directory.mkdir(mode=0o700)  # No reuse, random fallback or chmod.
    else:
        directory = Path(directory)
        if directory.parent != parent:
            raise ValueError('capture directory must be a direct child of ' + str(parent))
    return _directory(directory, private=True)


def new_json(path, value):
    """Exclusive creation; never replace an earlier receipt."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


class MonitorCapture:
    """One util-linux script recorder, with launch/start/exit receipts.

    start() returns its Popen child for caller supervision. wait() records the
    observed process exit; finish() can instead be called after caller waiting.
    No method sends guest input, signals, boot keys, report cuts or timeouts.
    """
    def __init__(self, runtime, directory=None):
        self.runtime = _directory(runtime)
        self.directory = session_directory(self.runtime, directory)
        self.child = None

    def start(self, argv, receipt, *, script):
        if self.child is not None:
            raise ValueError('this recorder has already started')
        if (not argv or any(not isinstance(a, str) or '\0' in a for a in argv)
                or not Path(script).is_absolute()):
            raise ValueError('explicit argv and absolute script executable required')
        names = ('capture-reservation.json', 'pre-launch.json', 'command.txt',
                 'monitor.input', 'monitor.output', 'monitor.timing',
                 'monitor-command.json', 'capture-start.json', 'capture-exit.json',
                 'capture-start-failure.json')
        if any((self.directory / name).exists() or (self.directory / name).is_symlink() for name in names):
            raise ValueError('capture artifacts already exist; no reuse or overwrite')
        # The exclusive reservation also prevents two helpers claiming one directory.
        # It deliberately survives failure as incomplete evidence.
        new_json(self.directory / 'capture-reservation.json',
                 dict(schema='sys300/capture-reservation/1', utc=utc(), pid=os.getpid()))
        command_text = 'exec ' + shlex.join(argv)
        launch = dict(receipt)
        launch.update(status='LAUNCH_INTENT_NOT_PROOF_OF_RUNNING_HOST',
                      capture_directory=str(self.directory), cwd=str(self.runtime),
                      argv=list(argv), guest_exit=None,
                      limits='Launch intent only, not monitor-prompt or guest-success evidence. '
                             'Normal production use can modify the active working disk. '
                             'No automatic guest input, test print, trace, clone or isolation.')
        new_json(self.directory / 'pre-launch.json', launch)
        fd = os.open(self.directory / 'command.txt', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(command_text + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        for name in ('monitor.input', 'monitor.output', 'monitor.timing'):
            fd = os.open(self.directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        command = [str(script), '--quiet', '--flush', '--return',
                   '--log-in', str(self.directory / 'monitor.input'),
                   '--log-out', str(self.directory / 'monitor.output'),
                   '--log-timing', str(self.directory / 'monitor.timing'),
                   '--command', command_text]
        new_json(self.directory / 'monitor-command.json', command)
        print('CAPTURE:', self.directory, flush=True)
        try:
            self.child = subprocess.Popen(command, cwd=self.runtime)
        except OSError as exc:
            new_json(self.directory / 'capture-start-failure.json',
                     dict(utc=utc(), error=str(exc), guest_exit=None))
            raise
        new_json(self.directory / 'capture-start.json',
                 dict(schema='sys300/monitor-start/1', utc=utc(), pid=self.child.pid,
                      status='CAPTURE_PROCESS_STARTED_NOT_PROOF_OF_GUEST_BOOT', guest_exit=None))
        return self.child

    def finish(self):
        if self.child is None or self.child.poll() is None:
            raise ValueError('cannot record exit before observing the capture child exit')
        for name in ('monitor.input', 'monitor.output', 'monitor.timing'):
            fd = os.open(self.directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_nlink != 1:
                    raise ValueError('capture log is not an owned single-link regular file')
                os.fsync(fd)
            finally:
                os.close(fd)
        rc = self.child.returncode
        new_json(self.directory / 'capture-exit.json',
                 dict(schema='sys300/monitor-exit/1', utc=utc(), pid=self.child.pid,
                      script_returncode=rc, status='CAPTURE_PROCESS_EXITED', guest_exit=None))
        return rc if rc >= 0 else 128 - rc

    def wait(self):
        if self.child is None:
            raise ValueError('capture not started')
        while True:
            try:
                self.child.wait()
                break
            except KeyboardInterrupt:
                print('\nWrapper interrupted; no additional signal sent. Waiting for capture process.',
                      file=sys.stderr)
        return self.finish()
