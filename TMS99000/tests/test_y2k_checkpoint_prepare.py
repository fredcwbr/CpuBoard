"""Stage19 host-only tests. Real small-file copies and explicit Alpha fixtures.
No real Alpha path/sudo/block ioctl/listener/simulator is used or authorized.
"""
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import prepare_y2k_checkpoint as m
import check_y2k_checkpoint_destination as d
WORKSPACE=Path(__file__).resolve().parents[5]
HELPER=WORKSPACE/'co-scientist-outputs/TI-990 SYS300 software catalog recovery/sys300-catalog/preflight_y2k_maintenance.py'
spec=importlib.util.spec_from_file_location('stage19_test_real_fingerprint',HELPER)
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
PAYLOAD=(bytes(range(256))*33)+b'END'
SHA=m.digest(PAYLOAD)


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.root.chmod(0o700);self.uid=os.getuid();self.dev=self.root.stat().st_dev
        self.dir=m.NewDirectory(self.root,self.uid,self.dev);self.addCleanup(self.dir.close)
    def put(self,name,data=PAYLOAD):
        p=self.root/name;p.write_bytes(data);p.chmod(0o600);return p


class NewFiles(Temp):
    def test_new_frozen_file(self):
        self.dir.put('f',b'abc');self.assertEqual((self.root/'f').read_bytes(),b'abc')
        self.assertEqual(stat.S_IMODE((self.root/'f').stat().st_mode),0o400)
    def test_existing_preserved(self):
        p=self.put('f',b'KEEP')
        with self.assertRaises(FileExistsError):self.dir.put('f',b'REPLACE')
        self.assertEqual(p.read_bytes(),b'KEEP')
    def test_dangling_link_refused(self):
        p=self.root/'f';p.symlink_to(self.root/'missing')
        with self.assertRaises(FileExistsError):self.dir.put('f',b'REPLACE')
        self.assertTrue(p.is_symlink());self.assertFalse((self.root/'missing').exists())
    def test_existing_child_preserved(self):
        (self.root/'child').mkdir()
        with self.assertRaises(FileExistsError):self.dir.child('child')
    def test_child_mode(self):
        child=self.dir.child('child')
        try:self.assertEqual(child.record()['mode'],0o700)
        finally:child.close()
    def test_invalid_components(self):
        for name in ('','.','..','../outside','a/b'):
            with self.subTest(name=name),self.assertRaises(RuntimeError):self.dir.open_new(name)
    def test_parent_alias(self):
        alias=self.root/'alias';alias.symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(RuntimeError):m.NewDirectory(alias,self.uid,self.dev)
    def test_parent_mode_change(self):
        self.root.chmod(0o750)
        with self.assertRaises(RuntimeError):self.dir.put('f',b'x')
        self.root.chmod(0o700)
    def test_parent_replacement_detected(self):
        original=self.root/'real';original.mkdir(mode=0o700);bound=m.NewDirectory(original,self.uid,self.dev)
        try:
            original.rename(self.root/'saved');original.mkdir(mode=0o700)
            with self.assertRaises(RuntimeError):bound.put('f',b'unsafe')
            self.assertFalse((original/'f').exists());self.assertFalse((self.root/'saved/f').exists())
        finally:bound.close()
    def test_wrong_expected_parent(self):
        expected=self.dir.record();expected['inode']+=1
        with self.assertRaises(RuntimeError):m.NewDirectory(self.root,self.uid,self.dev,expected)
    def test_wrong_owner_or_device(self):
        for uid,dev in [(self.uid+1,self.dev),(self.uid,self.dev+1)]:
            with self.assertRaises(RuntimeError):m.NewDirectory(self.root,uid,dev)
    def test_short_writes(self):
        original=m.os.write
        with patch.object(m.os,'write',side_effect=lambda fd,data:original(fd,data[:7])):self.dir.put('f',PAYLOAD)
        self.assertEqual((self.root/'f').read_bytes(),PAYLOAD)
    def test_zero_write_partial_preserved(self):
        with patch.object(m.os,'write',return_value=0),self.assertRaises(RuntimeError):self.dir.put('f',PAYLOAD)
        self.assertTrue((self.root/'f').is_file());self.assertEqual((self.root/'f').stat().st_size,0)
    def test_interrupted_write_retried(self):
        original=m.os.write;calls=[0]
        def interrupted(fd,data):
            calls[0]+=1
            if calls[0]==1:raise InterruptedError()
            return original(fd,data)
        with patch.object(m.os,'write',side_effect=interrupted):self.dir.put('f',PAYLOAD)
        self.assertEqual((self.root/'f').read_bytes(),PAYLOAD)
    def test_fsync_failure_preserves_partial(self):
        with patch.object(m.os,'fsync',side_effect=OSError('injected fsync')),self.assertRaises(OSError):self.dir.put('f',PAYLOAD)
        self.assertEqual((self.root/'f').read_bytes(),PAYLOAD)


class Copies(Temp):
    def setUp(self):
        super().setUp();self.src=self.put('source');self.before=h.fingerprint(self.src)
    def run_copy(self,name='copy',frozen=True,expected=None,sha=SHA,size=len(PAYLOAD)):
        return m.copy_image(h,self.src,expected or self.before,self.dir,name,frozen,size,sha)
    def test_complete_frozen_full_copy(self):
        fp=self.run_copy();self.assertEqual(fp['sha256'],SHA);self.assertEqual(fp['mode'],0o400)
        self.assertNotEqual(fp['inode'],self.before['inode']);self.assertEqual(h.fingerprint(self.src),self.before)
        self.assertEqual((self.root/'copy').read_bytes(),PAYLOAD)
    def test_ready_copy_writable(self):self.assertEqual(self.run_copy(frozen=False)['mode'],0o600)
    def test_three_distinct_images(self):
        fps=[self.run_copy(str(i),i<2) for i in range(3)]
        self.assertEqual(len({x['inode'] for x in fps}|{self.before['inode']}),4)
    def test_existing_output_no_overwrite(self):
        p=self.put('copy',b'KEEP')
        with self.assertRaises(FileExistsError):self.run_copy()
        self.assertEqual(p.read_bytes(),b'KEEP');self.assertEqual(h.fingerprint(self.src),self.before)
    def test_hardlink_output_preserved(self):
        p=self.root/'copy';p.hardlink_to(self.src)
        with self.assertRaises(ValueError):self.run_copy()
        self.assertEqual(p.read_bytes(),PAYLOAD)
    def test_changed_source_refuses_before_creation(self):
        self.src.write_bytes(b'changed')
        with self.assertRaises(RuntimeError):self.run_copy()
        self.assertFalse((self.root/'copy').exists())
    def test_wrong_authority(self):
        with self.assertRaises(RuntimeError):self.run_copy(sha='0'*64)
        self.assertFalse((self.root/'copy').exists())
    def test_source_changed_during_stream(self):
        read=m.os.read;done=[False]
        def raced(fd,n):
            result=read(fd,n)
            if result and not done[0] and (self.root/'copy').exists():
                done[0]=True
                with self.src.open('ab') as f:f.write(b'x')
            return result
        with patch.object(m.os,'read',side_effect=raced),self.assertRaises((RuntimeError,ValueError)):self.run_copy()
        self.assertTrue((self.root/'copy').exists())
    def test_source_same_bytes_new_metadata_during_stream(self):
        write=m.os.write
        def raced(fd,data):
            os.utime(self.src,ns=(1,self.before['mtime_ns']+10));return write(fd,data)
        with patch.object(m.os,'write',side_effect=raced),self.assertRaises(RuntimeError):self.run_copy()
        self.assertTrue((self.root/'copy').exists())
    def test_partial_write_error_does_not_erase(self):
        with patch.object(m.os,'write',side_effect=OSError('injected ENOSPC')),self.assertRaises(OSError):self.run_copy()
        self.assertTrue((self.root/'copy').exists());self.assertEqual(h.fingerprint(self.src),self.before)
    def test_reread_hash_failure(self):
        real=h.fingerprint
        def bad(p):
            r=real(p)
            if Path(p).name=='copy':r['sha256']='0'*64
            return r
        with patch.object(h,'fingerprint',side_effect=bad),self.assertRaises(RuntimeError):self.run_copy()
        self.assertEqual((self.root/'copy').read_bytes(),PAYLOAD)


class FixtureAlpha:
    """Explicit small fake host. Real copy/fsync/fingerprint, fake kernel/spool."""
    def __init__(self,root):
        self.parent=root;self.target=root/m.TARGET;self.uid=os.getuid();self.device=root.stat().st_dev
        self.own=root/'procedure';self.own.write_bytes(b'fixture-procedure');self.own.chmod(0o600)
        self.own_fp=h.fingerprint(self.own);src=root/'source';src.write_bytes(PAYLOAD);src.chmod(0o600)
        self.p={'candidate':src,'spool':root/'spool'};self.p['spool'].mkdir(mode=0o700)
        self.source_fp=h.fingerprint(src);self.h=SimpleNamespace(fingerprint=h.fingerprint,idle=lambda paths:self.events.append('idle'))
        self.events=[];self.calls=0;self.fail_snapshot=0;self.fail_storage=False;self.low_space=False
        self.before=dict(candidate=self.source_fp,directories={str(root):dict(path=str(root),device=self.device,inode=root.stat().st_ino,uid=self.uid,mode=0o700)},
            protected_records=[self.source_fp,self.own_fp],tools={'script':'/usr/bin/script'})
    def absent(self):m.need(not os.path.lexists(self.target),'existing fixture destination')
    def storage(self):
        self.events.append('storage')
        return dict(mapped_device='/dev/mapper/vgSDD-coSci',fixture_generation=2 if self.fail_storage and self.calls>1 else 1)
    def capacity(self,required):
        self.events.append(('space',required));m.need(not self.low_space,'injected low space');return 2**34
    def snapshot(self):
        self.calls+=1;self.events.append(('snapshot',self.calls))
        m.need(self.calls!=self.fail_snapshot,'injected changed protected object')
        m.need(h.fingerprint(self.p['candidate'])==self.source_fp,'fixture source changed')
        return copy.deepcopy(self.before)
    def printer_create(self,work):
        folder=self.p['spool']/'unique-private';folder.mkdir(mode=0o700);target=folder/'lp01.out';target.write_bytes(b'');target.chmod(0o600)
        (work/'lp01.out').symlink_to(target)
        return self.printer_check(work,dict(target=str(target)))
    def printer_check(self,work,printer,empty=True):
        path=Path(printer['target']);m.need(os.readlink(work/'lp01.out')==str(path),'fixture link changed')
        m.need(not empty or path.stat().st_size==0,'fixture printer nonempty')
        return dict(target=str(path),symlink=str(work/'lp01.out'),target_identity=h.fingerprint(path),
            mount={'explicit_unit_fixture':True},inode_flags_hex='0x80000',root={'explicit_unit_fixture':True})


class Pipeline(Temp):
    def setUp(self):
        super().setUp();self.a=FixtureAlpha(self.root);self.state={}
        real=m.copy_image
        self.copier=patch.object(m,'copy_image',side_effect=lambda *args,**kw:real(*args,**kw,size=len(PAYLOAD),sha=SHA))
        self.copier.start();self.addCleanup(self.copier.stop)
        self.hashpatch=patch.object(m,'FINAL_SHA',SHA);self.hashpatch.start();self.addCleanup(self.hashpatch.stop)
    def test_one_go_complete_receipts_and_runready(self):
        r=m.prepare(self.a,self.state)
        self.assertEqual(r['status'],m.READY_STATUS);self.assertTrue(self.state['preparation_complete'])
        self.assertEqual(self.a.calls,2);self.assertFalse(r['simulator_started']);self.assertEqual(len(r['copies']),3)
        receipt=json.loads((self.a.target/'READY-RECEIPT.json').read_bytes())
        self.assertEqual(receipt['copies'],r['copies']);self.assertEqual(receipt['preservation'],self.a.before)
        self.assertEqual((self.a.target/'run-ready/session.cfg').read_bytes(),m.config_bytes())
        self.assertTrue((self.a.target/'run-ready/lp01.out').is_symlink())
        self.assertEqual(h.fingerprint(self.a.p['candidate']),self.a.source_fp)
        self.assertEqual({x['mode'] for k,x in r['copies'].items() if k!='disposable_runtime'},{0o400})
        self.assertEqual(r['copies']['disposable_runtime']['mode'],0o600)
        self.assertFalse((self.a.target/'run-ready/START-INTENT.json').exists())
        self.assertEqual(self.a.events[0],'storage')
    def test_existing_target_refuses_without_snapshot(self):
        self.a.target.mkdir()
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.assertEqual(self.a.calls,0)
    def test_dangling_target_refuses(self):
        self.a.target.symlink_to(self.root/'missing')
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.assertTrue(self.a.target.is_symlink())
    def test_first_snapshot_failure_no_destination(self):
        self.a.fail_snapshot=1
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.assertFalse(self.a.target.exists())
    def test_second_snapshot_failure_preserves_three_no_ready(self):
        self.a.fail_snapshot=2
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.assertTrue((self.a.target/'system-after-Y2K-Migration.dsk').exists())
        self.assertTrue((self.a.target/'backup/system-after-Y2K-Migration.dsk').exists())
        self.assertTrue((self.a.target/'run-ready/system.dsk').exists())
        self.assertFalse((self.a.target/'READY-RECEIPT.json').exists())
    def test_failure_during_second_copy_keeps_first(self):
        real=m.copy_image.side_effect;calls=[0]
        def fail(*args,**kw):
            calls[0]+=1
            if calls[0]==2:raise OSError('injected second copy failure')
            return real(*args,**kw)
        with patch.object(m,'copy_image',side_effect=fail),self.assertRaises(OSError):m.prepare(self.a,self.state)
        self.assertEqual((self.a.target/'system-after-Y2K-Migration.dsk').read_bytes(),PAYLOAD)
        self.assertFalse((self.a.target/'READY-RECEIPT.json').exists())
    def test_no_implicit_resume_after_failure(self):
        self.a.fail_snapshot=2
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.a.fail_snapshot=0
        with self.assertRaises(RuntimeError):m.prepare(self.a,{})
        self.assertFalse((self.a.target/'READY-RECEIPT.json').exists())
    def test_low_space_no_target(self):
        self.a.low_space=True
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.assertFalse(self.a.target.exists())
    def test_mapped_storage_change_after_copies_blocks_ready(self):
        self.a.fail_storage=True
        with self.assertRaises(RuntimeError):m.prepare(self.a,self.state)
        self.assertFalse((self.a.target/'READY-RECEIPT.json').exists())
    def test_receipt_creation_fails_preserves_all(self):
        real=m.NewDirectory.put
        def fail(obj,name,*args,**kw):
            if name=='READY-RECEIPT.json':raise OSError('injected receipt failure')
            return real(obj,name,*args,**kw)
        with patch.object(m.NewDirectory,'put',new=fail),self.assertRaises(OSError):m.prepare(self.a,self.state)
        self.assertEqual(len(self.state['completed_copy_roles']),3);self.assertNotIn('preparation_complete',self.state)
    def test_printer_failure_preserves_copies(self):
        with patch.object(self.a,'printer_create',side_effect=OSError('fixture printer refusal')),self.assertRaises(OSError):m.prepare(self.a,self.state)
        self.assertEqual(len(self.state['completed_copy_roles']),3)
        self.assertFalse((self.a.target/'READY-RECEIPT.json').exists())


class Ready(Pipeline):
    # Do not inherit Pipeline's test methods twice: only the setup is reused below.
    def setUp(self):
        Pipeline.setUp(self)
        self.a.h.directory=h.directory
        self.a.d=SimpleNamespace(unique=d.unique,baseline=lambda report:m.BASELINE if report==self.a.before else 'WRONG')
        self.sizes=patch.object(m,'IMAGE_BYTES',len(PAYLOAD));self.sizes.start();self.addCleanup(self.sizes.stop)
        self.prepared=m.prepare(self.a,self.state)
    def test_ready_check_success_no_mutation(self):
        before=h.fingerprint(self.a.target/'READY-RECEIPT.json');r,storage,fp=m.ready_check(self.a)
        self.assertEqual(fp,before);self.assertEqual(r['status'],m.READY_STATUS)
    def test_ready_runtime_changed_refused(self):
        path=self.a.target/'run-ready/system.dsk';path.write_bytes(PAYLOAD[::-1])
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
        self.assertFalse((self.a.target/'run-ready/capture-01').exists())
    def test_frozen_copy_changed_refused(self):
        path=self.a.target/'backup/system-after-Y2K-Migration.dsk';path.chmod(0o600);path.write_bytes(PAYLOAD[::-1]);path.chmod(0o400)
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def test_ready_extra_object_refuses(self):
        (self.a.target/'run-ready/capture-01').mkdir()
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def test_ready_start_intent_refuses_second_launch(self):
        (self.a.target/'run-ready/START-INTENT.json').write_bytes(b'KEEP')
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def test_ready_nonempty_printer_refuses(self):
        Path(self.prepared['printer']['target']).write_bytes(b'KEEP')
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def test_ready_bad_config_refuses(self):
        path=self.a.target/'run-ready/session.cfg';path.chmod(0o600);path.write_bytes(b'a d0 >F800 13 /WRONG\n')
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def test_ready_receipt_procedure_repin_refuses(self):
        self.a.own_fp['ctime_ns']+=1
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def start(self,answer=None,child=None):
        import ast
        def confirm(prompt):return ast.literal_eval(prompt.split(' exactly ',1)[1].rsplit(': ',1)[0])
        self.exe=self.root/'fixture-executable';self.exe.write_bytes(b'NOT AN ELF - NEVER EXECUTED')
        self.rom=self.root/'fixture-ROM';self.rom.write_bytes(b'NOT A ROM - NEVER EXECUTED')
        self.a.h.profile=lambda:dict(exe=self.exe,rom=self.rom)
        output=io.StringIO();output.isatty=lambda:True
        with patch.object(m.sys.stdin,'isatty',return_value=True),patch('sys.stdout',output),patch('builtins.input',side_effect=confirm if answer is None else lambda prompt:answer),patch.object(m.subprocess,'Popen',return_value=child) as popen:
            r=m.start_ready(self.a,self.state)
        return r,popen
    def test_declined_launch_no_capture(self):
        with self.assertRaises(RuntimeError):self.start(answer='NO')
        self.assertFalse((self.a.target/'run-ready/capture-01').exists())
    def test_dummy_interactive_normal_close_no_native_input(self):
        owner=self
        class Child:
            pid=123456789
            def wait(self):
                (owner.a.target/'run-ready/system.dsk').write_bytes(PAYLOAD[::-1]);return 0
            def poll(self):return 0
        r,popen=self.start(child=Child());self.assertEqual(r['returncode'],0)
        self.assertEqual(r['runtime']['sha256'],m.digest(PAYLOAD[::-1]))
        self.assertFalse(r['automatic_guest_input']);self.assertTrue(r['frozen_copies_preserved'])
        self.assertTrue((self.a.target/'run-ready/CLOSED-RECEIPT.json').is_file())
        argv=popen.call_args.args[0];self.assertEqual(argv[0],'/usr/bin/script')
        self.assertIn('--log-in',argv);self.assertIn('--log-out',argv);self.assertIn('--log-timing',argv)
        self.assertIn('--return',argv);self.assertIn('--flush',argv);self.assertTrue(argv[-1].startswith('exec '))
        self.assertNotIn('stdin',popen.call_args.kwargs)  # inherits foreground TTY; no guest injection pipe
        self.assertEqual(popen.call_args.kwargs['env']['SHELL'],'/bin/sh')
        self.assertFalse({'ENV','BASH_ENV','LD_PRELOAD','LD_LIBRARY_PATH'} & set(popen.call_args.kwargs['env']))
    def test_dummy_nonzero_capture_no_closed_receipt_or_replay(self):
        child=SimpleNamespace(pid=123456789,wait=lambda:7,poll=lambda:7)
        with self.assertRaises(RuntimeError):self.start(child=child)
        self.assertFalse((self.a.target/'run-ready/CLOSED-RECEIPT.json').exists())
        self.assertTrue((self.a.target/'run-ready/START-INTENT.json').exists())
        with self.assertRaises(RuntimeError):m.ready_check(self.a)
    def test_dummy_interruption_preserves_claim_no_signal(self):
        def interrupted():raise KeyboardInterrupt()
        child=SimpleNamespace(pid=123456789,wait=interrupted,poll=lambda:None)
        with self.assertRaises(KeyboardInterrupt):self.start(child=child)
        self.assertTrue(self.state['capture_process_may_still_be_live'])
        self.assertTrue((self.a.target/'run-ready/START-INTENT.json').is_file())
    def test_expired_foreground_confirmation_no_capture(self):
        import datetime
        real=datetime.datetime;calls=[0];base=real.now().astimezone()
        class Clock(real):
            @classmethod
            def now(cls,tz=None):
                calls[0]+=1
                value=base+datetime.timedelta(seconds=0 if calls[0]==1 else 181)
                return value if tz is None else value.astimezone(tz)
        with patch.object(m.datetime,'datetime',Clock),self.assertRaises(RuntimeError):self.start()
        self.assertFalse((self.a.target/'run-ready/capture-01').exists())
    def test_change_after_confirmation_no_capture(self):
        self.a.fail_snapshot=4
        with self.assertRaises(RuntimeError):self.start()
        self.assertFalse((self.a.target/'run-ready/capture-01').exists())
    def test_generated_launch_block_bash_syntax(self):
        import subprocess
        note=(self.a.target/'run-ready/RUN-READY.md').read_text();block=note.split('```bash\n',1)[1].split('```',1)[0]
        r=subprocess.run(['/bin/bash','-n'],input=block,text=True,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertIn('sha256sum -c -',block)


# Ready reuses ONLY setup machinery, not Pipeline's tests (which need an empty target).
for _test in tuple(name for name in Pipeline.__dict__ if name.startswith('test_')):
    setattr(Ready,_test,None)


class Exclusions(Temp):
    def test_other_process_cannot_take_held_lock(self):
        import fcntl,subprocess,sys
        fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            probe='import os,sys,fcntl;f=os.open(sys.argv[1],os.O_RDONLY|os.O_DIRECTORY);fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)'
            r=subprocess.run([sys.executable,'-I','-B','-c',probe,str(self.root)],capture_output=True)
            self.assertNotEqual(r.returncode,0);self.assertIn(b'BlockingIOError',r.stderr)
        finally:os.close(fd)
    def test_alpha_locks_held_during_whole_prepare(self):
        import fcntl
        a=FixtureAlpha(self.root);fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            before=a.snapshot
            def snapshot():
                other=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
                try:self.assertRaises(BlockingIOError,fcntl.flock,other,fcntl.LOCK_EX|fcntl.LOCK_NB)
                finally:os.close(other)
                return before()
            a.snapshot=snapshot
            real=m.copy_image
            with patch.object(m,'copy_image',side_effect=lambda *args,**kw:real(*args,**kw,size=len(PAYLOAD),sha=SHA)),patch.object(m,'FINAL_SHA',SHA):m.prepare(a,{})
        finally:os.close(fd)


class ProductionLocks(Temp):
    def alpha(self):
        a=m.Alpha.__new__(m.Alpha);a.parent=self.root;a.uid=self.uid;a.h=h;a.locks=[]
        p=self.root/'candidate';p.mkdir(mode=0o700);a.p={'candidate_dir':p};return a
    def test_both_actual_directory_locks_held_until_close(self):
        import fcntl
        a=self.alpha();a.lock()
        try:
            self.assertEqual(len(a.locks),2)
            for path in (a.parent,a.p['candidate_dir']):
                fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
                try:self.assertRaises(BlockingIOError,fcntl.flock,fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                finally:os.close(fd)
        finally:a.close()
        fd=os.open(a.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        finally:os.close(fd)
    def test_second_busy_lock_refuses_and_close_releases_first(self):
        import fcntl
        a=self.alpha();held=os.open(a.p['candidate_dir'],os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):a.lock()
            a.close()
            fd=os.open(a.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            finally:os.close(fd)
        finally:a.close();os.close(held)


class CaptureBackend(Temp):
    def test_real_script_dummy_zero_exit_capture(self):self.capture_case(0)
    def test_real_script_dummy_nonzero_propagation(self):self.capture_case(7)
    def capture_case(self,rc):
        import shlex,subprocess,sys
        tool=Path('/usr/bin/script')
        if not tool.exists():self.skipTest('util-linux script absent')
        logs={k:self.root/(k+'.log') for k in ('input','output','timing')}
        for path in logs.values():self.dir.put(path.name,b'',0o600)
        command='exec '+shlex.join([sys.executable,'-I','-B','-c',f'print("STAGE19_DUMMY_ONLY");raise SystemExit({rc})'])
        r=subprocess.run([str(tool),'--quiet','--return','--flush','--log-in',str(logs['input']),
            '--log-out',str(logs['output']),'--log-timing',str(logs['timing']),'--command',command],
            stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
        self.assertEqual(r.returncode,rc,r.stderr);self.assertIn(b'STAGE19_DUMMY_ONLY',r.stdout)
        self.assertIn(b'STAGE19_DUMMY_ONLY',logs['output'].read_bytes());self.assertGreater(logs['timing'].stat().st_size,0)
        self.assertEqual({stat.S_IMODE(path.stat().st_mode) for path in logs.values()},{0o600})


class Policy(unittest.TestCase):
    def test_three_image_budget(self):self.assertEqual(m.REQUIRED,983195440)
    def test_only_new_runtime_attached(self):
        cfg=m.config_bytes().decode();self.assertIn('a d0 >F800 13 system.dsk\n',cfg)
        self.assertNotIn('candidate.dsk',cfg);self.assertNotIn('/home/',cfg)
        for p in m.PORTS:self.assertIn(str(p),cfg)
        self.assertEqual(cfg.count('a d'),1)
    def test_no_physical_device_name_gate(self):
        source=Path(m.__file__).read_text()
        self.assertNotIn("'/dev/sde'",source);self.assertNotIn("'/dev/sdd'",source)
        self.assertIn("Path('/dev/mapper/vgSDD-coSci').stat()",source)
    def test_wrong_account_refuses_without_alpha_access(self):
        out=io.StringIO()
        with patch.object(m.os,'getuid',return_value=1001),patch.object(m.sys,'argv',['x','--prepare']),patch('sys.stdout',out):self.assertEqual(m.main(),2)
        self.assertEqual(json.loads(out.getvalue())['status'],'STOP_PRESERVE_ALL_NO_REPLAY_OR_CLEANUP')
    def test_no_default_action(self):
        with patch.object(m.sys,'argv',['x']),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_forbidden_modes(self):
        for flag in ('--force','--resume','--repin','--target','--restore','--boot','--kill'):
            with self.subTest(flag=flag),patch.object(m.sys,'argv',['x',flag]),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_launch_requires_terminal_before_touching_objects(self):
        with patch.object(m.sys.stdin,'isatty',return_value=False),self.assertRaises(RuntimeError):m.start_ready(None,{})
    def test_prepare_never_launches(self):
        import ast
        tree=ast.parse(Path(m.__file__).read_text());f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='prepare')
        self.assertFalse([n for n in ast.walk(f) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in ('Popen','run','send','kill','terminate')])
    def test_no_cleanup_or_signal_api(self):
        import ast
        tree=ast.parse(Path(m.__file__).read_text())
        blocked={'unlink','rmdir','remove','rmtree','rename','replace','truncate','kill','terminate','send_signal','symlink_to','hardlink_to'}
        self.assertFalse([n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in blocked])
    def test_snapshot_calls_check_not_lock_releasing_main(self):
        import ast
        tree=ast.parse(Path(m.__file__).read_text());f=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='snapshot')
        calls=[n.func.attr for n in ast.walk(f) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)]
        self.assertIn('check',calls);self.assertNotIn('main',calls)
    def test_no_input_in_prepare(self):
        import ast
        tree=ast.parse(Path(m.__file__).read_text());f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='prepare')
        self.assertFalse([n for n in ast.walk(f) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='input'])


if __name__=='__main__':unittest.main()
