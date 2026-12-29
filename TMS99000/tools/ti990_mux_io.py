"""Bounded W2 PTY I/O and exclusive resource lifetime, without USB reconnect/replay.

Only the mux owner calls these methods. Client PTYs are raw; no EOJ is inferred.
"""
import fcntl
import os
import pty
import termios


def set_raw(fd):
    import tty
    tty.setraw(fd, termios.TCSANOW)


class PTYSet:
    """Own only newly created links; never unlink someone else's endpoint."""
    def __init__(self, prefix, channels):
        if not 1 <= channels <= 48:
            raise ValueError('channel count must be in 1..48')
        self.masters, self.slaves, self.links = [], [], []
        self.lock_fd = None
        try:
            flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW
            self.lock_fd = os.open(prefix + '.lock', flags, 0o600)
            fcntl.flock(self.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Preflight all links before allocating or publishing any PTY.
            if any(os.path.lexists(prefix + str(ch)) for ch in range(channels)):
                raise FileExistsError('PTY prefix occupied; no existing links were removed')
            for ch in range(channels):
                master, slave = pty.openpty()
                self.masters.append(master)
                self.slaves.append(slave)
                set_raw(slave)
                os.set_blocking(master, False)
                name, link = os.ttyname(slave), prefix + str(ch)
                os.symlink(name, link)  # Exclusive publication: never replace a raced-in path.
                stat = os.lstat(link)
                self.links.append((link, name, stat.st_dev, stat.st_ino))
        except BaseException:
            self.close()
            raise

    def close(self):
        for link, name, dev, ino in self.links:
            try:
                st = os.lstat(link)
                if st.st_dev == dev and st.st_ino == ino and os.path.islink(link) and os.readlink(link) == name:
                    os.unlink(link)
            except FileNotFoundError:
                pass
        self.links.clear()
        for fd in self.masters + self.slaves:
            os.close(fd)
        self.masters.clear()
        self.slaves.clear()
        if self.lock_fd is not None:
            os.close(self.lock_fd)
            self.lock_fd = None
        # Persistent lock inode is intentional: deleting it can split flock ownership.


_U32_MAX = 0xFFFFFFFF


def _sat_inc(val):
    return val + 1 if val < _U32_MAX else _U32_MAX


class PTYOutput:
    """Independent bounded queues. Partial writes/EINTR/EAGAIN retain exact tails.

    A stopped client is isolated while its queue budget remains. If its limit is
    exceeded, fail the owner explicitly rather than silently truncate a printer
    stream. This is bounded backpressure, not an unlimited buffering promise.

    Queue-wait statistics (uint32 saturating, per-endpoint):
    - wait_episodes[ch]: distinct transitions into blocked PTY write (EAGAIN/EINTR/0-byte)
      while bytes are queued; clears on any write progress (n > 0) or empty queue.
    - wait_attempts[ch]: total unsuccessful write_ready() attempts while blocked.
    - overflow_errors[ch]: enqueue() rejections (BufferError) at queue capacity.
    - high_water_bytes[ch]: peak buffered bytes observed for endpoint ch.
    """
    def __init__(self, channels, limit=65536):
        if not 1 <= channels <= 48 or limit < 4096:
            raise ValueError('invalid output queue bounds')
        self.parts = [bytearray() for _ in range(channels)]
        self.limit = limit
        self._blocked = [False] * channels
        self.wait_episodes = [0] * channels
        self.wait_attempts = [0] * channels
        self.overflow_errors = [0] * channels
        self.high_water_bytes = [0] * channels

    def enqueue(self, channel, data):
        if not 0 <= channel < len(self.parts):
            raise ValueError('unprovisioned endpoint')
        buf = self.parts[channel]
        if len(buf) + len(data) > self.limit:
            self.overflow_errors[channel] = _sat_inc(self.overflow_errors[channel])
            raise BufferError(f'PTY {channel} output limit exceeded; stopping mux without replay')
        buf.extend(data)
        if len(buf) > self.high_water_bytes[channel]:
            self.high_water_bytes[channel] = len(buf)

    def write_ready(self, channel, fd, write=os.write):
        buf = self.parts[channel]
        if not buf:
            self._blocked[channel] = False
            return 0
        try:
            n = write(fd, bytes(buf[:4096]))
        except (BlockingIOError, InterruptedError):
            if not self._blocked[channel]:
                self._blocked[channel] = True
                self.wait_episodes[channel] = _sat_inc(self.wait_episodes[channel])
            self.wait_attempts[channel] = _sat_inc(self.wait_attempts[channel])
            return 0
        if not 0 <= n <= min(4096, len(buf)):
            raise OSError('invalid PTY write result')
        if n == 0:
            if not self._blocked[channel]:
                self._blocked[channel] = True
                self.wait_episodes[channel] = _sat_inc(self.wait_episodes[channel])
            self.wait_attempts[channel] = _sat_inc(self.wait_attempts[channel])
            return 0
        self._blocked[channel] = False
        del buf[:n]
        return n

    def snapshot_stats(self, reset=False):
        snap = {
            'per_endpoint': {
                ch: {
                    'wait_episodes': self.wait_episodes[ch],
                    'wait_attempts': self.wait_attempts[ch],
                    'overflow_errors': self.overflow_errors[ch],
                    'high_water_bytes': self.high_water_bytes[ch],
                    'blocked_now': self._blocked[ch],
                    'queued_bytes': len(self.parts[ch]),
                }
                for ch in range(len(self.parts))
                if (self.wait_episodes[ch] or self.wait_attempts[ch] or
                    self.overflow_errors[ch] or self.high_water_bytes[ch] or
                    self._blocked[ch] or self.parts[ch])
            },
            'total_wait_episodes': sum(self.wait_episodes),
            'total_wait_attempts': sum(self.wait_attempts),
            'total_overflow_errors': sum(self.overflow_errors),
        }
        if reset:
            n = len(self.parts)
            self.wait_episodes = [0] * n
            self.wait_attempts = [0] * n
            self.overflow_errors = [0] * n
            self.high_water_bytes = [len(b) for b in self.parts]
        return snap


def open_serial(path):
    """One cooperating owner plus TIOCEXCL for subsequent tty opens.

    Does not evict pre-existing unrelated tty readers; operators must stop them.
    """
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
    exclusive = False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.ioctl(fd, termios.TIOCEXCL)
        exclusive = True
        set_raw(fd)
    except BaseException:
        if exclusive:
            close_serial(fd)
        else:
            os.close(fd)
        raise
    return fd


def close_serial(fd):
    try:
        fcntl.ioctl(fd, termios.TIOCNXCL)
    except OSError:
        pass  # A physically disconnected tty may reject ioctls; still close it.
    finally:
        os.close(fd)
