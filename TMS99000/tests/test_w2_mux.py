"""W2 synthetic codec, actual Linux PTY/session and C/Python interoperability tests.
Never opens a real USB device, guest image or existing runtime prefix.
"""
import contextlib
import errno
import json
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

P = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P/'tools'))
from ti990_mux_protocol import Decoder, encode_packet, endpoint_identity
from ti990_usb_mirror import PendingUSB
from ti990_mux_io import PTYSet, PTYOutput, open_serial, close_serial


def decoded(wire, split=1, channels=48):
    d = Decoder(channels)
    result = [bytearray() for _ in range(channels)]
    for pos in range(0, len(wire), split):
        for ch, data in d.feed(wire[pos:pos+split]):
            result[ch].extend(data)
    return result


def write_all(fd, data, timeout=8):
    deadline = time.monotonic()+timeout
    while data:
        if time.monotonic() > deadline:
            raise AssertionError('write timeout')
        if not select.select([], [fd], [], .05)[1]:
            continue
        try:
            n = os.write(fd, data)
        except (BlockingIOError, InterruptedError):
            continue
        data = data[n:]


def read_exact(fd, n, timeout=8):
    result = bytearray()
    deadline = time.monotonic()+timeout
    while len(result) < n:
        if time.monotonic() > deadline:
            raise AssertionError(f'read timeout ({len(result)}/{n})')
        if select.select([fd], [], [], .05)[0]:
            try:
                result.extend(os.read(fd, n-len(result)))
            except (BlockingIOError, InterruptedError):
                continue
    return bytes(result)


class CodecTests(unittest.TestCase):
    def test_all_values_all_48_endpoints_and_fragmentation(self):
        data = bytes(range(256))
        wire = b''.join(encode_packet(ch, data, -1) for ch in range(48))
        for split in [1, 2, 3, 7, 64, 4096, len(wire)]:
            self.assertEqual(decoded(wire, split), [data]*48)
        self.assertEqual(encode_packet(47,b'X',-1),b'\x1d_X')

    def test_every_split_and_legacy_wire_exact(self):
        for ch in range(10):
            raw = b'A\x1d\x00\xffB'
            expected = bytes([29,48+ch])+raw.replace(b'\x1d',b'\x1d\x1d')
            self.assertEqual(encode_packet(ch,raw,-1),expected)
            for split in range(len(expected)+1):
                d=Decoder(); parts=d.feed(expected[:split])+d.feed(expected[split:])
                self.assertEqual(b''.join(x for c,x in parts if c==ch),raw)

    def test_capacity_and_invalid_selector_quarantine(self):
        for bad in [-1, 48, 49, 255, True]:
            with self.assertRaises(ValueError): encode_packet(bad,b'x',-1)
        for count in [0,49,-1]:
            with self.assertRaises(ValueError): Decoder(count)
        for invalid in [0,0x2f,0x60,0xff]:
            d=Decoder(); out=d.feed(b'\x1d_OLD'+bytes([29,invalid])+b'BAD\x1d\x1d\x1d9GOOD')
            self.assertEqual(out,[(47,b'OLD'),(9,b'GOOD')])
            self.assertEqual(d.invalid_selectors,1)
            self.assertEqual(d.quarantined_bytes,4)
        self.assertEqual(Decoder(10).feed(b'\x1d_JUNK\x1d9OK'),[(9,b'OK')])

    def test_accepted_state_partial_selector_47_and_repeated_literal(self):
        q=PendingUSB(1026);q.enqueue(47,b'\x1dX')
        q.write_ready(-1,write=lambda fd,b:1)
        self.assertIsNone(q.accepted_channel);self.assertTrue(q.accepted_escape)
        q.write_ready(-1,write=lambda fd,b:1)
        self.assertEqual(q.accepted_channel,47)
        sink=bytearray()
        while q.size:q.write_ready(-1,write=lambda fd,b:(sink.extend(b[:1]) or 1))
        self.assertEqual(bytes(sink),b'\x1d\x1dX');self.assertFalse(q.accepted_escape)

    def test_endpoint_identity_not_renumbered_or_invented(self):
        self.assertEqual(endpoint_identity(1)['binding']['device'],5)
        self.assertEqual(endpoint_identity(9)['binding']['name'],'LP01')
        for ch in range(10,48): self.assertIsNone(endpoint_identity(ch)['binding'])

    def test_independent_bounded_pty_queues_partial_and_eagain(self):
        q=PTYOutput(48,4096);q.enqueue(47,b'abcdef');q.enqueue(0,b'panel')
        def blocked(fd,data): raise BlockingIOError(errno.EAGAIN,'synthetic')
        self.assertEqual(q.write_ready(47,-1,blocked),0)
        self.assertEqual(q.write_ready(0,-1,lambda fd,b:len(b)),5)
        self.assertEqual(q.write_ready(47,-1,lambda fd,b:2),2)
        self.assertEqual(q.parts[47],b'cdef')
        self.assertEqual(q.write_ready(47,-1,lambda fd,b:0),0)
        def interrupt(fd,data):raise InterruptedError()
        self.assertEqual(q.write_ready(47,-1,interrupt),0)
        before=bytes(q.parts[47])
        with self.assertRaises(BufferError):q.enqueue(47,b'x'*4096)
        self.assertEqual(q.parts[47],before)

    def test_pty_provision_48_cleanup_and_prefix_ownership(self):
        with tempfile.TemporaryDirectory() as td:
            prefix=td+'/ep'
            owned=PTYSet(prefix,48)
            try:
                self.assertEqual(len(owned.masters),48)
                self.assertTrue(Path(prefix+'47').is_symlink())
                with self.assertRaises(BlockingIOError):PTYSet(prefix,48)
            finally:owned.close()
            self.assertFalse(os.path.lexists(prefix+'47'))
            self.assertTrue(Path(prefix+'.lock').exists())
            Path(prefix+'0').write_text('user-owned')
            with self.assertRaises(FileExistsError):PTYSet(prefix,48)
            self.assertEqual(Path(prefix+'0').read_text(),'user-owned')
            self.assertFalse(os.path.lexists(prefix+'1'))

    def test_partial_setup_and_foreign_link_preservation(self):
        with tempfile.TemporaryDirectory() as td:
            prefix=td+'/ep'; real=os.symlink; calls=[]
            def fail_on_second(target,link):
                calls.append(link)
                if len(calls)==2:raise OSError('injected publication failure')
                real(target,link)
            with mock.patch('ti990_mux_io.os.symlink',side_effect=fail_on_second):
                with self.assertRaises(OSError):PTYSet(prefix,3)
            self.assertFalse(os.path.lexists(prefix+'0'))
            owned=PTYSet(prefix,2)
            os.unlink(prefix+'1');os.symlink('/not/ours',prefix+'1')
            owned.close()
            self.assertEqual(os.readlink(prefix+'1'),'/not/ours')

    def test_serial_exclusive_owner_and_failed_setup_release(self):
        master,slave=pty.openpty();path=os.ttyname(slave);owner=None
        try:
            owner=open_serial(path)
            with self.assertRaises(OSError):open_serial(path)
            close_serial(owner);owner=None
            with mock.patch('ti990_mux_io.set_raw',side_effect=OSError('injected setup error')):
                with self.assertRaises(OSError):open_serial(path)
            owner=open_serial(path) # No stale TIOCEXCL after the failed setup.
        finally:
            if owner is not None:close_serial(owner)
            os.close(master);os.close(slave)

    def test_mirror_47_state_is_correct_across_rotation_and_literal(self):
        from ti990_usb_mirror import USBMirror, TX
        from validate_usb_mirror import validate
        with tempfile.TemporaryDirectory() as td:
            recorder=USBMirror(td,dict(channels=48,synthetic=True))
            try:
                self.assertTrue(recorder.ready.wait(3))
                pending=PendingUSB(2048);pending.enqueue(47,b'\x1dX')
                pending.write_ready(-1,recorder.record,lambda fd,b:1)
                self.assertTrue(recorder.request_rotate())
                recorder.poll_controls(dict(tx_ch=pending.accepted_channel,tx_esc=pending.accepted_escape))
                while pending.size:pending.write_ready(-1,recorder.record,lambda fd,b:1)
                self.assertEqual(pending.accepted_channel,47)
                self.assertTrue(recorder.close(dict(tx_ch=47,tx_esc=False)))
                self.assertEqual(validate([td])['issues'],[])
                import base64
                records=[json.loads(line) for p in sorted(Path(td).glob('mirror_*.jsonl')) for line in p.read_text().splitlines()]
                wire=b''.join(base64.b64decode(r['payload_b64']) for r in records if r['event']=='data' and r['direction']==TX)
                self.assertEqual(wire,b'\x1d_\x1d\x1dX')
            finally:
                if not recorder.done.is_set():recorder.close()

    def test_cli_49_rejected_and_48_dry_run_opens_nothing(self):
        cmd=[sys.executable,'-B',str(P/'tools/ti990_mux.py'),'--port','/definitely/not/a/tty']
        r=subprocess.run(cmd+['--channels','49'],capture_output=True)
        self.assertEqual(r.returncode,2)
        r=subprocess.run(cmd+['--channels','48','--list-endpoints'],capture_output=True,check=True)
        data=json.loads(r.stdout);self.assertEqual(len(data['endpoints']),48)
        self.assertFalse(data['actual_resources_opened'])


@unittest.skipUnless(os.environ.get('W2_MUX_PEER'),'runner supplies compiled C peer')
class CrossLanguageTests(unittest.TestCase):
    def peer(self, mode, data):
        return subprocess.run([os.environ['W2_MUX_PEER'],mode],input=data,capture_output=True,check=True).stdout

    def test_c_encode_python_decode_all_48(self):
        data=bytes(range(256)); pairs=b''.join(bytes([ch,b]) for ch in range(48) for b in data)
        self.assertEqual(decoded(self.peer('encode',pairs),3),[data]*48)

    def test_python_encode_c_decode_all_48(self):
        wire=b''.join(encode_packet(ch,bytes(range(256)),-1) for ch in range(48))
        expected=b''.join(bytes([ch,b]) for ch in range(48) for b in range(256))
        self.assertEqual(self.peer('decode',wire),expected)

    def test_six_real_lp_paths_are_independent_all_byte_raw(self):
        pairs=b''.join(bytes([lp,b]) for b in range(256) for lp in range(6))
        result=decoded(self.peer('six-lp',pairs))
        self.assertEqual(result[9:15],[bytes(range(256))]*6)
        self.assertFalse(any(result[:9]+result[15:]))

    def test_c_and_python_reject_49th_selector_identically(self):
        wire=b'\x1d_ABC\x1d`BAD\x1d\x1d\x1d9OK'
        c=self.peer('decode',wire)
        self.assertEqual(c,b''.join(bytes([47,x]) for x in b'ABC')+b'\x09O\x09K')
        self.assertEqual(decoded(wire)[47],b'ABC')


class SessionTests(unittest.TestCase):
    @contextlib.contextmanager
    def session(self,channels=48,extra=()):
        with tempfile.TemporaryDirectory() as td:
            master,slave=pty.openpty();port=os.ttyname(slave);os.set_blocking(master,False)
            log=open(td+'/mux.log','w+b');prefix=td+'/ep';clients=[]
            proc=subprocess.Popen([sys.executable,'-B',str(P/'tools/ti990_mux.py'),
                '--port',port,'--prefix',prefix,'--channels',str(channels),
                '--tx-buffer-bytes','1026',*extra],stdout=log,stderr=log)
            try:
                deadline=time.monotonic()+8
                while not Path(prefix+str(channels-1)).is_symlink():
                    if proc.poll() is not None or time.monotonic()>deadline:
                        log.seek(0);raise AssertionError(log.read().decode())
                    time.sleep(.01)
                # Links may be published just before serial setup; ensure owner ready.
                while True:
                    log.flush();log.seek(0);text=log.read()
                    if b'Multiplexing ' in text:break
                    if proc.poll() is not None or time.monotonic()>deadline:raise AssertionError(text.decode())
                    time.sleep(.01)
                for ch in range(channels):clients.append(os.open(prefix+str(ch),os.O_RDWR|os.O_NONBLOCK|os.O_NOCTTY))
                yield proc,master,clients,prefix,log
            finally:
                if proc.poll() is None:proc.send_signal(signal.SIGTERM)
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait();raise
                for fd in clients:
                    if fd>=0:os.close(fd)
                os.close(master);os.close(slave)
                log.close()
                self.assertFalse(any(os.path.lexists(prefix+str(ch)) for ch in range(channels)))

    def test_actual_48_ptys_both_directions_all_bytes(self):
        with self.session() as (proc,usb,clients,prefix,log):
            raw=bytes(range(256))
            wire=b''.join(encode_packet(ch,raw,-1) for ch in range(48))
            write_all(usb,wire)
            for ch in range(48):self.assertEqual(read_exact(clients[ch],256),raw)
            for fd in clients:write_all(fd,raw)
            d=Decoder();results=[bytearray() for _ in range(48)];deadline=time.monotonic()+10
            while any(len(x)<256 for x in results):
                self.assertLess(time.monotonic(),deadline)
                if select.select([usb],[],[],.1)[0]:
                    for ch,data in d.feed(os.read(usb,4096)):results[ch].extend(data)
            self.assertEqual(results,[raw]*48)
            self.assertIsNone(proc.poll())

    def test_raw_lp_and_unbound_endpoints_stay_raw_under_ti911_option(self):
        with self.session(extra=('--ti911',)) as (proc,usb,clients,prefix,log):
            raw=bytes(range(256))
            for ch in [0,9,10,11,12,13,14,47]:
                write_all(usb,encode_packet(ch,raw,-1));self.assertEqual(read_exact(clients[ch],256),raw)
                write_all(clients[ch],raw)
                # Each client produces one self-selecting packet, potentially fragmented.
                d=Decoder();got=bytearray();deadline=time.monotonic()+5
                while len(got)<256:
                    self.assertLess(time.monotonic(),deadline)
                    if select.select([usb],[],[],.1)[0]:
                        for ep,data in d.feed(os.read(usb,4096)):
                            self.assertEqual(ep,ch);got.extend(data)
                self.assertEqual(got,raw)

    def test_legacy_10_unprovisioned_quarantine_and_client_reopen(self):
        with self.session(10) as (proc,usb,clients,prefix,log):
            write_all(usb,b'\x1d9A\x1d_BAD\x1d9B')
            self.assertEqual(read_exact(clients[9],2),b'AB')
            os.close(clients[9]);clients[9]=-1
            clients[9]=os.open(prefix+'9',os.O_RDWR|os.O_NONBLOCK|os.O_NOCTTY)
            write_all(usb,b'\x1d9C');self.assertEqual(read_exact(clients[9],1),b'C')
            write_all(clients[9],b'X\x1dY');self.assertEqual(read_exact(usb,6),b'\x1d9X\x1d\x1dY')

    def test_blocked_peer_does_not_block_panel_within_queue_budget(self):
        with self.session() as (proc,usb,clients,prefix,log):
            # Do not read endpoint47 until after panel gets service.
            payload=b'q'*24000
            write_all(usb,encode_packet(47,payload,-1)+encode_packet(0,b'PANEL',47))
            self.assertEqual(read_exact(clients[0],5),b'PANEL')
            self.assertEqual(read_exact(clients[47],len(payload)),payload)
            self.assertIsNone(proc.poll())

    def test_actual_queue_exhaustion_fails_visibly_instead_of_truncating(self):
        with self.session(extra=('--rx-buffer-bytes','4096')) as (proc,usb,clients,prefix,log):
            remaining=encode_packet(47,b'x'*50000,-1)
            deadline=time.monotonic()+5
            while remaining and proc.poll() is None and time.monotonic()<deadline:
                if select.select([],[usb],[],.05)[1]:
                    try:
                        remaining=remaining[os.write(usb,remaining):]
                    except (BlockingIOError,InterruptedError):
                        continue
                    except OSError:
                        break # Expected fail-closed serial owner shutdown.
            proc.wait(timeout=5)
            self.assertNotEqual(proc.returncode,0)
            log.seek(0);self.assertIn(b'output limit exceeded',log.read())

    def test_second_owner_and_usb_disconnect_cleanup(self):
        with self.session() as (proc,usb,clients,prefix,log):
            port=os.readlink(prefix+'0') # A separate PTY, not the USB: prefix lock itself must reject.
            second=subprocess.run([sys.executable,'-B',str(P/'tools/ti990_mux.py'),
                '--port',port,'--prefix',prefix,'--channels','48'],capture_output=True,timeout=5)
            self.assertNotEqual(second.returncode,0)
            write_all(usb,b'\x1d0ALIVE');self.assertEqual(read_exact(clients[0],5),b'ALIVE')
            # Use a duplicated descriptor number for context cleanup after simulating USB unplug.
            old=usb;os.close(old);replacement=os.open('/dev/null',os.O_RDWR)
            self.assertEqual(old,replacement)
            proc.wait(timeout=5);self.assertNotEqual(proc.returncode,0)

    def test_queue_wait_stats_pty_output_and_pending_usb(self):
        # 1. PTYOutput: no-wait, sustained-full single episode across retries, drain/retry 2nd episode,
        # independent queues, overflow error count, snapshot/reset, and u32 saturation.
        q = PTYOutput(48, 4096)
        self.assertEqual(q.snapshot_stats()['total_wait_episodes'], 0)
        q.enqueue(9, b'hello')
        q.enqueue(10, b'world')
        self.assertEqual(q.write_ready(10, -1, lambda fd, b: len(b)), 5)
        self.assertEqual(q.wait_episodes[10], 0)
        self.assertEqual(q.wait_attempts[10], 0)

        def blk(fd, b): raise BlockingIOError(errno.EAGAIN, 'full')
        def intr(fd, b): raise InterruptedError()
        # 4 consecutive blocked writes on ep 9 -> 1 episode, 4 attempts
        self.assertEqual(q.write_ready(9, -1, blk), 0)
        self.assertEqual(q.write_ready(9, -1, blk), 0)
        self.assertEqual(q.write_ready(9, -1, intr), 0)
        self.assertEqual(q.write_ready(9, -1, lambda fd, b: 0), 0)
        st = q.snapshot_stats()
        self.assertEqual(st['per_endpoint'][9]['wait_episodes'], 1)
        self.assertEqual(st['per_endpoint'][9]['wait_attempts'], 4)
        self.assertTrue(st['per_endpoint'][9]['blocked_now'])
        # Partial progress clears episode; next block starts episode #2
        self.assertEqual(q.write_ready(9, -1, lambda fd, b: 2), 2)
        self.assertEqual(q.write_ready(9, -1, blk), 0)
        self.assertEqual(q.wait_episodes[9], 2)
        self.assertEqual(q.wait_attempts[9], 5)
        # Overflow error recorded without mutating queued tail
        with self.assertRaises(BufferError):
            q.enqueue(9, b'x' * 4096)
        self.assertEqual(q.overflow_errors[9], 1)
        # Snapshot with reset zeroes counters
        snap_before_reset = q.snapshot_stats(reset=True)
        self.assertEqual(snap_before_reset['total_wait_episodes'], 2)
        self.assertEqual(q.snapshot_stats()['total_wait_episodes'], 0)
        # u32 saturation policy
        q.wait_episodes[9] = 0xFFFFFFFF
        q.wait_attempts[9] = 0xFFFFFFFF
        q._blocked[9] = False
        self.assertEqual(q.write_ready(9, -1, blk), 0)
        self.assertEqual(q.wait_episodes[9], 0xFFFFFFFF)
        self.assertEqual(q.wait_attempts[9], 0xFFFFFFFF)

        # 2. PendingUSB: no-wait, sustained backpressure gate (1 episode across polls),
        # drain -> 2nd episode, write_ready blocked episodes, reset, u32 saturation.
        p = PendingUSB(1026)
        self.assertTrue(p.observe_read_gate())
        self.assertEqual(p.snapshot_stats()['backpressure_episodes'], 0)
        p.enqueue(0, b'A' * 100)  # remaining < 1026 -> backpressure active
        for _ in range(4):
            self.assertFalse(p.observe_read_gate())
        ps = p.snapshot_stats()
        self.assertEqual(ps['backpressure_episodes'], 1)
        self.assertEqual(ps['backpressure_polls'], 4)
        self.assertTrue(ps['backpressure_now'])
        # Blocked write_ready counts write_wait_episodes separately from attempts
        self.assertEqual(p.write_ready(-1, write=blk), 0)
        self.assertEqual(p.write_ready(-1, write=lambda fd, b: 0), 0)
        self.assertEqual(p.write_wait_episodes, 1)
        self.assertEqual(p.write_wait_attempts, 2)
        # Drain clears backpressure; re-filling starts episode #2
        while p.size:
            p.write_ready(-1, write=lambda fd, b: len(b))
        self.assertTrue(p.observe_read_gate())
        p.enqueue(0, b'B' * 100)
        self.assertFalse(p.observe_read_gate())
        self.assertEqual(p.backpressure_episodes, 2)
        self.assertEqual(p.snapshot_stats(reset=True)['backpressure_episodes'], 2)
        self.assertEqual(p.snapshot_stats()['backpressure_episodes'], 0)
        # u32 saturation
        p.backpressure_episodes = 0xFFFFFFFF
        p.backpressure_polls = 0xFFFFFFFF
        p._bp_active = False
        self.assertFalse(p.observe_read_gate())
        self.assertEqual(p.backpressure_episodes, 0xFFFFFFFF)
        self.assertEqual(p.backpressure_polls, 0xFFFFFFFF)


if __name__=='__main__':unittest.main(verbosity=2)
