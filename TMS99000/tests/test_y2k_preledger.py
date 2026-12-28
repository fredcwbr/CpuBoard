"""STOP02 continuation regressions. Synthetic platform/FP fixture, real sealed
uploaded journals/model pins; no Alpha paths created, simulator or media write.
Frederico Carlos Wilhelms;TI,Dave Pitts;Academia Co-scientist/Academia.edu,
GPT-6.1 Sol,remote headless Linux.
"""
import ast
import contextlib
import copy
import datetime
import hashlib
import io
import json
import os
from pathlib import Path,PosixPath
import tempfile
import types
import unittest
from unittest.mock import patch
import continue_dx10_y2k_preledger as app
import preflight_y2k_preledger as policy
import recover_dx10_y2k_stop01 as old
import test_y2k_stop01 as legacytests
from y2k_test_evidence import evidence_path, workspace_root

SRC=Path(__file__).absolute().parent
WORK=workspace_root()
HELPER=WORK/'co-scientist-outputs/TI-990 SYS300 software catalog recovery/sys300-catalog/preflight_y2k_maintenance.py'


class VPath(PosixPath):
    """Explicit UNIT-ONLY filesystem mapping; never creates /home/fred."""
    fsroot=None
    def __fspath__(self):return str(self.fsroot/str(self).lstrip('/'))
    def rglob(self,pattern):
        real=Path(os.fspath(self))
        return (self/x.relative_to(real) for x in real.rglob(pattern))
    def iterdir(self):
        return (self/x.name for x in Path(os.fspath(self)).iterdir())


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();VPath.fsroot=Path(self.tmp.name)
        self.h=app.pinned(HELPER,app.PREFLIGHT_SHA,'fixture_primitives')
        self.p={k:VPath(str(v)) if isinstance(v,Path) else v for k,v in self.h.profile().items()}
        p=self.p;p.update(old_capture=p['capture'],recovery_capture=p['candidate_dir']/'maintenance-recovery-01',
            capture=p['candidate_dir']/'maintenance-continuation-01',recovery_dir=p['tools_dir']/'recovery-after-stop-01',
            continuation_dir=p['tools_dir']/'continuation-after-stop-02',ports=(24400,24401,24402,24403))
        for name in ('old_capture','recovery_capture','recovery_dir','continuation_dir'):p[name].mkdir(parents=True,exist_ok=True)
        self.table={};self.calls=[]
        def put(path,data,fp=None):
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            value=dict(path=str(path),bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),device=64781,
                       inode=100000+len(self.table),uid=1000,mode=0o600,links=1,mtime_ns=1,ctime_ns=1)
            if fp is not None:value=copy.deepcopy(fp)
            self.table[str(path)]=value
        self.put=put
        oldcap=p['old_capture'];rec=p['recovery_capture']
        for name,upload in [('intent.json','intent.json'),('operations.jsonl','operations.jsonl'),('STOP.json','STOP.json'),
                            ('phase-01/session.cfg','session.cfg'),('phase-01/io.jsonl','io.jsonl')]:
            put(oldcap/name,evidence_path('uploads/'+upload).read_bytes())
        self.before=json.loads((oldcap/'intent.json').read_bytes())['before']
        self.table.update({fp['path']:copy.deepcopy(fp) for fp in self.before['protected_records']})
        put(p['reader'],(HELPER.parent/'catalog.py').read_bytes(),self.table[str(p['reader'])])
        oe=[json.loads(x) for x in (oldcap/'operations.jsonl').read_bytes().splitlines()]
        data=evidence_path('uploads/operations(2).jsonl').read_bytes()
        self.events,self.ack=policy.journal(data,64)
        for name,upload in [('operations.jsonl','operations(2).jsonl'),('STOP.json','STOP(1).json'),
                            ('phase-02/session.cfg','session(1).cfg'),('phase-02/io.jsonl','io(1).jsonl')]:
            put(rec/name,evidence_path('uploads/'+upload).read_bytes())
        cfg=(rec/'phase-02/session.cfg').read_bytes()
        for i in range(4):cfg=cfg.replace(str(24204+i).encode(),str(24200+i).encode())
        put(rec/'phase-01/session.cfg',cfg,self.events[1]['value']['configuration'])
        put(rec/'phase-02/session.cfg',(rec/'phase-02/session.cfg').read_bytes(),self.events[57]['value']['configuration'])
        put(rec/'phase-01/io.jsonl',b'UNIT_ONLY_OPAQUE_FIRST_OBSERVATION_NOT_HISTORICAL_PROOF')
        self.printers={}
        for cap,phase,event in [(oldcap,1,oe[1]),(rec,1,self.events[1]),(rec,2,self.events[57])]:
            directory=cap/f'phase-{phase:02d}';directory.mkdir(parents=True,exist_ok=True)
            (directory/'candidate.dsk').symlink_to(str(p['candidate']))
            printer=copy.deepcopy(event['value']['printer']);target=printer['target']
            (directory/'lp01.out').symlink_to(target)
            self.printers[target]=printer
            self.table[target]=dict(path=target,sha256=hashlib.sha256(b'').hexdigest(),**printer['target_identity'])
        manifest=(SRC/'recover_dx10_y2k_stop01.py').read_bytes()
        pins=ast.literal_eval(next(n.value for n in ast.parse(manifest).body if isinstance(n,ast.Assign)
             and any(isinstance(t,ast.Name) and t.id=='PINS' for t in n.targets)))
        for name in [*pins,'recover_dx10_y2k_stop01.py']:put(p['recovery_dir']/name,(SRC/name).read_bytes())
        report=p['tools_dir']/'ALPHA-Y2K-MAINTENANCE-CHECK-01.json'
        self.table.setdefault(str(report),dict(path=str(report),sha256=policy.REPORT_SHA,bytes=1,device=64781,
                                  inode=99999,uid=1000,mode=0o600,links=1,mtime_ns=1,ctime_ns=1))
        current=dict(self.before['candidate']);current.update(sha256=policy.CURRENT_SHA,
                    mtime_ns=1797560044667775163,ctime_ns=1797560044667775163)
        self.table[str(p['candidate'])]=current
        known={k:v for k,v in self.table.items() if not k.startswith(str(rec)+'/') and
               k!=self.events[1]['value']['printer']['target'] and k!=self.events[57]['value']['printer']['target']}
        known[str(p['candidate'])]=copy.deepcopy(self.events[1]['value']['candidate'])
        rb=dict(candidate=known[str(p['candidate'])],source=self.before['source'],primary=self.before['primary'],
                async_spool_root=self.before['async_spool_root'],protected_records=list(known.values()))
        intent=dict(status='EXPLICIT_STOP01_NATIVE_RECOVERY_NOT_AUTOMATIC_RESUME',before=rb,
                    retained_prior_mpi=1,planned_new_mpi=23,planned_new_mrf=242,primary_use_approved=False,
                    no_automatic_resume_or_rollback=True,operator_reviewed_host_day='2026-12-17')
        put(rec/'intent.json',json.dumps(intent).encode())
        self.real_load=self.h.load_json
        def load(path,sha):
            if str(path)==str(p['prepare']):return self.real_load(evidence_path('uploads/PREPARE-RECEIPT.json'),sha)
            if str(path)==str(p['promotion']):return self.real_load(evidence_path('uploads/PROMOTION-RECEIPT.json'),sha)
            return self.real_load(Path(os.fspath(path)),sha)
        self.h.load_json=load
        real_checked=self.h.checked_bytes
        self.h.checked_bytes=lambda path,sha:real_checked(Path(os.fspath(path)) if isinstance(path,VPath) else path,sha)
        self.h.fingerprint=lambda path:copy.deepcopy(self.table[str(path)])
        self.h.directory=lambda path,uid:dict(path=str(path),uid=uid,device=64781,inode=hash(str(path)),mode=0o700)
        self.spool=types.SimpleNamespace(check_root=lambda *a:copy.deepcopy(self.before['async_spool_root']),
            check_link=lambda link,target,*a,**k:copy.deepcopy(self.printers[str(target)]))
        _,oldack=policy.journal((oldcap/'operations.jsonl').read_bytes(),11,
                               pending_expected=json.loads((oldcap/'STOP.json').read_bytes())['pending'])
        self.edits=[oldack[0]['edit']]+[v['edit'] for v in self.ack]
        self.patches=[patch.object(policy.os,'getuid',return_value=1000),patch.object(policy.os,'geteuid',return_value=1000),
            patch.object(policy,'Image',side_effect=lambda *a:object()),
            patch.object(policy.r,'code_plan',return_value=(self.edits,b'',{})),
            patch.object(policy,'content',return_value=({'L':b'fixed'},{})),
            patch.object(policy.shutil,'disk_usage',return_value=types.SimpleNamespace(free=128*1024*1024))]
        for x in self.patches:x.start()
    def tearDown(self):
        for x in reversed(self.patches):x.stop()
        self.tmp.cleanup()
    def check(self):return policy.check(self.h,self.p,self.spool,[],quiet=lambda p:self.calls.append(p),runtime=lambda p:{})
    def test_exact_synthetic_platform_accepts_without_capture(self):
        result=self.check();self.assertEqual(result['planned_mpi'],0);self.assertEqual(result['planned_mrf'],242)
        self.assertFalse(os.path.lexists(self.p['capture']));self.assertEqual(len(self.calls),2)
    def test_old_partial_hash_refused(self):
        self.table[str(self.p['candidate'])]['sha256']=policy.PARTIAL_SHA
        with self.assertRaises(RuntimeError):self.check()
    def test_wrong_candidate_identity_or_time_refused(self):
        for key in ('inode','mtime_ns','ctime_ns','mode','links'):
            fp=self.table[str(self.p['candidate'])];value=fp[key];fp[key]+=1
            with self.subTest(key=key),self.assertRaises(RuntimeError):self.check()
            fp[key]=value
    def test_changed_protected_source_refused(self):
        self.table[str(self.p['source'])]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_existing_new_capture_refused(self):
        self.p['capture'].mkdir()
        with self.assertRaisesRegex(RuntimeError,'capture exists'):self.check()
    def test_extra_old_or_recovery_file_refused(self):
        for key in ('old_capture','recovery_capture'):
            path=self.p[key]/'EXTRA';path.write_bytes(b'preserve')
            with self.subTest(key=key),self.assertRaisesRegex(RuntimeError,'tree changed'):self.check()
            # Temporary test fixture only; never a production cleanup action.
            Path(os.fspath(path)).unlink()
    def test_changed_recovery_journal_pin_refused(self):
        self.table[str(self.p['recovery_capture']/'operations.jsonl')]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_consumed_bundle_refused(self):
        self.table[str(self.p['recovery_dir']/'y2k_recovery_runtime.py')]['sha256']='0'*64
        with self.assertRaises(RuntimeError):self.check()
    def test_replaced_old_private_spool_refused(self):
        self.printers[next(iter(self.printers))]['target_identity']['inode']+=1
        with self.assertRaises(RuntimeError):self.check()
    def test_changed_async_root_refused(self):
        self.spool.check_root=lambda *a:dict(self.before['async_spool_root'],inode=999)
        with self.assertRaises(RuntimeError):self.check()
    def test_opaque_control_is_preserved_not_native_authority(self):
        path=self.p['recovery_capture']/'phase-01/io.jsonl'
        self.table[str(path)]['mode']=0o644
        with self.assertRaises(RuntimeError):self.check()


class Invariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.core=app.load_models(SRC);cls.engine=app.continuation_class(cls.core)
    def test_mpi_forbidden_without_journal_or_input(self):
        obj=self.engine.__new__(self.engine)
        with self.assertRaisesRegex(RuntimeError,'MPI is forbidden'):obj.mpi({})
    def test_operation_whitelist_before_credential_or_input(self):
        obj=self.engine.__new__(self.engine);called=[];obj.credentials=lambda:called.append(1)
        for kind in ('MPI','DELETE','ROLLBACK'):
            with self.assertRaises(RuntimeError):obj.operation({'kind':kind},lambda:called.append(2))
        self.assertEqual(called,[])
    def test_no_destructive_api_or_code_replay_loop(self):
        source=(SRC/'continue_dx10_y2k_preledger.py').read_text()
        for bad in ('.kill(','.terminate(','.unlink(','.truncate(','.rmtree(','self.mpi(edit)'):
            self.assertNotIn(bad,source)
        self.assertIn('self.mpi_count==0 and self.mrf_count==242 and self.phase==4',source)
    def test_250_uncertain_operations_never_replayed(self):
        rt=app.rt
        with tempfile.TemporaryDirectory() as tmp,patch('y2k_persistent_runtime.os.fsync',lambda fd:None):
            for cut in range(250):
                j=rt.Journal(Path(tmp)/str(cut));seen=[]
                for i in range(cut):j.perform({'i':i},lambda i=i:seen.append(i))
                def lost():seen.append(cut);raise RuntimeError('lost ACK')
                with self.assertRaises(RuntimeError):j.perform({'i':cut},lost)
                with self.assertRaises(RuntimeError):j.perform({'i':cut},lambda:seen.append('BAD'))
                self.assertEqual(len(seen),cut+1);self.assertIsNotNone(j.pending);j.close()
    def test_sealed_dependencies_and_legacy_unchanged(self):
        self.assertTrue(app.PINS)
        for name,sha in app.PINS.items():self.assertEqual(hashlib.sha256((SRC/name).read_bytes()).hexdigest(),sha,name)
        self.assertEqual(hashlib.sha256((SRC/'recover_dx10_y2k_stop01.py').read_bytes()).hexdigest(),policy.RECOVERY_DRIVER_SHA)


class ContinuationAckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.engine=app.continuation_class(app.load_models(SRC))
    exercise=legacytests.FreshAckTests.exercise
    def test_mrf_fresh_checksum(self):self.exercise('MRF',b'NEW DATA : CHECKSUM = 0001',success=True)
    def test_mrf_stale_checksum_not_authority(self):self.exercise('MRF',b'',success=False)
    def test_mrf_wrong_current_checksum(self):self.exercise('MRF',b'NEW DATA : CHECKSUM = 0002',success=False)
    def test_mrf_current_error(self):self.exercise('MRF',b'VERIFICATION FAILED',success=False)
    def test_utility_fresh_menu(self):self.exercise('CC',b'SELECT ONE OF THE FOLLOWING COMMAND GROUPS []',success=True)
    def test_utility_stale_menu_refused(self):self.exercise('CC',b'',success=False)
    def test_utility_error_refused(self):self.exercise('CC',b'ERROR SELECT ONE OF THE FOLLOWING COMMAND GROUPS []',success=False)


class ConsentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):app.load_models(SRC)
    def exercise(self,*,check=False,wrong=False,expired=False,late=False,midnight=False,zone=False,drift=False,tty=True):
        base=datetime.datetime(2026,12,18,7,30,tzinfo=datetime.timezone.utc)
        final=base+datetime.timedelta(seconds=121 if late else 14)
        if midnight:final=base+datetime.timedelta(days=1)
        if zone:final=final.astimezone(datetime.timezone(datetime.timedelta(hours=-3)))
        values=iter([base,base+datetime.timedelta(seconds=121 if expired else 1),final])
        class Moment:
            def __init__(self,v):self.v=v
            def astimezone(self):return self
            def __getattr__(self,k):return getattr(self.v,k)
            def __sub__(self,o):return self.v-o.v
        class Clock:
            @staticmethod
            def now():return Moment(next(values))
        state=dict(checks=0,runs=0)
        def fakecheck(*a):
            state['checks']+=1
            return dict(candidate={'sha':'drift' if drift and state['checks']>1 else 'same'},protected_records=[],directories={})
        class Engine:
            def __init__(self,*a):pass
            def run(self):state['runs']+=1
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);child=root/'candidate';child.mkdir()
            with patch.object(app,'bootstrap',return_value=(object(),dict(root=root,candidate_dir=child),object(),[])),\
                 patch.object(policy,'check',side_effect=fakecheck),patch.object(app,'continuation_class',return_value=Engine),\
                 patch.object(app.datetime,'datetime',Clock),patch.object(app.os,'isatty',return_value=tty),\
                 patch.object(app.signal,'signal'),patch('builtins.input',return_value='NO' if wrong else 'CONTINUE SYS300 Y2K ZERO-MPI '+base.strftime('%Y-%m-%d %H:%M')),\
                 patch('sys.argv',['continue','--check' if check else '--continue-native']),\
                 contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):state['rc']=app.main()
        return state
    def test_default_check_does_not_run_engine(self):self.assertEqual(self.exercise(check=True,tty=False),dict(checks=1,runs=0,rc=0))
    def test_exact_fresh_consent_runs_once(self):self.assertEqual(self.exercise(),dict(checks=2,runs=1,rc=0))
    def test_wrong_consent_refused(self):self.assertEqual(self.exercise(wrong=True)['runs'],0)
    def test_expired_consent_refused(self):self.assertEqual(self.exercise(expired=True)['runs'],0)
    def test_expired_during_recheck_refused(self):self.assertEqual(self.exercise(late=True)['runs'],0)
    def test_midnight_refused(self):self.assertEqual(self.exercise(midnight=True)['runs'],0)
    def test_timezone_change_refused(self):self.assertEqual(self.exercise(zone=True)['runs'],0)
    def test_input_drift_refused(self):self.assertEqual(self.exercise(drift=True)['runs'],0)
    def test_nonforeground_refused(self):self.assertEqual(self.exercise(tty=False)['runs'],0)


if __name__=='__main__':unittest.main()
