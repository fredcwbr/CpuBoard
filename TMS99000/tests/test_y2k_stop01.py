"""STOP01 recovery regressions: no native/Alpha launch, no media writes.
Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import copy
import contextlib
import sys
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch
import recover_dx10_y2k_stop01 as rec
import preflight_y2k_recovery as policy
import preflight_y2k_recovery
import y2k_recovery_runtime as rt
from run_media_boot import Terminal
from y2k_test_evidence import evidence_path, workspace_root

SRC=Path(__file__).absolute().parent
WORK=SRC.parents[3]
# Locate workspace without assuming the output folder's depth.
WORK=workspace_root()
HELPER=WORK/'co-scientist-outputs/TI-990 SYS300 software catalog recovery/sys300-catalog/preflight_y2k_maintenance.py'


class ReadyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.events=[json.loads(x) for x in evidence_path('uploads/io.jsonl').read_bytes().splitlines()]
    def original_before_clear(self):
        s=rt.Session(Path('/tmp'),io.StringIO(),None,0);s.form_title='MODIFY PROGRAM IMAGE'
        for e in self.events[:1033]:
            if e['kind']=='terminal_rx':s.term.feed(bytes.fromhex(e['hex']))
        s.active_labels=s.labels();return s
    def split(self,chunks):
        s=self.original_before_clear();s.term.feed(bytes.fromhex(self.events[1033]['hex']));sent=[]
        s.send=lambda *a,**k:sent.append(a)
        chunks=iter(chunks)
        def pump(seconds):s.term.feed(next(chunks,b''))
        s.pump=pump
        value='>F894,>0695,>0606,>DDA0,>2626,>DDA0,>2632,>0584'
        self.assertEqual(s.await_field('VERIFICATION DATA',value),value);self.assertEqual(sent,[])
    def test_exact_alpha_split_clear_repaint(self):self.split([bytes.fromhex(self.events[1034]['hex'])])
    def test_alpha_repaint_bytewise(self):self.split([bytes([b]) for b in bytes.fromhex(self.events[1034]['hex'])])
    def test_alpha_repaint_seven_byte_chunks(self):
        data=bytes.fromhex(self.events[1034]['hex']);self.split([data[i:i+7] for i in range(0,len(data),7)])
    def test_alpha_repaint_arbitrary_boundaries(self):
        data=bytes.fromhex(self.events[1034]['hex'])
        for cut in (1,2,3,4,100,480,500,700,1900,len(data)-1):
            with self.subTest(cut=cut):self.split([data[:cut],data[cut:]])
    def test_persistent_blank_refused(self):
        s=self.original_before_clear();s.term.feed(b'\x1b[2J');s.pump=lambda seconds:None
        with self.assertRaisesRegex(RuntimeError,'readiness timeout'):s.await_field('VERIFICATION DATA','X',timeout=0)
    def test_wrong_form_refused(self):
        s=self.original_before_clear();s.form_title='OTHER FORM'
        with self.assertRaises(RuntimeError):s.await_field('VERIFICATION DATA',timeout=0)
    def test_duplicate_label_refused(self):
        s=self.original_before_clear();s.term.feed(b'\x1b[12;1HVERIFICATION DATA: DUPLICATE')
        with self.assertRaises(RuntimeError):s.await_field('VERIFICATION DATA',timeout=0)
    def test_wrong_cursor_row_refused(self):
        s=self.original_before_clear();s.term.y=23
        with self.assertRaises(RuntimeError):s.await_field('VERIFICATION DATA',timeout=0)
    def test_exact_value_wrong_cursor_column_not_accepted(self):
        s=self.original_before_clear();value=s.value('VERIFICATION DATA');s.term.x=0
        with self.assertRaises(RuntimeError):s.await_field('VERIFICATION DATA',value,timeout=0)
    def test_incomplete_ansi_sequence_not_ready(self):
        s=self.original_before_clear();s.term.feed(b'\x1b[')
        with self.assertRaises(RuntimeError):s.await_field('VERIFICATION DATA',timeout=0)
    def test_native_verification_error_refused(self):
        s=self.original_before_clear();s.term.feed(b'\x1b[15;1HVERIFICATION ERROR')
        with self.assertRaisesRegex(RuntimeError,'Native error'):s.await_field('VERIFICATION DATA',timeout=0)
    def test_wrong_value_not_reported_equal(self):
        s=self.original_before_clear();s.term.x=25+len(s.value('VERIFICATION DATA'))
        self.assertNotEqual(s.await_field('VERIFICATION DATA','WRONG',timeout=0),'WRONG')
    def test_field_control_characters_never_sent(self):
        s=self.original_before_clear();sent=[];s.send=lambda *a,**k:sent.append(a)
        for value in ('x\r','x\n','\x1b','x'*48,'é'):
            with self.subTest(value=value),self.assertRaises(RuntimeError):s.field('VERIFICATION DATA',value)
        self.assertEqual(sent,[])
    def test_field_never_enters_mismatch(self):
        s=self.original_before_clear();sent=[];s.send=lambda data,**kwargs:sent.append(data)
        s.await_field=lambda label,desired=rt.ANY,**kw: '' if desired is rt.ANY or desired=='' else 'WRONG'
        with self.assertRaisesRegex(RuntimeError,'mismatched'):s.field('VERIFICATION DATA','YES')
        self.assertEqual(s.field_retries,3);self.assertNotIn(b'\r',sent)
    def test_field_repaint_wait_does_not_retype_or_early_enter(self):
        s=self.original_before_clear();sent=[];calls=[]
        def wait(label,desired=rt.ANY,**kwargs):calls.append(desired);return '' if desired is rt.ANY else desired
        s.await_field=wait;s.send=lambda data,**kw:sent.append(data);s.record=lambda *a:None
        s.field('VERIFICATION DATA','YES')
        self.assertEqual(sent,[b'\x1b[23~',b'Y',b'E',b'S',b'\r']);self.assertEqual(s.field_retries,0)
    def test_submit_offset_precedes_enter_and_new_output(self):
        s=self.original_before_clear();s.raw.extend(b'OLD OUTPUT');seen=[]
        s.await_field=lambda label,desired=rt.ANY,**kw: '' if desired is rt.ANY else desired
        s.record=lambda *args:None
        def send(data,**kwargs):
            if data==b'\r':seen.append(s.last_submit_offset);s.raw.extend(b'NEW ACK')
        s.send=send;s.field('VERIFICATION DATA','YES')
        self.assertEqual(seen,[10]);self.assertEqual(s.last_submit_offset,10)
    def test_old_runtime_and_core_unchanged(self):
        self.assertEqual(hashlib.sha256((SRC/'y2k_persistent_runtime.py').read_bytes()).hexdigest(),'c8c2f476ba447026e4b4e858b54e85b88f81c3c4a7b7fc6afd35a9e82d4e7d32')
        self.assertEqual(hashlib.sha256((SRC/'apply_dx10_recovered_y2k.py').read_bytes()).hexdigest(),rec.CORE_SHA)


class PolicyTests(unittest.TestCase):
    """Exact uploaded control bytes; synthetic fingerprint/platform fixture.
    Real stat/alias/fuser/ext4 primitives retain the preserved477 safety tests.
    No Alpha path is created or media opened; this exercises the new policy.
    """
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.h=rec.pinned(HELPER,rec.PREFLIGHT_SHA,'test_readonly_primitives');self.p=self.h.profile()
        old=self.root/'maintenance-apply-01';(old/'phase-01').mkdir(parents=True,mode=0o700)
        for name,source in [('intent.json','intent.json'),('operations.jsonl','operations.jsonl'),('STOP.json','STOP.json'),
                            ('phase-01/session.cfg','session.cfg'),('phase-01/io.jsonl','io.jsonl')]:
            path=old/name;path.write_bytes(evidence_path('uploads/'+source).read_bytes());path.chmod(0o600)
        before=json.loads((old/'intent.json').read_bytes())['before'];self.before=before
        self.table={x['path']:copy.deepcopy(x) for x in before['protected_records']}
        self.table[str(self.p['candidate'])]['sha256']=policy.PARTIAL_SHA
        self.table[str(self.p['candidate'])]['mtime_ns']+=100
        self.table[str(self.p['candidate'])]['ctime_ns']+=100
        for name in policy.OLD_PINS:self.table[str(old/name)]=self.h.fingerprint(old/name)
        events=[json.loads(x) for x in (old/'operations.jsonl').read_bytes().splitlines()]
        self.printer=copy.deepcopy(events[1]['value']['printer']);target=self.printer['target']
        self.table[target]=dict(path=target,sha256=hashlib.sha256(b'').hexdigest(),**self.printer['target_identity'])
        self.bundle_file=self.root/'new-source';self.bundle_file.write_bytes(b'fixture source');self.bundle=[self.h.fingerprint(self.bundle_file)]
        self.table[str(self.bundle_file)]=copy.deepcopy(self.bundle[0])
        (old/'phase-01/candidate.dsk').symlink_to(self.p['candidate']);(old/'phase-01/lp01.out').symlink_to(target)
        self.p.update(uid=os.getuid(),recovery_dir=self.root,stopped_capture=old,capture=self.p['candidate_dir']/'maintenance-recovery-01',ports=tuple(range(24200,24220))+(25000,))
        self.real_load=self.h.load_json;self.calls=[]
        def load(path,sha):
            if Path(path)==self.p['prepare']:path=evidence_path('uploads/PREPARE-RECEIPT.json')
            if Path(path)==self.p['promotion']:path=evidence_path('uploads/PROMOTION-RECEIPT.json')
            return self.real_load(path,sha)
        self.h.load_json=load
        self.h.fingerprint=lambda path:copy.deepcopy(self.table[str(path)])
        self.h.directory=lambda path,uid:dict(path=str(path),device=1,inode=hash(str(path)),uid=uid,mode=0o700)
        self.spool=types.SimpleNamespace(check_root=lambda *a:copy.deepcopy(before['async_spool_root']),
            check_link=lambda *a,**k:copy.deepcopy(self.printer))
        self.free=patch.object(policy.shutil,'disk_usage',return_value=types.SimpleNamespace(free=128*1024*1024));self.free.start()
    def tearDown(self):self.free.stop();self.tmp.cleanup()
    def check(self):return policy.check(self.h,self.p,self.spool,self.bundle,quiet=lambda paths:self.calls.append(paths),runtime=lambda ports:{'fixture':True})
    def test_exact_reviewed_transition_accepted_without_capture(self):
        result=self.check();self.assertEqual(result['candidate']['sha256'],policy.PARTIAL_SHA)
        self.assertEqual(len(self.calls),2);self.assertFalse(os.path.lexists(self.p['capture']))
        self.assertEqual(result['remaining_mpi'],23)
    def test_candidate_old_hash_not_accepted(self):
        self.table[str(self.p['candidate'])]['sha256']=self.h.IMAGE_SHA
        with self.assertRaisesRegex(RuntimeError,'content changed'):self.check()
    def test_replaced_candidate_not_accepted(self):
        self.table[str(self.p['candidate'])]['inode']+=1
        with self.assertRaisesRegex(RuntimeError,'identity/shape'):self.check()
    def test_changed_source_not_accepted(self):
        self.table[str(self.p['source'])]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_primary_not_accepted(self):
        self.table[str(self.p['primary'])]['mode']=0o400
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_old_installed_driver_not_accepted(self):
        path=str(self.p['tools_dir']/'persistent-apply/apply_dx10_recovered_y2k.py');self.table[path]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_old_io_not_accepted(self):
        self.table[str(self.p['stopped_capture']/'phase-01/io.jsonl')]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_old_stop_not_accepted(self):
        self.table[str(self.p['stopped_capture']/'STOP.json')]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_old_journal_not_accepted(self):
        self.table[str(self.p['stopped_capture']/'operations.jsonl')]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_extra_old_capture_file_refused(self):
        (self.p['stopped_capture']/'extra').write_text('do not discard')
        with self.assertRaisesRegex(RuntimeError,'tree differs'):self.check()
    def test_changed_old_printer_inode_refused(self):
        self.printer['target_identity']['inode']+=1
        with self.assertRaisesRegex(RuntimeError,'printer replaced'):self.check()
    def test_changed_async_root_refused(self):
        root=copy.deepcopy(self.before['async_spool_root']);root['inode']+=1;self.spool.check_root=lambda *a:root
        with self.assertRaisesRegex(RuntimeError,'root identity'):self.check()
    def test_busy_holder_refused(self):
        def busy(paths):raise RuntimeError('busy fixture')
        with self.assertRaisesRegex(RuntimeError,'busy'):policy.check(self.h,self.p,self.spool,self.bundle,quiet=busy,runtime=lambda p:{})
    def test_busy_port_refused(self):
        def busy(ports):raise RuntimeError('port fixture')
        with self.assertRaisesRegex(RuntimeError,'port'):policy.check(self.h,self.p,self.spool,self.bundle,quiet=lambda p:None,runtime=busy)
    def test_new_bundle_drift_refused(self):
        self.table[str(self.bundle_file)]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_insufficient_space_refused(self):
        with patch.object(policy.shutil,'disk_usage',return_value=types.SimpleNamespace(free=0)),self.assertRaisesRegex(RuntimeError,'space'):self.check()


class FreshAckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.core=rec.load_models(SRC);cls.engine=rec.recovery_class(cls.core)
    def exercise(self,kind,response,*,success):
        stale=b'NEW IMAGE: NEW DATA : CHECKSUM = 0001 SELECT ONE OF THE FOLLOWING COMMAND GROUPS []'
        class Native:
            def __init__(self):self.raw=bytearray(stale);self.commands=0;self.fields=0;self.last_submit_offset=None
            def command(self,*args):self.commands+=1
            def checked_fields(self,values):
                self.fields+=1;self.last_submit_offset=len(self.raw)
                if kind!='MRF' or self.fields==2:self.raw.extend(response)
            def wait_raw(self,predicate,offset):
                data=bytes(self.raw[offset:])
                if not predicate(data):raise RuntimeError('No fresh ACK')
                return data
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);obj=self.engine.__new__(self.engine);obj.s=Native();obj.j=rt.Journal(root/'journal');obj.mpi_count=obj.mrf_count=0;obj.credentials=lambda:None
            edit=dict(task='TINFO',address=0x259a,offset=0x137a,old='0000',new='0001',old_relocation=[False],new_relocation=[False],checksum=1)
            def action():
                if kind=='MPI':obj.mpi(edit)
                elif kind=='MRF':obj.mrf('SYS300.E76R11',0,0,b'\0\0',b'\0\1')
                else:obj.utility('CC','COPY/CONCATENATE',['SOURCE','TARGET'])
            with (root/'trace').open('w') as trace:
                obj.trace=trace
                if success:action();self.assertIsNone(obj.j.pending)
                else:
                    with self.assertRaises(RuntimeError):action()
                    self.assertIsNotNone(obj.j.pending)
                    with self.assertRaises(RuntimeError):action()
                    self.assertEqual(obj.s.commands,1)
            obj.j.close();events=[json.loads(x) for x in (root/'journal').read_bytes().splitlines()]
            self.assertEqual(sum(e['kind']=='operation_acknowledged' for e in events),int(success))
    def test_mpi_fresh_ack(self):self.exercise('MPI',b'NEW IMAGE: CURRENT',success=True)
    def test_mpi_stale_ack_cannot_ack_current(self):self.exercise('MPI',b'',success=False)
    def test_mpi_error_after_stale_ack(self):self.exercise('MPI',b'VERIFICATION ERROR',success=False)
    def test_mrf_fresh_checksum(self):self.exercise('MRF',b'NEW DATA : CHECKSUM = 0001',success=True)
    def test_mrf_stale_correct_checksum_cannot_mask_wrong_current(self):self.exercise('MRF',b'NEW DATA : CHECKSUM = 0002',success=False)
    def test_mrf_verification_failure(self):self.exercise('MRF',b'VERIFICATION FAILED',success=False)
    def test_utility_fresh_menu(self):self.exercise('CC',b'SELECT ONE OF THE FOLLOWING COMMAND GROUPS []',success=True)
    def test_utility_stale_menu_refused(self):self.exercise('CC',b'',success=False)
    def test_utility_error_plus_fresh_menu_refused(self):self.exercise('CC',b'ERROR SELECT ONE OF THE FOLLOWING COMMAND GROUPS []',success=False)


class CliTests(unittest.TestCase):
    def exercise(self,*,mode='--recover',wrong_token=False,expired=False,late=False,midnight=False,zone=False,drift=False,tty=True,invalid_year=False,existing=False):
        real=datetime.datetime;base=real(2100 if invalid_year else 2026,12,17,23,58,tzinfo=datetime.timezone.utc)
        final=base+datetime.timedelta(seconds=14)
        if late:final=base+datetime.timedelta(seconds=121)
        if midnight:final=base+datetime.timedelta(minutes=3)
        if zone:final=final.astimezone(datetime.timezone(datetime.timedelta(hours=-3)))
        values=iter([base,base+datetime.timedelta(seconds=121 if expired else 1),final])
        class Moment:
            def __init__(self,value):self.value=value
            def astimezone(self):return self
            def __getattr__(self,name):return getattr(self.value,name)
            def __sub__(self,other):return self.value-other.value
        class Clock:
            @staticmethod
            def now():return Moment(next(values))
        state=dict(checks=0,engines=[],runs=0)
        def check(*args):
            state['checks']+=1
            if existing:raise RuntimeError('Recovery capture exists')
            return dict(candidate={'sha256':'new' if drift and state['checks']>1 else 'same'},protected_records=[{'pin':'same'}])
        class Engine:
            def __init__(self,*args):self.approved_day=None;state['engines'].append(self)
            def run(self):state['runs']+=1
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);child=root/'candidate';child.mkdir();p=dict(root=root,candidate_dir=child)
            with patch.object(rec,'bootstrap',return_value=(object(),p,object(),[])),\
                 patch.object(rec,'policy',policy,create=True),patch.object(policy,'check',side_effect=check),\
                 patch.object(rec,'core',object(),create=True),patch.object(rec,'recovery_class',return_value=Engine),\
                 patch.object(rec.datetime,'datetime',Clock),patch.object(rec.os,'isatty',return_value=tty),\
                 patch.object(rec.signal,'signal'),patch('builtins.input',return_value='NO' if wrong_token else 'RECOVER SYS300 Y2K STOP-01 '+base.strftime('%Y-%m-%d %H:%M')),\
                 patch.object(sys,'argv',['recover',mode]),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                state['rc']=rec.main()
        return state,base
    def test_default_readonly_never_engine_or_consent(self):
        state,_=self.exercise(mode='--check',tty=False);self.assertEqual((state['rc'],state['runs'],state['checks']),(0,0,1))
    def test_exact_token_runs_once_with_original_review_day(self):
        state,base=self.exercise();self.assertEqual((state['rc'],state['runs'],state['checks']),(0,1,2));self.assertEqual(state['engines'][0].approved_day,base.date())
    def test_wrong_token_never_engine(self):
        state,_=self.exercise(wrong_token=True);self.assertEqual((state['rc'],state['runs'],state['checks']),(2,0,1))
    def test_expired_before_fresh_check(self):
        state,_=self.exercise(expired=True);self.assertEqual((state['rc'],state['runs'],state['checks']),(2,0,1))
    def test_expired_during_fresh_check(self):
        state,_=self.exercise(late=True);self.assertEqual((state['rc'],state['runs'],state['checks']),(2,0,2))
    def test_midnight_during_fresh_check(self):
        state,_=self.exercise(midnight=True);self.assertEqual((state['rc'],state['runs']),(2,0))
    def test_timezone_change_during_fresh_check(self):
        state,_=self.exercise(zone=True);self.assertEqual((state['rc'],state['runs']),(2,0))
    def test_input_drift_during_consent(self):
        state,_=self.exercise(drift=True);self.assertEqual((state['rc'],state['runs']),(2,0))
    def test_non_tty_recovery_refused(self):
        state,_=self.exercise(tty=False);self.assertEqual((state['rc'],state['runs']),(2,0))
    def test_unsupported_current_year_refused(self):
        state,_=self.exercise(invalid_year=True);self.assertEqual((state['rc'],state['runs']),(2,0))
    def test_existing_recovery_refused(self):
        state,_=self.exercise(existing=True);self.assertEqual((state['rc'],state['runs']),(2,0))


class CredentialsTests(unittest.TestCase):
    def test_only_noninteractive_validation_no_command_or_prompt(self):
        result=types.SimpleNamespace(returncode=0,stdout=b'',stderr=b'')
        with patch.object(rec.subprocess,'run',return_value=result) as run:rec.credentials_fresh()
        self.assertEqual(run.call_args.args[0],['/usr/bin/sudo','-n','-v'])
        self.assertIs(run.call_args.kwargs['stdin'],rec.subprocess.DEVNULL)
    def test_failure_or_diagnostic_refused(self):
        for rc,out,err in ((1,b'',b''),(0,b'warning',b''),(0,b'',b'warning')):
            with self.subTest(rc=rc,out=out,err=err),patch.object(rec.subprocess,'run',return_value=types.SimpleNamespace(returncode=rc,stdout=out,stderr=err)),self.assertRaises(RuntimeError):rec.credentials_fresh()
    def test_expiration_before_operation_creates_no_pending_or_native_input(self):
        core=rec.load_models(SRC);engine=rec.recovery_class(core);obj=engine.__new__(engine);called=[]
        def expired():raise RuntimeError('expired')
        obj.credentials=expired
        with tempfile.TemporaryDirectory() as tmp:
            obj.j=rt.Journal(Path(tmp)/'journal')
            with self.assertRaises(RuntimeError):obj.operation({'kind':'MPI'},lambda:called.append(1))
            self.assertIsNone(obj.j.pending);self.assertEqual(called,[]);obj.j.close()


class RecoveryShapeTests(unittest.TestCase):
    def test_sealed_source_hashes(self):
        self.assertEqual(len(rec.PINS),14)
        for name,sha in rec.PINS.items():self.assertEqual(hashlib.sha256((SRC/name).read_bytes()).hexdigest(),sha,name)
    def test_no_destructive_or_image_write_api(self):
        source=''.join((SRC/n).read_text() for n in ('recover_dx10_y2k_stop01.py','y2k_recovery_runtime.py','preflight_y2k_recovery.py'))
        for text in ('.terminate(','.kill(','.unlink(','.truncate(','.rmtree('):self.assertNotIn(text,source)
        self.assertNotIn('h.check(',source);self.assertNotIn('core.main(',source);self.assertNotIn('core.bootstrap(',source)
    def test_only_remaining_edits_and_original_source_planning(self):
        source=(SRC/'recover_dx10_y2k_stop01.py').read_text()
        self.assertIn('r.code_plan(source)',source);self.assertIn('enumerate(edits[1:])',source)
        self.assertIn('self.mpi_count==23 and self.mrf_count==242',source)
    def test_default_check_and_no_resume_force_override_flags(self):
        source=(SRC/'recover_dx10_y2k_stop01.py').read_text()
        for flag in ('--resume','--force','--repin','--image','--date'):self.assertNotIn("add_argument('"+flag,source)
        self.assertIn("if not args.recover:print(json.dumps(current,indent=2));return 0",source)
    def test_source_original_guards_unchanged(self):
        import dx10_recovered_y2k as model
        self.assertEqual(model.IMAGE_SHA,'d8f0bd7206450c7eb51f88fae615efc911b17782d5d17c69f52b731872f58dab')
        self.assertEqual(policy.PARTIAL_SHA,'3607492bd66c1a4ea3057ec110e58b56fc23a8851a640eb050f463a0f95d0456')
    def test_265_new_uncertain_cutpoints_never_replayed(self):
        # Explicit logical-state fixture; preserved old266 tests exercise fsync.
        with tempfile.TemporaryDirectory() as tmp,patch('y2k_persistent_runtime.os.fsync',lambda fd:None):
            kinds=['MPI']*23+['ledger']*112+['dates']*129+['commit'];self.assertEqual(len(kinds),265)
            for cut in range(265):
                with self.subTest(cut=cut):
                    j=rt.Journal(Path(tmp)/str(cut));seen=[]
                    for index in range(cut):j.perform(dict(index=index,kind=kinds[index]),lambda i=index:seen.append(i))
                    def lost():seen.append(cut);raise RuntimeError('lost ACK')
                    with self.assertRaises(RuntimeError):j.perform(dict(index=cut,kind=kinds[cut]),lost)
                    with self.assertRaises(RuntimeError):j.perform(dict(index=cut),lambda:seen.append(cut))
                    self.assertEqual(seen,list(range(cut+1)));self.assertEqual(j.pending['index'],cut);j.close()


if __name__=='__main__':unittest.main()
