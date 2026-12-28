"""Stage21 real-file assessed-session tests; Alpha/kernel/authority are fixtures."""
import ast
import copy
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import promote_y2k_assessed_main as m
import prepare_y2k_checkpoint as s19
import test_y2k_main_promotion as old
from test_y2k_main_promotion import h,put,NEW,OLDSHA,NEWSHA
ASSESSED=NEW[:-1]+bytes([NEW[-1]^1]);ASSESSED_SHA=m.sha(ASSESSED)


def rewrite(path,data,mode=0o400):
    if path.exists():path.chmod(0o600)
    return put(path,data,mode)


class AssessedFixture(old.FixtureContext):
    def __init__(self,base):
        super().__init__(base)
        self.folder=self.parent/m.FOLDER;self.marker=self.parent/m.MARKER
        self.a.own_fp=h.fingerprint(put(base/'old-stage19-procedure',b'FIXTURE-STAGE19'))
        self.m=SimpleNamespace(NewDirectory=s19.NewDirectory,copy_image=s19.copy_image,READY_STATUS=s19.READY_STATUS,
            BASELINE=s19.BASELINE,PORTS=s19.PORTS,config_bytes=s19.config_bytes)
        self.a.snapshot=self.snapshot
        self.a.printer_check=self.printer_policy
        self.r.update(status=s19.READY_STATUS,procedure=self.a.own_fp,storage=self.storage(),
            accepted_snapshot_digest=s19.BASELINE,destination=str(self.a.target))
        self.r['printer']=self.printer_policy(self.a.target/'run-ready',self.r['printer'],empty=True)
        self.inputs={key:h.fingerprint(put(base/key,b'FIXTURE-'+key.encode())) for key in ('exe','rom')}
        self.runtime=Path(self.r['copies']['disposable_runtime']['path'])
        self.runtime.write_bytes(ASSESSED)
        Path(self.r['printer']['target']).write_bytes(b'LOCAL BOOT AND USABILITY PRINT\n')
        self.work=self.a.target/'run-ready';self.capture=self.work/'capture-01';self.capture.mkdir(mode=0o700)
        for name,data in [('input.raw',b'operator guest interactions'),('output.raw',b'boot and normal return'),('timing.log',b'fixture timing')]:put(self.capture/name,data)
        self.finish_evidence()
    def printer_policy(self,work,expected,empty=False):
        target=Path(expected['target']);m.need((work/'lp01.out').is_symlink() and os.readlink(work/'lp01.out')==str(target),'Fixture route differs')
        s=target.stat()
        if empty:m.need(s.st_size==0,'Fixture requires empty target')
        fp=h.fingerprint(target);identity={key:fp[key] for key in ('device','inode','bytes','uid','links','mode','mtime_ns','ctime_ns')}
        return dict(symlink=str(work/'lp01.out'),target=str(target),target_identity=identity,mount={'fixture_async':True},inode_flags_hex='0x80000',root=self.root_policy)
    def finish_evidence(self):
        self.ready_fp=h.fingerprint(rewrite(self.a.target/'READY-RECEIPT.json',m.encoded(self.r)))
        intent=dict(status='ONE_USE_INTERACTIVE_START_INTENT',cwd=str(self.work),ready_receipt=self.ready_fp,
            disk=self.r['copies']['disposable_runtime'],printer=self.r['printer'],ports=list(self.m.PORTS),automatic_guest_input=False,**self.inputs)
        rewrite(self.work/'START-INTENT.json',m.encoded(intent))
        closed=dict(status='INTERACTIVE_CAPTURE_CLOSED_NOT_AUTOMATIC_GUEST_ACCEPTANCE',returncode=0,
            runtime=h.fingerprint(self.runtime),printer=self.printer_policy(self.work,self.r['printer']),
            capture_logs={key:h.fingerprint(self.capture/name) for key,name in [('input','input.raw'),('output','output.raw'),('timing','timing.log')]},
            original_preservation_digest=self.m.BASELINE,frozen_copies_preserved=True,automatic_guest_input=False,primary_replaced=False)
        rewrite(self.work/'CLOSED-RECEIPT.json',m.encoded(closed))
    def snapshot(self):
        for expected in self.old['protected_records']:m.need(h.fingerprint(expected['path'])==expected,'Original snapshot changed')
        return copy.deepcopy(self.old)
    def ready(self):
        self.ready_count+=1;m.need(self.ready_count!=self.fail_ready,'Injected readiness failure')
        return m.Context.ready(self)


class AssessedPromotion(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.root.chmod(0o700);self.c=AssessedFixture(self.root);self.state={}
        for name,value in [('SIZE',len(ASSESSED)),('OLD_SHA',OLDSHA),('FROZEN_SHA',NEWSHA),('NEW_SHA',ASSESSED_SHA),('READY_SHA',self.c.ready_fp['sha256'])]:
            p=patch.object(m,name,value);p.start();self.addCleanup(p.stop)
    def load_closed(self):return json.loads((self.c.work/'CLOSED-RECEIPT.json').read_bytes())
    def change_closed(self,key,value):
        data=self.load_closed();data[key]=value;rewrite(self.c.work/'CLOSED-RECEIPT.json',m.encoded(data))
    def test_used_tree_nonempty_printer_and_different_runtime_accepted(self):
        before=m.used_session(self.c,self.c.r,self.c.ready_fp)
        result=m.promote(self.c,self.state)
        self.assertEqual(result['status'],m.STATUS);self.assertTrue(self.state['promotion_complete'])
        self.assertEqual((self.c.parent/'system.dsk').read_bytes(),ASSESSED)
        self.assertEqual((self.c.folder/m.ASSESSED).read_bytes(),ASSESSED)
        self.assertEqual(result['frozen_assessed_checkpoint']['mode'],0o400)
        self.assertEqual(result['primary']['mode'],0o600);self.assertEqual(result['previous_primary']['mode'],0o400)
        self.assertEqual(result['previous_primary']['inode'],self.c.old['primary']['inode'])
        self.assertEqual(result['checks']['unaffected_original_full_fingerprints'],139)
        self.assertEqual(result['checks']['authorized_main_path_transitions'],1)
        self.assertEqual(m.used_session(self.c,self.c.r,self.c.ready_fp),before)
        self.assertEqual(m.check_main(self.c)['status'],'ASSESSED_MAIN_AS_PROMOTED_STATE_VERIFIED_NO_LAUNCH')
        self.assertEqual(len({x['inode'] for x in [result['primary'],result['frozen_assessed_checkpoint'],before['runtime']]}),3)
        self.assertTrue(result['operator_reported_boot_and_usability_assessed']);self.assertFalse(result['cloud_boot_verified'])
    def test_preboot_bytes_are_not_accidentally_promoted(self):
        self.c.runtime.write_bytes(NEW)
        with self.assertRaisesRegex(RuntimeError,'operator-assessed'):m.promote(self.c,self.state)
        self.assertFalse(self.c.folder.exists())
    def test_unknown_runtime_sha_refused(self):
        self.c.runtime.write_bytes(b'UNKNOWN'+ASSESSED[7:])
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_optional_closure_absent_operator_authority_still_accepted(self):
        # Test-owned scratch only; production NEVER unlinks any evidence.
        (self.c.work/'CLOSED-RECEIPT.json').unlink()
        result=m.promote(self.c,self.state)
        self.assertIsNone(result['assessed_session']['closed_receipt'])
        self.assertIn('Operator assessment',result['assessed_session']['closure_basis'])
    def test_missing_start_intent_does_not_invent_one(self):
        (self.c.work/'START-INTENT.json').unlink()
        result=m.promote(self.c,self.state);self.assertIsNone(result['assessed_session']['start_intent'])
        self.assertFalse((self.c.work/'START-INTENT.json').exists())
    def test_nonzero_closure_contradiction_refused(self):
        self.change_closed('returncode',1)
        with self.assertRaisesRegex(RuntimeError,'Closure contradicts'):m.promote(self.c,self.state)
    def test_closure_wrong_old_preservation_digest_refused(self):
        self.change_closed('original_preservation_digest','different')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_closure_wrong_runtime_refused(self):
        self.change_closed('runtime',self.c.r['copies']['disposable_runtime'])
        with self.assertRaisesRegex(RuntimeError,'Closed runtime'):m.promote(self.c,self.state)
    def test_capture_log_mutation_refused(self):
        (self.c.capture/'output.raw').write_bytes(b'ALTERED')
        with self.assertRaisesRegex(RuntimeError,'Closed capture'):m.promote(self.c,self.state)
    def test_printer_mutation_after_closure_refused(self):
        Path(self.c.r['printer']['target']).write_bytes(b'ALTERED')
        with self.assertRaisesRegex(RuntimeError,'Closed runtime/printer'):m.promote(self.c,self.state)
    def test_frozen_checkpoint_mutation_refused(self):
        path=Path(self.c.r['copies']['checkpoint']['path']);path.chmod(0o600);path.write_bytes(ASSESSED);path.chmod(0o400)
        with self.assertRaisesRegex(RuntimeError,'Frozen preboot'):m.promote(self.c,self.state)
    def test_frozen_backup_mutation_refused(self):
        path=Path(self.c.r['copies']['internal_backup']['path']);path.chmod(0o600)
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_ready_seal_not_repinned(self):
        path=self.c.a.target/'READY-RECEIPT.json';rewrite(path,b'{}')
        with self.assertRaisesRegex(RuntimeError,'receipt seal'):m.promote(self.c,self.state)
    def test_wrong_runtime_inode_refused_even_same_assessed_hash(self):
        other=self.c.runtime.with_name('new-file');put(other,ASSESSED);os.replace(other,self.c.runtime)
        with self.assertRaisesRegex(RuntimeError,'identity differs'):m.promote(self.c,self.state)
    def test_start_intent_wrong_preparation_refused(self):
        path=self.c.work/'START-INTENT.json';data=json.loads(path.read_bytes());data['disk']['sha256']='wrong';rewrite(path,m.encoded(data))
        with self.assertRaisesRegex(RuntimeError,'Start intent'):m.promote(self.c,self.state)
    def test_extra_regular_notes_preserved(self):
        note=put(self.c.capture/'operator-notes.txt',b'assessed usable',0o400);fp=h.fingerprint(note)
        result=m.promote(self.c,self.state);self.assertEqual(h.fingerprint(note),fp)
        self.assertIn('run-ready/capture-01/operator-notes.txt',result['assessed_session']['evidence_tree'])
    def test_extra_session_symlink_refused(self):
        (self.c.capture/'alias').symlink_to(self.c.runtime)
        with self.assertRaisesRegex(RuntimeError,'Unexpected session symlink'):m.promote(self.c,self.state)
    def test_busy_source_refuses_before_destination(self):
        self.c.h.idle=lambda *args:(_ for _ in ()).throw(RuntimeError('busy'))
        with self.assertRaisesRegex(RuntimeError,'busy'):m.promote(self.c,self.state)
        self.assertFalse(self.c.folder.exists())
    def test_low_capacity_refuses_before_destination(self):
        self.c.low_space=True
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertFalse(self.c.folder.exists())
    def test_prior_stage20_partial_folder_preserved_and_refused(self):
        folder=self.c.parent/m.OLD_FOLDER;folder.mkdir();put(folder/'keep',b'KEEP')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertEqual((folder/'keep').read_bytes(),b'KEEP')
    def test_existing_marker_refused(self):
        put(self.c.marker,b'KEEP')
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
    def test_second_promotion_refused(self):
        m.promote(self.c,self.state)
        with self.assertRaises(RuntimeError):m.promote(self.c,{})
    def test_second_readiness_failure_preserves_original_and_two_new_copies(self):
        self.c.fail_ready=2
        with self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertEqual(h.fingerprint(self.c.parent/'system.dsk'),self.c.old['primary'])
        self.assertEqual((self.c.folder/m.SLOT).read_bytes(),ASSESSED)
        self.assertEqual((self.c.folder/m.ASSESSED).read_bytes(),ASSESSED)
    def test_source_changes_after_first_copy_no_switch_even_without_closure(self):
        (self.c.work/'CLOSED-RECEIPT.json').unlink();real=self.c.m.copy_image;calls=[0]
        def change(*args,**kwargs):
            result=real(*args,**kwargs);calls[0]+=1
            if calls[0]==1:os.utime(self.c.runtime,ns=(self.c.runtime.stat().st_atime_ns,self.c.runtime.stat().st_mtime_ns+1))
            return result
        with patch.object(self.c.m,'copy_image',side_effect=change),self.assertRaisesRegex(RuntimeError,'state changed during staging'):m.promote(self.c,self.state)
        self.assertEqual(h.fingerprint(self.c.parent/'system.dsk'),self.c.old['primary'])
    def test_extra_capture_appearing_during_staging_not_silently_rebaselined(self):
        real=self.c.m.copy_image;calls=[0]
        def change(*args,**kwargs):
            result=real(*args,**kwargs);calls[0]+=1
            if calls[0]==1:put(self.c.capture/'late-note',b'NEW EVIDENCE')
            return result
        with patch.object(self.c.m,'copy_image',side_effect=change),self.assertRaisesRegex(RuntimeError,'state changed during staging'):m.promote(self.c,self.state)
        self.assertEqual(h.fingerprint(self.c.parent/'system.dsk'),self.c.old['primary'])
    def test_copy_failure_no_switch(self):
        with patch.object(self.c.m,'copy_image',side_effect=OSError('ENOSPC')),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertEqual(h.fingerprint(self.c.parent/'system.dsk'),self.c.old['primary'])
    def test_exchange_failure_preserves_all(self):
        with patch.object(m,'exchange',side_effect=OSError('EXDEV')),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertEqual(h.fingerprint(self.c.parent/'system.dsk'),self.c.old['primary'])
        self.assertTrue(self.state['primary_switch_attempted'])
    def test_postexchange_failure_never_rolls_back(self):
        real=m.exchange
        def changed(*args):real(*args);(self.c.capture/'output.raw').write_bytes(b'CHANGED')
        with patch.object(m,'exchange',side_effect=changed),self.assertRaises(RuntimeError):m.promote(self.c,self.state)
        self.assertTrue(self.state['primary_switched']);self.assertEqual((self.c.parent/'system.dsk').read_bytes(),ASSESSED)
        self.assertEqual((self.c.folder/m.SLOT).read_bytes(),old.OLD)
    def test_final_receipt_failure_preserves_main_archive_marker_frozen_assessed(self):
        real=s19.NewDirectory.put
        def fail(obj,name,*args,**kwargs):
            if name=='PROMOTION-RECEIPT.json':raise OSError('receipt failure')
            return real(obj,name,*args,**kwargs)
        with patch.object(s19.NewDirectory,'put',new=fail),self.assertRaises(OSError):m.promote(self.c,self.state)
        self.assertTrue(self.c.marker.exists());self.assertEqual((self.c.folder/m.SLOT).read_bytes(),old.OLD)
        self.assertEqual((self.c.folder/m.ASSESSED).read_bytes(),ASSESSED)
    def test_check_refuses_later_legitimate_main_write_no_repin(self):
        m.promote(self.c,self.state);(self.c.parent/'system.dsk').write_bytes(b'NEXT PROCESS')
        with self.assertRaises(RuntimeError):m.check_main(self.c)
    def test_check_refuses_new_assessed_checkpoint_metadata_drift(self):
        m.promote(self.c,self.state);(self.c.folder/m.ASSESSED).chmod(0o600)
        with self.assertRaises(RuntimeError):m.check_main(self.c)
    def test_startup_sources_remain_byte_and_metadata_identical(self):
        before=m.startup(self.c);m.promote(self.c,self.state);self.assertEqual(m.startup(self.c),before)


class Locks(old.MainStartupLocks):
    def setUp(self):
        super().setUp();p=patch.object(old,'m',m);p.start();self.addCleanup(p.stop)


class Policy(unittest.TestCase):
    def test_wrong_host_both_modes_refuse(self):
        for mode in ('--promote','--check-main'):
            stream=io.StringIO()
            with patch.object(m.os,'getuid',return_value=1001),patch.object(m.sys,'argv',['x',mode]),patch('sys.stdout',stream):self.assertEqual(m.main(),2)
            self.assertEqual(json.loads(stream.getvalue())['status'],'STOP_ASSESSED_MAIN_PROMOTION_PRESERVE_ALL_NO_RETRY')
    def test_no_default_mode(self):
        with patch.object(m.sys,'argv',['x']),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_no_force_hash_override_reset_or_boot(self):
        for flag in ('--force','--sha256','--target','--resume','--rollback','--reset','--boot','--launch'):
            with patch.object(m.sys,'argv',['x',flag]),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_no_native_execution_mutation_or_old_ready_check(self):
        text=Path(m.__file__).read_text();tree=ast.parse(text)
        forbidden={'Popen','run','system','kill','terminate','unlink','remove','replace','rename','link','rmtree','ready_check','start_ready'}
        self.assertFalse([n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in forbidden])
    def test_production_assessed_hash_is_exact_operator_value(self):
        self.assertEqual(m.NEW_SHA,'18a076f0b6075cb27b3f2863ba343b336bb51de2b735bd1144ca1d0022623f75')
        self.assertNotEqual(m.NEW_SHA,m.FROZEN_SHA)
    def test_no_stage20_module_dependency(self):
        text=Path(m.__file__).read_text();self.assertNotIn('SYS300-Y2K-STAGE20-promote-main.py',text)


if __name__=='__main__':unittest.main()
