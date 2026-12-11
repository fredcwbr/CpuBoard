"""Hardware-free recorder tests; never open /dev/ttyACM0 or flash firmware."""
import base64
import errno
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from ti990_usb_mirror import USBMirror, PendingUSB, RX, TX, encode_packet
from validate_usb_mirror import validate


def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module


def records(directory):
    return [json.loads(line) for p in sorted(Path(directory).glob('mirror_*.jsonl')) for line in p.read_bytes().splitlines()]


def wire(rs,direction):
    return b''.join(base64.b64decode(r['payload_b64']) for r in rs if r['event']=='data' and r['direction']==direction)


def wait_until(predicate, timeout=5):
    deadline=time.monotonic()+timeout
    while not predicate():
        if time.monotonic()>deadline: raise AssertionError('condition timed out')
        threading.Event().wait(.01)


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.directory=Path(self.temp.name)
        self.recorders=[]
    def tearDown(self):
        for r in self.recorders:
            if not r.done.is_set(): r.close(timeout=2)
        self.temp.cleanup()
    def recorder(self,cls=USBMirror,**kwargs):
        r=cls(self.directory,dict(port='FAKE',channels=10,translation_mode='off',software_revision='test',synthetic=True),**kwargs)
        self.recorders.append(r); self.assertTrue(r.ready.wait(3)); self.assertFalse(r.error); return r

    def test_binary_fidelity_and_manifest_counts(self):
        r=self.recorder(); rx=bytes(range(256))*5; tx=bytes(reversed(range(256)))*3
        r.record(RX,rx); r.record(TX,tx); self.assertTrue(r.close())
        rs=records(self.directory)
        self.assertEqual(wire(rs,RX),rx); self.assertEqual(wire(rs,TX),tx)
        result=validate([self.directory]); self.assertEqual(result['issues'],[])
        self.assertEqual([x['seq'] for x in rs],list(range(len(rs))))

    def test_split_literal_and_selector_rotation(self):
        r=self.recorder()
        r.record(RX,b'\x1d1HELLO\x1d'); r.record(TX,b'\x1d')
        self.assertTrue(r.request_rotate()); r.poll_controls(dict(rx_ch=1,rx_esc=True,tx_ch=None,tx_esc=True))
        r.record(RX,b'\x1d WORLD\x00\r\n'); r.record(TX,b'1PRINT\r'); self.assertTrue(r.close())
        rs=records(self.directory)
        self.assertEqual(wire(rs,RX),b'\x1d1HELLO\x1d\x1d WORLD\x00\r\n')
        self.assertEqual(wire(rs,TX),b'\x1d1PRINT\r')
        starts=[x for x in rs if x['event']=='segment_start']
        self.assertTrue(starts[1]['decoder_state']['rx_esc'])
        self.assertEqual(validate([self.directory])['issues'],[])

    def test_partial_writes_blocking_and_zero_acceptance(self):
        r=self.recorder(); pending=PendingUSB(2048)
        pending.enqueue(1,b'A\x1dB'); pending.enqueue(0,b'X\x00')
        expected=encode_packet(1,b'A\x1dB',-1)+encode_packet(0,b'X\x00',1)
        sink=bytearray(); calls=[1,'block',0,2,'interrupt',1,3,999]
        def write(fd,b):
            n=calls.pop(0) if calls else 999
            if n=='block': raise BlockingIOError(errno.EAGAIN,'fake')
            if n=='interrupt': raise InterruptedError()
            n=min(n,len(b)); sink.extend(b[:n]); return n
        while pending.size: pending.write_ready(-1,r.record,write)
        self.assertTrue(r.close()); self.assertEqual(bytes(sink),expected)
        self.assertEqual(wire(records(self.directory),TX),expected)
        self.assertEqual(validate([self.directory])['issues'],[])
        self.assertEqual(pending.accepted_channel,0); self.assertFalse(pending.accepted_escape)

    def test_queued_channel_state_survives_split_prefix(self):
        p=PendingUSB(2048); p.enqueue(1,b'A'); p.enqueue(1,b'B'); p.enqueue(0,b'C')
        self.assertIsNone(p.accepted_channel); self.assertEqual(p.scheduled_channel,0)
        p.write_ready(-1,write=lambda fd,b:1)
        self.assertTrue(p.accepted_escape); self.assertIsNone(p.accepted_channel)
        p.write_ready(-1,write=lambda fd,b:1)
        self.assertEqual(p.accepted_channel,1); self.assertFalse(p.accepted_escape)

    def test_tx_backpressure_bound(self):
        p=PendingUSB(1026); p.enqueue(1,b'\x1d'*512)
        self.assertFalse(p.can_read()); self.assertEqual(p.size,1026)
        with self.assertRaises(BufferError):p.enqueue(1,b'x')
        p.write_ready(-1,write=lambda fd,b:len(b)); self.assertTrue(p.can_read())

    def test_queue_overflow_visible_and_live_writer_continues(self):
        entered=threading.Event(); release=threading.Event()
        class Slow(USBMirror):
            def _write(self,e):
                if e['event']=='data' and not entered.is_set(): entered.set(); release.wait(5)
                return super()._write(e)
        r=self.recorder(Slow,max_bytes=8,max_records=2)
        r.record(RX,b'aaaa'); self.assertTrue(entered.wait(2))
        r.record(RX,b'bbbb'); r.record(RX,b'cccc'); r.record(RX,b'dddd')
        self.assertIn('overflow',r.status()['error']); self.assertLessEqual(r.status()['queued_bytes'],8)
        p=PendingUSB(); p.enqueue(0,b'live'); sink=bytearray()
        p.write_ready(-1,r.record,lambda fd,b:(sink.extend(b) or len(b)))
        self.assertEqual(bytes(sink),b'\x1d0live')
        release.set(); self.assertFalse(r.close())
        self.assertTrue(any(x['event']=='recording_error' for x in records(self.directory)))
        manifest=json.loads(next(self.directory.glob('session_*.json')).read_text()); self.assertFalse(manifest['complete'])

    def test_disk_write_failure_is_not_a_mux_exception(self):
        class FullDisk(USBMirror):
            def _write(self,e):
                if e['event']=='data': raise OSError(errno.ENOSPC,'simulated disk full')
                return super()._write(e)
        r=self.recorder(FullDisk); r.record(RX,b'abc'); self.assertTrue(r.done.wait(3))
        self.assertIn('simulated disk full',r.status()['error'])
        r.record(TX,b'live')  # Still no exception into the I/O owner.
        self.assertEqual(r.status()['observed'][TX],4)
        self.assertFalse(json.loads(next(self.directory.glob('session_*.json')).read_text())['complete'])

    def test_initialization_failure_visible(self):
        path=self.directory/'not-a-directory'; path.write_text('occupied')
        r=USBMirror(path,{}); self.recorders.append(r); self.assertTrue(r.done.wait(3))
        self.assertTrue(r.status()['error']); r.record(RX,b'still live')

    def test_slow_rotation_does_not_own_live_usb_path(self):
        entered=threading.Event(); release=threading.Event()
        class SlowRotate(USBMirror):
            def _finish_segment(self):
                if not entered.is_set():entered.set(); release.wait(5)
                return super()._finish_segment()
        r=self.recorder(SlowRotate); r.request_rotate(); r.poll_controls({})
        self.assertTrue(entered.wait(2))
        p=PendingUSB(); p.enqueue(1,b'continued'); sink=bytearray()
        p.write_ready(-1,r.record,lambda fd,b:(sink.extend(b) or len(b)))
        r.record(RX,b'received while fsync stalled')
        self.assertIn(b'continued',sink); self.assertFalse(r.done.is_set())
        release.set(); self.assertTrue(r.close()); self.assertEqual(validate([self.directory])['issues'],[])

    def test_gui_requests_only_owner_thread_touches_files(self):
        disk_threads=[]
        class Tracking(USBMirror):
            def _new_file(self,start):
                disk_threads.append(threading.get_ident()); return super()._new_file(start)
        r=self.recorder(Tracking)
        gui=threading.Thread(target=lambda:[r.request_rotate() for _ in range(4)])
        gui.start(); gui.join()
        self.assertEqual(len(disk_threads),1)  # GUI only queued requests.
        r.poll_controls(dict(rx_ch=0,rx_esc=False,tx_ch=None,tx_esc=False))
        self.assertTrue(r.close()); self.assertEqual(len(disk_threads),5)
        self.assertEqual(set(disk_threads),{r.thread.ident})

    def test_control_queue_is_bounded_and_reports_refusal(self):
        r=self.recorder()
        for _ in range(16): self.assertTrue(r.request_rotate())
        self.assertFalse(r.request_rotate()); self.assertIn('queue full',r.status()['control_message'])
        r.poll_controls({}); self.assertTrue(r.close())

    def test_restart_exclusive_files_and_distinct_sessions(self):
        r=self.recorder(); r.record(RX,b'first'); self.assertTrue(r.close())
        before={p.name:p.read_bytes() for p in self.directory.glob('mirror_*.jsonl')}
        second=self.recorder(); second.record(RX,b'second'); self.assertTrue(second.close())
        self.assertNotEqual(r.session_id,second.session_id)
        for name,raw in before.items():self.assertEqual((self.directory/name).read_bytes(),raw)
        self.assertEqual(len(list(self.directory.glob('mirror_*.jsonl'))),2)
        self.assertEqual(validate([self.directory])['issues'],[])

    def test_concurrent_sessions_do_not_truncate_segments(self):
        a=self.recorder(); b=self.recorder(); a.record(RX,b'a'); b.record(RX,b'b')
        self.assertTrue(a.close()); self.assertTrue(b.close())
        self.assertEqual(validate([self.directory])['issues'],[])

    def test_hash_tampering_detected(self):
        r=self.recorder(); r.record(RX,b'abc'); r.close()
        p=next(self.directory.glob('mirror_*.jsonl')); p.write_bytes(p.read_bytes().replace(b'YWJj',b'YWJk'))
        self.assertTrue(any(i['kind']=='hash' for i in validate([self.directory])['issues']))

    def test_truncated_last_line_and_manifest_recover_prior_records(self):
        r=self.recorder(); r.record(RX,b'valid'); r.close()
        p=next(self.directory.glob('mirror_*.jsonl'))
        with p.open('ab') as f:f.write(b'{"truncated":')
        next(self.directory.glob('session_*.json')).write_text('{"truncated":')
        v=validate([self.directory]); kinds={i['kind'] for i in v['issues']}
        self.assertTrue({'invalid_json','manifest'}<=kinds); self.assertEqual(v['streams'][0]['byte_count'],5)

    def test_missing_segment_sequence_offset_and_linkage_reported(self):
        r=self.recorder(); r.record(RX,b'a'); r.request_rotate(); r.poll_controls({}); r.record(RX,b'b'); r.close()
        paths=sorted(self.directory.glob('mirror_*.jsonl'))
        v=validate([paths[-1]],list(self.directory.glob('session_*.json')))
        self.assertTrue({'partial_session','offset','linkage'}<={i['kind'] for i in v['issues']})

    def test_boundary_metadata_and_manifest_counters_checked(self):
        r=self.recorder(); r.record(RX,b'abc'); r.close()
        p=next(self.directory.glob('mirror_*.jsonl'))
        rs=[json.loads(l) for l in p.read_bytes().splitlines()]
        rs=[x for x in rs if x['event']!='segment_start']
        for seq,rec in enumerate(rs):rec['seq']=seq
        p.write_text(''.join(json.dumps(x)+'\n' for x in rs))
        manifest=next(self.directory.glob('session_*.json'))
        m=json.loads(manifest.read_text()); m['segments'][0]['byte_count']=999
        manifest.write_text(json.dumps(m))
        kinds={i['kind'] for i in validate([self.directory])['issues']}
        self.assertTrue({'boundary','manifest_count'}<=kinds)

    def test_bad_base64_and_count_reported(self):
        r=self.recorder(); r.record(RX,b'abc'); r.close()
        p=next(self.directory.glob('mirror_*.jsonl')); rs=[json.loads(l) for l in p.read_bytes().splitlines()]
        next(x for x in rs if x['event']=='data')['payload_b64']='!!!'
        p.write_text(''.join(json.dumps(x)+'\n' for x in rs))
        self.assertTrue(any(i['kind']=='payload' for i in validate([self.directory])['issues']))
        next(x for x in rs if x['event']=='data').update(payload_b64='YWJj',byte_count=99)
        p.write_text(''.join(json.dumps(x)+'\n' for x in rs))
        self.assertTrue(any(i['kind']=='payload' for i in validate([self.directory])['issues']))

    def test_shutdown_timeout_is_visible_and_not_complete(self):
        entered=threading.Event(); release=threading.Event()
        class Stalled(USBMirror):
            def _finish_segment(self):
                entered.set(); release.wait(5); return super()._finish_segment()
        r=self.recorder(Stalled)
        # close triggers finalization; tiny timeout emulates a stalled disk.
        self.assertFalse(r.close(timeout=.01)); self.assertTrue(entered.wait(2))
        release.set(); self.assertTrue(r.done.wait(3))
        self.assertFalse(json.loads(next(self.directory.glob('session_*.json')).read_text())['complete'])

    def test_abrupt_process_exit_retains_complete_records(self):
        code="""import sys, threading
from ti990_usb_mirror import USBMirror, RX
r=USBMirror(sys.argv[1],dict(port='FAKE',channels=10,synthetic=True))
assert r.ready.wait(3)
r.record(RX,b'synthetic abrupt exit'*1000)
threading.Event().wait(30)
"""
        env=dict(os.environ, PYTHONPATH=str(ROOT/'tools'))
        process=subprocess.Popen([sys.executable,'-c',code,str(self.directory)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            wait_until(lambda:any(p.stat().st_size>25000 for p in self.directory.glob('mirror_*.jsonl')))
            process.kill(); process.wait(3)
            v=validate([self.directory]); kinds={i['kind'] for i in v['issues']}
            self.assertIn('incomplete_session',kinds)
            self.assertGreater(sum(x['byte_count'] for x in v['streams']),0)
        finally:
            if process.poll() is None:process.kill(); process.wait()

    def test_fsync_failure_keeps_manifest_incomplete(self):
        r=self.recorder(); r.record(RX,b'abc')
        original_fsync=os.fsync
        def fail_fsync(fd):raise OSError(errno.EIO,'simulated fsync failure')
        with mock.patch('ti990_usb_mirror.os.fsync',fail_fsync):
            self.assertFalse(r.close())
        self.assertIn('simulated fsync failure',r.error)
        m=json.loads(next(self.directory.glob('session_*.json')).read_text())
        self.assertFalse(m['complete'])

    def test_gui_available_without_translation_or_framebuffers(self):
        mux=load_module('gui_test_mux',ROOT/'tools'/'ti990_mux.py')
        # Headless fake Tk exercises actual GUI callback wiring, not a display.
        widgets=[]; callbacks=[]
        class Widget:
            def __init__(self,*a,**kw):self.kw=kw; widgets.append(self)
            def pack(self,*a,**kw):pass
            def config(self,**kw):self.kw.update(kw)
            def title(self,*a):pass
            def configure(self,**kw):pass
            def after(self,*a):pass
            def mainloop(self):pass
            def delete(self,*a):pass
            def insert(self,*a):pass
        class Var:
            def __init__(self,value):self.value=value
            def get(self):return self.value
        import types
        tk=types.SimpleNamespace(Tk=Widget,Frame=Widget,Label=Widget,Button=Widget,Text=Widget,IntVar=Var,Radiobutton=Widget)
        r=self.recorder()
        class ImmediateThread:
            def __init__(self,target,**kw):self.target=target
            def start(self):self.target()
        with mock.patch.dict(sys.modules,{'tkinter':tk}),mock.patch.object(mux.threading,'Thread',ImmediateThread):
            mux.start_fb_gui({},[],r)
        rotate=next(w for w in widgets if w.kw.get('text')=='Flush & rotate')
        rotate.kw['command'](); self.assertEqual(r.controls.qsize(),1)
        self.assertEqual(len(list(self.directory.glob('mirror_*.jsonl'))),1)
        r.poll_controls({}); self.assertTrue(r.close()); self.assertEqual(len(list(self.directory.glob('mirror_*.jsonl'))),2)


class PTYIntegrationTests(unittest.TestCase):
    def run_mux(self,script,translation,mirror_enabled):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); master,slave=pty.openpty()
            prefix=str(root/'tty'); capture=root/'capture'
            log=open(root/'mux.log','wb')
            command=[sys.executable,str(script),'--port',os.ttyname(slave),'--channels','2','--prefix',prefix]
            if translation:command+=['--ti911']
            if mirror_enabled:command+=['--mirror','--mirror-dir',str(capture)]
            process=subprocess.Popen(command,stdout=log,stderr=log)
            endpoint=None
            def read_until(fd,needle,timeout=4):
                data=bytearray(); deadline=time.monotonic()+timeout
                while needle not in data:
                    left=deadline-time.monotonic()
                    if left<=0:raise AssertionError(f'PTY timeout: wanted {needle!r}, got {bytes(data)!r}')
                    ready,_,_=select.select([fd],[],[],left)
                    if ready:data.extend(os.read(fd,65536))
                return bytes(data)
            try:
                wait_until(lambda:Path(prefix+'1').exists() or process.poll() is not None)
                self.assertIsNone(process.poll(),(root/'mux.log').read_text())
                endpoint=os.open(prefix+'1',os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
                host=b'\x1b[Ahi\x1d\x00\r' if translation else bytes(range(256))*3
                os.write(endpoint,host)
                expected_data=(b'\x0bhi\x1d\x00\r' if translation else host)
                expected_tx=b'\x1d1'+expected_data.replace(b'\x1d',b'\x1d\x1d')
                # Long PTY reads can split at 512 bytes; framing remains identical.
                observed_tx=read_until(master,expected_tx)
                device=b'\x1d1HELLO\x00\x1d\x1d\r\n'
                os.write(master,device)
                observed_pty=read_until(endpoint,b'HELLO' if translation else b'HELLO\x00\x1d\r\n')
                # Drain any immediately pending framebuffer suffix.
                while select.select([endpoint],[],[],.1)[0]:observed_pty+=os.read(endpoint,65536)
                if mirror_enabled:
                    os.kill(process.pid,signal.SIGUSR1)
                    wait_until(lambda:len(list(capture.glob('mirror_*.jsonl')))>1)
                process.send_signal(signal.SIGTERM); self.assertEqual(process.wait(7),0)
                if mirror_enabled:
                    rs=records(capture)
                    self.assertEqual(wire(rs,TX),observed_tx)
                    self.assertEqual(wire(rs,RX),device)
                    self.assertEqual(validate([capture])['issues'],[])
                else:self.assertFalse(capture.exists())
                return observed_tx,observed_pty
            finally:
                if process.poll() is None:process.kill(); process.wait()
                if endpoint is not None:os.close(endpoint)
                os.close(master); os.close(slave); log.close()

    def test_real_ptys_original_off_on_translation_disabled(self):
        baseline=self.run_mux(ROOT/'tests'/'fixtures'/'original_ti990_mux.py',False,False)
        self.assertEqual(self.run_mux(ROOT/'tools'/'ti990_mux.py',False,False),baseline)
        self.assertEqual(self.run_mux(ROOT/'tools'/'ti990_mux.py',False,True),baseline)

    def test_real_ptys_original_off_on_translation_enabled(self):
        baseline=self.run_mux(ROOT/'tests'/'fixtures'/'original_ti990_mux.py',True,False)
        self.assertEqual(self.run_mux(ROOT/'tools'/'ti990_mux.py',True,False),baseline)
        self.assertEqual(self.run_mux(ROOT/'tools'/'ti990_mux.py',True,True),baseline)

if __name__=='__main__':unittest.main(verbosity=2)
