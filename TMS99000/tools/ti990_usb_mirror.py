"""Passive USB-boundary recording. No serial access, replay, or guest semantics.

Only the mux I/O owner calls record()/poll_controls(). GUI/signal threads only
request rotation. A bounded queue hands immutable observations to one disk owner.
"""
import base64
from collections import deque
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import sys
import threading
import time
import uuid

SCHEMA = 'ti990.usbmirror.v1'
RX, TX = 'rp2040_to_host', 'host_to_rp2040'
from ti990_mux_protocol import Decoder, encode_packet


def stamp():
    return dict(timestamp_utc=datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z'), monotonic_ns=time.monotonic_ns())


_U32_MAX = 0xFFFFFFFF


def _sat_inc(val):
    return val + 1 if val < _U32_MAX else _U32_MAX


class PendingUSB:
    """Bounded ordered write queue; scheduled and OS-accepted state are distinct.

    Queue-wait statistics (uint32 saturating, shared host -> RP2040 USB TX path):
    - backpressure_episodes / backpressure_polls: distinct episodes and loop turns
      where can_read() is False (pausing host PTY reads due to TX queue space).
    - write_wait_episodes / write_wait_attempts: distinct episodes and unsuccessful
      attempts on nonblocking write_ready() (EAGAIN/EINTR/0-byte).
    - high_water_bytes: peak queued TX bytes.
    """
    def __init__(self, limit=262144):
        if limit < 1026:
            raise ValueError('TX buffer must hold at least 1026 bytes')
        self.limit = limit
        self.parts = deque()
        self.size = 0
        self.scheduled_channel = -1
        self.accepted_channel = None
        self.accepted_escape = False
        self.accepted_decoder = Decoder()
        self._bp_active = False
        self._write_blocked = False
        self.backpressure_episodes = 0
        self.backpressure_polls = 0
        self.write_wait_episodes = 0
        self.write_wait_attempts = 0
        self.high_water_bytes = 0

    def can_read(self):
        # Worst case: a 512-byte read, doubled escapes, and a channel prefix.
        return self.limit - self.size >= 1026

    def observe_read_gate(self):
        """Record one event-loop check of the TX queue-space gate (returns can_read())."""
        ok = self.can_read()
        if not ok:
            if not self._bp_active:
                self._bp_active = True
                self.backpressure_episodes = _sat_inc(self.backpressure_episodes)
            self.backpressure_polls = _sat_inc(self.backpressure_polls)
        else:
            self._bp_active = False
        return ok

    def enqueue(self, channel, data):
        packet = encode_packet(channel, data, self.scheduled_channel)
        if len(packet) + self.size > self.limit:
            raise BufferError('TX backpressure invariant violated')
        if packet:
            self.parts.append(packet)
            self.size += len(packet)
            if self.size > self.high_water_bytes:
                self.high_water_bytes = self.size
            self.scheduled_channel = channel

    def write_ready(self, fd, observer=None, write=None):
        if not self.parts:
            self._write_blocked = False
            return 0
        write = os.write if write is None else write
        part = self.parts[0]
        try:
            n = write(fd, part)
        except (BlockingIOError, InterruptedError):
            if not self._write_blocked:
                self._write_blocked = True
                self.write_wait_episodes = _sat_inc(self.write_wait_episodes)
            self.write_wait_attempts = _sat_inc(self.write_wait_attempts)
            return 0
        if n == 0:
            if not self._write_blocked:
                self._write_blocked = True
                self.write_wait_episodes = _sat_inc(self.write_wait_episodes)
            self.write_wait_attempts = _sat_inc(self.write_wait_attempts)
            return 0
        if not 0 < n <= len(part):
            raise OSError('Invalid USB write result')
        self._write_blocked = False
        accepted = part[:n]
        # Observer sees only accepted bytes, exactly once, before any later write.
        if observer is not None:
            observer(TX, accepted)
        self.accepted_decoder.feed(accepted)
        # Preserve None before the first complete accepted selector.
        if self.accepted_channel is not None or not self.accepted_decoder.escape:
            self.accepted_channel = self.accepted_decoder.channel
        self.accepted_escape = self.accepted_decoder.escape
        self.size -= n
        if n == len(part):
            self.parts.popleft()
        else:
            self.parts[0] = part[n:]
        if self.can_read():
            self._bp_active = False
        return n

    def snapshot_stats(self, reset=False):
        snap = {
            'backpressure_episodes': self.backpressure_episodes,
            'backpressure_polls': self.backpressure_polls,
            'backpressure_now': self._bp_active,
            'write_wait_episodes': self.write_wait_episodes,
            'write_wait_attempts': self.write_wait_attempts,
            'write_blocked_now': self._write_blocked,
            'high_water_bytes': self.high_water_bytes,
            'queued_bytes': self.size,
        }
        if reset:
            self.backpressure_episodes = 0
            self.backpressure_polls = 0
            self.write_wait_episodes = 0
            self.write_wait_attempts = 0
            self.high_water_bytes = self.size
        return snap


class USBMirror:
    def __init__(self, directory, config, max_bytes=4 * 1024 * 1024, max_records=2048):
        if max_bytes < 1 or max_records < 1:
            raise ValueError('Mirror queue limits must be positive')
        self.directory = Path(directory)
        self.config = dict(config)
        self.session_id = uuid.uuid4().hex
        self.manifest_path = self.directory / ('session_' + self.session_id + '.json')
        self.items = queue.Queue(maxsize=max_records)
        self.controls = queue.Queue(maxsize=16)
        self.max_bytes = max_bytes
        self.queued_bytes = 0
        self.lock = threading.Lock()
        self.finishing = threading.Event()
        self.ready = threading.Event()
        self.done = threading.Event()
        self.error = ''
        self.control_message = ''
        self.current_file = ''
        self.observed = {RX: 0, TX: 0}
        self.written = {RX: 0, TX: 0}
        self.rejected_bytes = {RX: 0, TX: 0}
        self.segments = []
        self.seq = 0
        self.segment_index = 0
        self.initial_stamp = stamp()
        self.final_state = {}
        self.shutdown_reason = 'normal exit'
        self.manifest_owned = False
        self.thread = threading.Thread(target=self._worker, name='ti990-usb-mirror', daemon=True)
        self.thread.start()

    def _fail(self, message):
        with self.lock:
            first = not self.error
            if first:
                self.error = str(message)
        if first:
            print('[USB MIRROR ERROR] ' + str(message) + '; capture incomplete; no USB reset/reconnect requested', file=sys.stderr, flush=True)

    def status(self):
        with self.lock:
            return dict(enabled=not self.error and not self.finishing.is_set(), error=self.error,
                        file=self.current_file, observed=dict(self.observed), written=dict(self.written),
                        rejected_bytes=dict(self.rejected_bytes), queued_bytes=self.queued_bytes,
                        control_message=self.control_message, finalized=self.done.is_set())

    def _submit(self, event, cost=0):
        failure = False
        with self.lock:
            if self.error or self.finishing.is_set():
                return False
            if self.queued_bytes + cost > self.max_bytes:
                failure = True
            else:
                try:
                    self.items.put_nowait((event, cost))
                    self.queued_bytes += cost
                    return True
                except queue.Full:
                    failure = True
        if failure:
            self._fail('bounded recorder queue overflow')
        return False

    def record(self, direction, data):
        if direction not in (RX, TX):
            raise ValueError('unknown direction')
        # Called for each successful read/write return, even after recording fails,
        # so missing-byte counts remain visible while the process is alive.
        data = bytes(data)
        with self.lock:
            offset = self.observed[direction]
            self.observed[direction] += len(data)
        event = dict(stamp(), event='data', direction=direction,
                     byte_offset=offset, byte_count=len(data), _raw=data)
        if not self._submit(event, len(data)):
            with self.lock:
                self.rejected_bytes[direction] += len(data)

    def request_rotate(self):
        """GUI/owner request boundary: no file manipulation here.

        Signal handlers must set a plain flag instead of calling lock-taking code.
        """
        with self.lock:
            if self.error or self.finishing.is_set():
                return False
        try:
            self.controls.put_nowait('rotate')
            return True
        except queue.Full:
            with self.lock:
                self.control_message = 'Rotation request queue full; retry after pending requests finish.'
            return False

    def poll_controls(self, state):
        # Only called by the USB/PTY I/O owner, between complete observations.
        while True:
            try:
                self.controls.get_nowait()
            except queue.Empty:
                break
            if self._submit(dict(stamp(), event='_rotate', decoder_state=dict(state))):
                with self.lock:
                    self.control_message = 'Rotation queued in observation order.'

    def close(self, state=None, reason='normal exit', timeout=5.0):
        self.final_state = dict(state or {})
        self.shutdown_reason = reason
        self.finishing.set()
        self.thread.join(timeout)
        if self.thread.is_alive():
            self._fail('recorder shutdown timeout; durability/finalization not established')
            return False
        return not self.error

    def _new_file(self, start):
        index = start
        while True:
            name = f'mirror_{index:06d}.jsonl'
            path = self.directory / name
            try:
                handle = open(path, 'xb')
                return index, name, handle
            except FileExistsError:
                index += 1

    def _manifest(self, complete=False):
        # Only the disk-owner thread calls this. A failed update leaves the last
        # fsynced manifest incomplete, not falsely complete.
        payload = dict(schema=SCHEMA, session_id=self.session_id, complete=bool(complete and not self.error),
                       current_file=getattr(self, 'name', None),
                       error=self.error or None, config=self.config, segments=self.segments,
                       observed_bytes=dict(self.observed), written_bytes=dict(self.written),
                       rejected_bytes=dict(self.rejected_bytes),
                       unwritten_bytes={d:self.observed[d]-self.written[d] for d in (RX,TX)},
                       durability='Closed segments fsynced; open segment may be lost on crash.')
        raw = json.dumps(payload, indent=2).encode() + b'\n'
        tmp = self.manifest_path.with_suffix('.json.tmp')
        with open(tmp, 'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.manifest_path)
        dfd = os.open(self.directory, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)

    def _write(self, event):
        event = dict(event)
        raw = event.pop('_raw', None)
        if raw is not None:
            event['payload_b64'] = base64.b64encode(raw).decode('ascii')
        event.update(schema=SCHEMA, session_id=self.session_id,
                     segment_index=self.segment_index, seq=self.seq)
        encoded = json.dumps(event, separators=(',', ':')).encode() + b'\n'
        if self.handle.write(encoded) != len(encoded):
            raise OSError('short recorder file write')
        self.digest.update(encoded)
        self.seq += 1
        self.event_count += 1
        if raw is not None:
            self.byte_count += len(raw)
            with self.lock:
                self.written[event['direction']] += len(raw)

    def _open(self, stamp_, previous=None):
        self.segment_index += 1
        self.digest = hashlib.sha256()
        self.event_count = self.byte_count = 0
        with self.lock:
            self.current_file = self.name
        if self.segment_index == 1:
            self._write(dict(stamp_, event='session_start', **self.config))
        self._write(dict(stamp_, event='segment_start', previous_segment=previous,
                         decoder_state=dict(self.boundary_state)))
        self._manifest(False)

    def _finish_segment(self):
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.handle.close()
        self.segments.append(dict(file=self.name, segment_index=self.segment_index,
                                  sha256=self.digest.hexdigest(), event_count=self.event_count,
                                  byte_count=self.byte_count, closed=True))
        self._manifest(False)

    def _worker(self):
        self.handle = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            # Reserve this session manifest exclusively before replacing only our
            # own file. Existing sessions and segments are never truncated.
            with open(self.manifest_path, 'xb'):
                pass
            self.manifest_owned = True
            self._manifest(False)
            indices = [int(m.group(1)) for p in self.directory.iterdir()
                       if (m := re.fullmatch(r'mirror_(\d+)\.jsonl', p.name))]
            self.file_index, self.name, self.handle = self._new_file(max(indices, default=0) + 1)
            self.boundary_state = dict(rx_ch=0, rx_esc=False, tx_ch=None, tx_esc=False)
            self._open(self.initial_stamp)
            self.ready.set()
            last_flush = time.monotonic()
            while True:
                try:
                    event, cost = self.items.get(timeout=0.1)
                except queue.Empty:
                    if self.finishing.is_set() or self.error:
                        break
                else:
                    with self.lock:
                        self.queued_bytes -= cost
                    if event['event'] == '_rotate':
                        boundary = {k: event[k] for k in ('timestamp_utc','monotonic_ns')}
                        self.boundary_state = event['decoder_state']
                        new_index, new_name, new_handle = self._new_file(self.file_index + 1)
                        try:
                            self._write(dict(boundary, event='segment_end', next_segment=new_name,
                                             decoder_state=self.boundary_state))
                            self._finish_segment()
                        except BaseException:
                            new_handle.close()
                            raise
                        previous = self.name
                        self.file_index, self.name, self.handle = new_index, new_name, new_handle
                        self._open(boundary, previous)
                        with self.lock:
                            self.control_message = 'Rotation completed; preceding segment fsynced.'
                    else:
                        self._write(event)
                if time.monotonic() - last_flush >= 0.5:
                    self.handle.flush()  # Not a durability claim; fsync at close.
                    last_flush = time.monotonic()
            end_stamp = stamp()
            if self.error:
                self._write(dict(end_stamp, event='recording_error', message=self.error,
                                 observed_bytes=dict(self.observed), written_bytes=dict(self.written),
                                 rejected_bytes=dict(self.rejected_bytes)))
            clean = not self.error and self.shutdown_reason == 'normal exit'
            self._write(dict(end_stamp, event='segment_end', next_segment=None, decoder_state=self.final_state))
            self._write(dict(end_stamp, event='session_end', clean=clean, reason=self.shutdown_reason))
            self._finish_segment()
            self._manifest(clean)
        except BaseException as e:
            self._fail(f'{type(e).__name__}: {e}')
            if self.handle is not None:
                try:
                    self.handle.close()
                except Exception:
                    pass
            if self.manifest_owned:
                try:
                    self._manifest(False)
                except Exception:
                    pass
        finally:
            self.ready.set()
            self.done.set()
