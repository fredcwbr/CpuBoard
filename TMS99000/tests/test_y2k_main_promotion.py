"""Stage20 tests: real small files/renameat2/fsync; explicit Alpha policy fixtures.
No real Alpha path, sudo, mapped block device or simulator is accessed.
"""
import copy
import ctypes
import errno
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
import promote_y2k_main as m
import prepare_y2k_checkpoint as s19
import check_y2k_checkpoint_destination as d
import check_y2k_committed as c17
WORK=Path(__file__).resolve().parents[5]
HFILE=WORK/'co-scientist-outputs/TI-990 SYS300 software catalog recovery/sys300-catalog/preflight_y2k_maintenance.py'
spec=importlib.util.spec_from_file_location('stage20_fixture_real_fingerprints',HFILE);h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
LP=WORK/'co-scientist-outputs/LP01-F1 closure and printer pace handover'
OLD=b'OLD-BASELINE'+bytes(range(256))*17
NEW=b'NEW-BASELINE'+bytes(reversed(range(256)))*17
OLDSHA=m.sha(OLD);NEWSHA=m.sha(NEW)


def put(path,data,mode=0o600):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);path.write_bytes(data);path.chmod(mode);return path


class FixtureContext:
    """140 real protected files; fake privilege/ports/ext4 policies, never CLI bypass."""
    def __init__(self,base):
        self.base=base;self.parent=base/'main';self.parent.mkdir(mode=0o700);self.uid=os.getuid();self.device=self.parent.stat().st_dev
        self.folder=self.parent/m.FOLDER;self.marker=self.parent/m.MARKER;self.events=[];self.ready_count=0
        self.fail_ready=0;self.low_space=False;self.bad_storage=False
        self.own=put(base/'new-procedure',b'unit-fixture');self.own_fp=h.fingerprint(self.own)
        primary=put(self.parent/'system.dsk',OLD)
        wrapper=put(self.parent/'LP01-start-pristine.sh',(LP/'LP01-start-pristine.sh').read_bytes(),0o755)
        cfg=put(self.parent/'host-reference.cfg',(WORK/'uploads/host-reference(3).cfg').read_bytes())
        helper=put(base/'LP01-F1 closure and printer pace handover/LP01-restart-isolated-spool.py',(LP/'LP01-restart-isolated-spool.py').read_bytes())
        olddir=self.parent/'historical';olddir.mkdir(mode=0o700)
        protected=[primary,wrapper,cfg,helper]+[put(olddir/('proof-%03d'%i),b'KEEP'+str(i).encode()) for i in range(136)]
        assert len(protected)==140
        spool=base/'tmspool';spool.mkdir(mode=0o700)
        oldtarget=put(spool/'old-private/lp01.out',b'');phase=olddir/'phase';phase.mkdir(mode=0o700)
        (phase/'lp01.out').symlink_to(oldtarget)
        target=self.parent/s19.TARGET;target.mkdir(mode=0o700)
        backup=target/'backup';backup.mkdir(mode=0o700);runtime=target/'run-ready';runtime.mkdir(mode=0o700)
        copies={key:h.fingerprint(put(path,NEW,mode)) for key,path,mode in [
            ('checkpoint',target/'system-after-Y2K-Migration.dsk',0o400),
            ('internal_backup',backup/'system-after-Y2K-Migration.dsk',0o400),
            ('disposable_runtime',runtime/'system.dsk',0o600)]}
        configuration=h.fingerprint(put(runtime/'session.cfg',s19.config_bytes(),0o400))
        printer=put(spool/'new-private/lp01.out',b'');(runtime/'lp01.out').symlink_to(printer)
        self.root_policy={'explicit_test_policy':True}
        self.h=SimpleNamespace(fingerprint=h.fingerprint,directory=h.directory,
            idle=lambda paths:self.events.append(('idle',tuple(map(str,paths)))),
            tools_and_ports=lambda ports:self.events.append(('ports',tuple(ports))))
        self.a=SimpleNamespace(target=target,p={'spool':spool,'spool_device':Path('/fixture/mapper/tmspool')})
        self.a.d=SimpleNamespace(unique=d.unique,validate_snapshot=self.validate_old)
        self.a.spool=SimpleNamespace(check_root=lambda *args:self.root_policy,check_link=self.link_policy)
        self.a.printer_check=self.printer_check
        assets={p:h.fingerprint(put(target/p,b'FIXTURE-ASSET',0o400)) for p in ['CREATION-INTENT.json','INITIAL-SHA256SUMS.txt','run-ready/RUN-READY.md']}
        self.old=dict(primary=h.fingerprint(primary),protected_records=[h.fingerprint(p) for p in protected],
            directories={str(path):h.directory(path,self.uid) for path in (self.parent,olddir,phase,helper.parent)},
            links={str(phase/'lp01.out'):str(oldtarget)},async_spool_root=self.root_policy,checked_ports=list(c17.PORTS))
        self.r=dict(preservation=copy.deepcopy(self.old),copies=copies,configuration=configuration,
            assets=assets,directories=[h.directory(path,self.uid) for path in (target,backup,runtime)],
            printer=self.printer_check(runtime,dict(target=str(printer))))
        self.ready_fp=h.fingerprint(put(target/'READY-RECEIPT.json',m.encoded(self.r),0o400))
        self.m=SimpleNamespace(NewDirectory=s19.NewDirectory,
            copy_image=lambda *args,**kwargs:s19.copy_image(*args,**kwargs,size=len(NEW),sha=NEWSHA))
    def validate_old(self,value):m.need(value==self.old,'Explicit old-snapshot fixture drifted')
    def ready(self):
        self.ready_count+=1;m.need(self.ready_count!=self.fail_ready,'Injected pre-switch readiness failure')
        m.need(h.fingerprint(self.parent/'system.dsk')==self.old['primary'],'Fixture primary changed before exchange')
        return copy.deepcopy(self.r),self.storage(),copy.deepcopy(self.ready_fp)
    def seals(self):m.need(h.fingerprint(self.own)==self.own_fp,'Fixture procedure changed')
    def storage(self):return dict(mapped_device='/dev/mapper/vgSDD-coSci',generation=2 if self.bad_storage else 1)
    def capacity(self,required):m.need(not self.low_space,'Injected capacity failure');return 2**34
    def printer_check(self,work,expected):
        target=Path(expected['target']);m.need((work/'lp01.out').is_symlink() and os.readlink(work/'lp01.out')==str(target),'Fixture private link changed')
        return dict(target=str(target),identity=h.fingerprint(target))
    def link_policy(self,link,target,*args):
        m.need(link.is_symlink() and os.readlink(link)==str(target),'Fixture old printer link changed')
        return dict(root=self.root_policy,inode_flags_hex='0x80000')


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.root.chmod(0o700)
    def test_real_exchange_preserves_both_inodes_no_links(self):
        left=self.root/'left';right=self.root/'right';left.mkdir();right.mkdir()
        a=put(left/'system.dsk',OLD);b=put(right/'slot',NEW);af=h.fingerprint(a);bf=h.fingerprint(b)
        fa=os.open(left,os.O_RDONLY|os.O_DIRECTORY);fb=os.open(right,os.O_RDONLY|os.O_DIRECTORY)
        try:m.exchange(fa,'system.dsk',fb,'slot')
        finally:os.close(fa);os.close(fb)
        self.assertEqual(a.read_bytes(),NEW);self.assertEqual(b.read_bytes(),OLD)
        self.assertEqual(h.fingerprint(a)['inode'],bf['inode']);self.assertEqual(h.fingerprint(b)['inode'],af['inode'])
        self.assertEqual((a.stat().st_nlink,b.stat().st_nlink),(1,1))
    def test_exchange_missing_slot_no_overwrite(self):
        path=put(self.root/'system.dsk',OLD);fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            with self.assertRaises(OSError):m.exchange(fd,'system.dsk',fd,'missing')
        finally:os.close(fd)
        self.assertEqual(path.read_bytes(),OLD)
    def test_exchange_components_refused(self):
        for name in ('..','x/y',''):
            with self.subTest(name=name),self.assertRaises(RuntimeError):m.exchange(-1,name,-1,'valid')
    def test_no_renameat2_no_fallback(self):
        with patch.object(m.ctypes,'CDLL',return_value=SimpleNamespace()),self.assertRaises(RuntimeError):m.exchange(-1,'a',-1,'b')
    def test_renameat2_error_propagates(self):
        def fake(*args):ctypes.set_errno(errno.EXDEV);return -1
        with patch.object(m.ctypes,'CDLL',return_value=SimpleNamespace(renameat2=fake)),self.assertRaises(OSError) as error:m.exchange(-1,'a',-1,'b')
        self.assertEqual(error.exception.errno,errno.EXDEV)


class Promotion(Files):
    def setUp(self):
        super().setUp();self.c=FixtureContext(self.root);self.state={}
        for name,value in [('SIZE',len(NEW)),('OLD_SHA',OLDSHA),('NEW_SHA',NEWSHA),('READY_SHA',self.c.ready_fp['sha256'])]:
            p=patch.object(m,name,value);p.start();self.addCleanup(p.stop)
    def test_actual_main_replaced_old_inode_frozen_and_all_originals_preserved(self):
        before=copy.deepcopy(self.c.old['primary']);result=m.promote(self.c,self.state)
        self.assertEqual(result['status'],m.STATUS);self.assertTrue(result['main_baseline_actually_updated'])
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),NEW)
        self.assertEqual((self.c.folder/m.SLOT).read_bytes(),OLD)
        self.assertEqual(result['previous_primary']['inode'],before['inode']);self.assertEqual(result['previous_primary']['mtime_ns'],before['mtime_ns'])
        self.assertEqual(result['previous_primary']['mode'],0o400);self.assertEqual(result['primary']['mode'],0o600)
        self.assertEqual(result['checks']['unaffected_original_full_fingerprints'],139)
        self.assertEqual(result['checks']['authorized_main_path_transitions'],1)
        self.assertTrue(self.state['promotion_complete']);self.assertFalse(result['simulator_started'])
        self.assertEqual(json.loads(self.c.marker.read_bytes())['primary'],result['primary'])
        self.assertTrue((self.c.folder/'PROMOTION-RECEIPT.json').exists())
        self.assertEqual(m.check_main(self.c)['status'],'PROMOTED_MAIN_BASELINE_VERIFIED_NO_LAUNCH')
    def test_second_promotion_refuses_no_replay(self):
        m.promote(self.c,self.state)
        with self.assertRaises(RuntimeError):m.promote(self.c,{})
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),NEW)
    def test_existing_folder_no_switch(self):
        self.c.folder.mkdir()
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),OLD)
    def test_existing_marker_no_switch(self):
        put(self.c.marker,b'KEEP')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertEqual(self.c.marker.read_bytes(),b'KEEP')
    def test_dangling_folder_no_switch(self):
        self.c.folder.symlink_to(self.root/'absent')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertTrue(self.c.folder.is_symlink())
    def test_first_ready_failure_no_folder(self):
        self.c.fail_ready=1
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertFalse(self.c.folder.exists())
    def test_second_ready_failure_keeps_staged_and_old_main(self):
        self.c.fail_ready=2
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),OLD)
        self.assertEqual((self.c.folder/m.SLOT).read_bytes(),NEW)
        self.assertFalse((self.c.folder/'PROMOTION-RECEIPT.json').exists())
    def test_copy_error_keeps_old_main(self):
        with patch.object(self.c.m,'copy_image',side_effect=OSError('injected ENOSPC')),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),OLD)
    def test_exchange_error_keeps_both_files(self):
        with patch.object(m,'exchange',side_effect=OSError('injected EXCHANGE failure')),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),OLD);self.assertEqual((self.c.folder/m.SLOT).read_bytes(),NEW)
        self.assertTrue(self.state['primary_switch_attempted']);self.assertNotIn('primary_switched',self.state)
    def test_postexchange_fsync_error_records_switched_preserves_old(self):
        real=m.exchange;sync=m.os.fsync;switched=[False]
        def fail_after(*args):real(*args);switched[0]=True
        def faulty_sync(fd):
            if switched[0]:raise OSError('injected post-exchange fsync failure')
            return sync(fd)
        with patch.object(m,'exchange',side_effect=fail_after),patch.object(m.os,'fsync',side_effect=faulty_sync),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertTrue(self.state['primary_switched']);self.assertEqual((self.c.folder/m.SLOT).read_bytes(),OLD)
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),NEW)
        self.assertFalse((self.c.folder/'PROMOTION-RECEIPT.json').exists())
    def test_archive_freeze_failure_no_rollback(self):
        with patch.object(m.os,'fchmod',side_effect=lambda *args:None):
            # No-op fchmod affects new metadata files too, but archive600 is detected.
            with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertTrue(self.state['primary_switched']);self.assertEqual((self.c.folder/m.SLOT).read_bytes(),OLD)
    def test_postexchange_unrelated_change_refused_no_rollback(self):
        real=m.exchange
        def change(*args):real(*args);put(self.c.parent/'historical/proof-000',b'CHANGED')
        with patch.object(m,'exchange',side_effect=change),self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertTrue(self.state['primary_switched']);self.assertFalse((self.c.folder/'PROMOTION-RECEIPT.json').exists())
    def test_frozen_source_change_detected(self):
        real=m.exchange
        def change(*args):
            real(*args);p=Path(self.c.r['copies']['checkpoint']['path']);p.chmod(0o600);p.write_bytes(OLD);p.chmod(0o400)
        with patch.object(m,'exchange',side_effect=change),self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertFalse((self.c.folder/'PROMOTION-RECEIPT.json').exists())
    def test_historical_inventory_change_detected(self):
        real=m.exchange
        def change(*args):real(*args);put(self.c.parent/'historical/UNEXPECTED',b'new')
        with patch.object(m,'exchange',side_effect=change),self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_source_receipt_metadata_change_detected(self):
        real=m.exchange
        def change(*args):real(*args);(self.c.a.target/'READY-RECEIPT.json').chmod(0o600)
        with patch.object(m,'exchange',side_effect=change),self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_current_marker_failure_preserves_actual_switch(self):
        real=s19.NewDirectory.put
        def fail(obj,name,*args,**kwargs):
            if name==m.MARKER:raise OSError('injected marker failure')
            return real(obj,name,*args,**kwargs)
        with patch.object(s19.NewDirectory,'put',new=fail),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertTrue(self.state['primary_switched']);self.assertEqual((self.c.folder/m.SLOT).read_bytes(),OLD)
    def test_final_receipt_failure_preserves_new_marker_and_old_inode(self):
        real=s19.NewDirectory.put
        def fail(obj,name,*args,**kwargs):
            if name=='PROMOTION-RECEIPT.json':raise OSError('injected final receipt failure')
            return real(obj,name,*args,**kwargs)
        with patch.object(s19.NewDirectory,'put',new=fail),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertTrue(self.c.marker.exists());self.assertEqual((self.c.folder/m.SLOT).read_bytes(),OLD)
    def test_low_space_no_target(self):
        self.c.low_space=True
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertFalse(self.c.folder.exists())
    def test_startup_wrapper_changed_refuses_before_folder(self):
        put(self.c.parent/'LP01-start-pristine.sh',b'WRONG')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertFalse(self.c.folder.exists())
    def test_startup_config_changed_refuses(self):
        put(self.c.parent/'host-reference.cfg',b'wrong disk')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_static_startup_reconciled_without_source_change(self):
        before=m.startup(self.c);m.promote(self.c,self.state);self.assertEqual(m.startup(self.c),before)
        self.assertTrue(before['existing_startup_reconciled']);self.assertTrue(before['wrapper_and_config_left_unchanged'])
    def test_check_after_legitimate_working_write_refuses_without_repin(self):
        m.promote(self.c,self.state);put(self.c.parent/'system.dsk',b'GUEST-CHANGED')
        with self.assertRaises(RuntimeError):m.check_main(self.c)
    def test_check_modified_current_marker_refuses(self):
        m.promote(self.c,self.state);self.c.marker.chmod(0o600);self.c.marker.write_bytes(b'WRONG')
        with self.assertRaises(RuntimeError):m.check_main(self.c)
    def test_check_modified_previous_main_refuses(self):
        m.promote(self.c,self.state);path=self.c.folder/m.SLOT;path.chmod(0o600);path.write_bytes(b'WRONG')
        with self.assertRaises(RuntimeError):m.check_main(self.c)
    def test_check_wrong_receipt_procedure_refuses(self):
        m.promote(self.c,self.state);self.c.own_fp['ctime_ns']+=1
        with self.assertRaises(RuntimeError):m.check_main(self.c)
    def test_mapped_storage_change_after_exchange_refuses(self):
        real=m.exchange
        def change(*args):real(*args);self.c.bad_storage=True
        with patch.object(m,'exchange',side_effect=change),self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertTrue(self.state['primary_switched'])


# Inherit only setup, not Files' exchange tests a second time.
for _name in tuple(k for k in Files.__dict__ if k.startswith('test_')):setattr(Promotion,_name,None)


class MainStartupLocks(Files):
    def context(self):
        c=m.Context.__new__(m.Context);c.base=self.root;c.parent=self.root/'main';c.parent.mkdir(mode=0o700)
        c.uid=os.getuid();c.h=h;c.start_lock=None
        a=s19.Alpha.__new__(s19.Alpha);a.parent=c.parent;a.uid=c.uid;a.h=h;a.locks=[]
        candidate=c.parent/'candidate';candidate.mkdir(mode=0o700);a.p={'candidate_dir':candidate};c.a=a
        folder=self.root/'LP01-F1 closure and printer pace handover';folder.mkdir(mode=0o775);folder.chmod(0o775)
        return c,folder/'.lp01-restart.lock'
    def test_all_three_cooperative_locks_held_and_parent_mode_preserved(self):
        import fcntl
        c,path=self.context();before=stat.S_IMODE(path.parent.stat().st_mode)
        try:
            c.lock(create=True)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode),before)
            for p in (c.parent,c.a.p['candidate_dir'],path):
                fd=os.open(p,os.O_RDONLY)
                try:self.assertRaises(BlockingIOError,fcntl.flock,fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                finally:os.close(fd)
        finally:c.close()
    def test_busy_main_launcher_lock_refuses_and_close_releases_dirs(self):
        import fcntl
        c,path=self.context();put(path,b'');held=os.open(path,os.O_RDWR)
        try:
            fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):c.lock(create=True)
            c.close();fd=os.open(c.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            finally:os.close(fd)
        finally:c.close();os.close(held)
    def test_check_mode_does_not_create_legacy_lock(self):
        c,path=self.context()
        try:
            with self.assertRaises(FileNotFoundError):c.lock(create=False)
            self.assertFalse(path.exists())
        finally:c.close()
    def test_existing_lock_fingerprint_unchanged(self):
        c,path=self.context();put(path,b'');before=h.fingerprint(path)
        try:c.lock(create=False);self.assertEqual(h.fingerprint(path),before)
        finally:c.close()
    def test_symlink_lock_refused_without_touching_target(self):
        c,path=self.context();target=put(self.root/'keep',b'KEEP');path.symlink_to(target)
        try:
            with self.assertRaises(OSError):c.lock(create=True)
            self.assertEqual(target.read_bytes(),b'KEEP')
        finally:c.close()
    def test_unsafe_lock_mode_preserved_and_refused(self):
        c,path=self.context();put(path,b'KEEP',0o644)
        try:
            with self.assertRaises(RuntimeError):c.lock(create=True)
            self.assertEqual(path.read_bytes(),b'KEEP');self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o644)
        finally:c.close()


for _name in tuple(k for k in Files.__dict__ if k.startswith('test_')):setattr(MainStartupLocks,_name,None)


class Policy(unittest.TestCase):
    def test_wrong_uid_no_alpha_access(self):
        out=io.StringIO()
        with patch.object(m.os,'getuid',return_value=1001),patch.object(m.sys,'argv',['x','--promote']),patch('sys.stdout',out):self.assertEqual(m.main(),2)
        self.assertEqual(json.loads(out.getvalue())['status'],'STOP_MAIN_PROMOTION_PRESERVE_ALL_NO_RETRY')
    def test_no_implicit_mode(self):
        with patch.object(m.sys,'argv',['x']),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_no_force_resume_launch_options(self):
        for flag in ('--force','--resume','--target','--repin','--launch','--rollback','--restore'):
            with self.subTest(flag=flag),patch.object(m.sys,'argv',['x',flag]),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_never_calls_legacy_or_native_launcher(self):
        import ast
        tree=ast.parse(Path(m.__file__).read_text());bad={'Popen','run','system','kill','terminate','unlink','remove','replace','rename','link','rmtree'}
        self.assertFalse([n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in bad])
    def test_physical_sd_names_not_pinned(self):
        text=Path(m.__file__).read_text();self.assertNotIn("'/dev/sde'",text);self.assertNotIn("'/dev/sdd'",text)
    def test_startup_helper_has_dynamic_main_not_historical_digest(self):
        data=(LP/'LP01-restart-isolated-spool.py').read_bytes();self.assertEqual(m.sha(data),m.HELPER_SHA)
        text=data.decode();self.assertIn("disk = RUN / 'system.dsk'",text)
        self.assertNotIn(m.OLD_SHA,text);self.assertNotIn(m.NEW_SHA,text)


if __name__=='__main__':unittest.main()
