"""Read-only postcheck fixtures; NEVER creates /home/fred or calls sudo/native.
Positive virtual environment uses the14operator uploads; skip if unavailable.
Frederico Carlos Wilhelms; Academia Co-scientist/Academia.edu, GPT-6.1 Sol.
"""
import ast
import collections
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import check_y2k_committed as m
from y2k_test_evidence import evidence_path, evidence_available
ROOT=Path(__file__).resolve().parents[5]
UPLOADS=ROOT/'uploads'
AVAILABLE=evidence_available('uploads/intent(1).json') and evidence_available('uploads/operations(3).jsonl')


class Fake:
    """Explicit platform/filesystem fixture; no actual Alpha paths are accessed."""
    def __init__(self):
        p=m.profile();cap=p['capture'];self.p=p;self.files={};self.fps={};self.dirs={};self.links={}
        self.trees={};self.bundles={};self.printers={};self.calls=collections.Counter();self.race=None
        self.uid_value=(1000,1000);self.idle_count=0;self.busy=False;self.occupied=False
        for i,(name,pin) in enumerate(m.CONTROL_PINS.items()):
            source={'intent.json':'intent(1).json','operations.jsonl':'operations(3).jsonl'}.get(name,name)
            data=evidence_path('uploads/'+source).read_bytes();assert m.digest(data)==pin['sha256'] and len(data)==pin['bytes']
            path=str(cap/name);self.files[path]=data
            self.fps[path]=dict(path=path,sha256=m.digest(data),bytes=len(data),device=64781,inode=900000+i,
                                mtime_ns=1,ctime_ns=1,uid=1000,mode=0o600,links=1)
        intent=json.loads(self.files[str(cap/'intent.json')]);before=intent['before']
        final=json.loads(self.files[str(cap/'COMPLETE.json')])['candidate']
        for fp in before['protected_records']:self.fps[fp['path']]=copy.deepcopy(final if fp['path']==str(p['candidate']) else fp)
        self.dirs={fp['path']:copy.deepcopy(fp) for fp in before['directories'].values()}
        def directory(path):
            self.dirs[str(path)]=dict(path=str(path),device=64781,inode=910000+len(self.dirs),uid=1000,mode=0o700)
        directory(cap)
        events=[json.loads(line) for line in self.files[str(cap/'operations.jsonl')].splitlines()]
        launches=[e['value'] for e in events if e['kind']=='phase_launch_intent']
        closes=[e['value'] for e in events if e['kind']=='phase_capture_closed']
        for i,(launch,closed) in enumerate(zip(launches,closes),1):
            work=cap/f'phase-{i:02d}';directory(work)
            self.fps[str(work/'session.cfg')]=copy.deepcopy(launch['configuration'])
            path=str(work/'io.jsonl');self.fps[path]=dict(path=path,sha256='a'*64,bytes=123,device=64781,
                 inode=920000+i,mtime_ns=2,ctime_ns=2,uid=1000,mode=0o600,links=1)
            self.links[str(work/'candidate.dsk')]=str(p['candidate'])
            printer=copy.deepcopy(closed['printer']);target=Path(printer['target']);directory(target.parent)
            self.links[str(work/'lp01.out')]=str(target);self.printers[str(work/'lp01.out')]=printer
            self.fps[str(target)]=dict(path=str(target),sha256=m.digest(b''),**printer['target_identity'])
        self.root=copy.deepcopy(before['async_spool_root'])
        self.trees={str(cap):set(m.CONTROL_PINS)|m.phase_tree(4),
          str(p['candidate_dir']/'maintenance-apply-01'):{'intent.json','operations.jsonl','STOP.json'}|m.phase_tree(1),
          str(p['candidate_dir']/'maintenance-recovery-01'):{'intent.json','operations.jsonl','STOP.json'}|m.phase_tree(2)}
        for name in ['continuation-after-stop-02','recovery-after-stop-01','persistent-apply']:
            folder=p['tools']/name;self.bundles[str(folder)]={Path(fp['path']).name for fp in before['protected_records'] if Path(fp['path']).parent==folder}
    def uid(self):return self.uid_value
    def fingerprint(self,path):
        key=str(path);self.calls[key]+=1;fp=copy.deepcopy(self.fps[key])
        m.need(fp['uid']==1000 and fp['links']==1,'fixture owner/link failure')
        if key==self.race and self.calls[key]>1:fp['sha256']='f'*64
        return fp
    def data(self,path,sha):
        b=self.files[str(path)];m.need(m.digest(b)==sha,'fixture control bytes changed');return b
    def directory(self,path):
        fp=copy.deepcopy(self.dirs[str(path)]);m.need(fp['uid']==1000 and not fp['mode']&0o022,'fixture unsafe directory');return fp
    def tree(self,path):return set(self.trees[str(path)])
    def names(self,path):return set(self.bundles[str(path)])
    def link(self,path):return self.links[str(path)]
    def idle(self,paths):
        self.idle_count+=1;m.need(not self.busy,'fixture held input')
    def ports(self):
        m.need(not self.occupied,'fixture busy listener');return dict(script='/usr/bin/script',ss='/usr/bin/ss')
    def spool_root(self,p):return copy.deepcopy(self.root)
    def printer(self,link,target,p):return copy.deepcopy(self.printers[str(link)])


@unittest.skipUnless(AVAILABLE,'operator upload fixtures not available')
class Postcheck(unittest.TestCase):
    def setUp(self):self.e=Fake();self.p=m.profile()
    def rejected(self):
        with self.assertRaises((RuntimeError,KeyError,FileNotFoundError)):m.check(self.e)
    def test_positive_virtual_closed_platform(self):
        r=m.check(self.e);self.assertEqual(r['status'],'EXACT_COMMITTED_POSTCHECK_PASS_NOT_FREEZE_OR_BOOT_AUTHORIZATION')
        self.assertEqual(r['candidate']['sha256'],m.FINAL_SHA);self.assertEqual(len(r['protected_records']),140)
        self.assertEqual(len(r['first_observed_raw_io_not_historically_hash_attested']),4)
        self.assertEqual(self.e.idle_count,2);self.assertEqual(len(r['checked_ports']),61)
        self.assertFalse(any(r[k] for k in ['freeze_performed','copy_created','simulator_started','guest_input_sent','primary_use_approved']))
    def test_wrong_owner(self):self.e.uid_value=(0,0);self.rejected()
    def test_old_candidate_hash(self):self.e.fps[str(self.p['candidate'])]['sha256']='2e0'+'0'*61;self.rejected()
    def test_changed_candidate_ctime(self):self.e.fps[str(self.p['candidate'])]['ctime_ns']+=1;self.rejected()
    def test_changed_primary(self):self.e.fps[str(self.p['primary'])]['sha256']='f'*64;self.rejected()
    def test_control_bytes_changed(self):
        key=str(self.p['capture']/'COMPLETE.json');self.e.files[key]+=b' ';self.rejected()
    def test_control_shape_changed(self):self.e.fps[str(self.p['capture']/'COMPLETE.json')]['mode']=0o664;self.rejected()
    def test_changed_installed_source(self):
        key=str(self.p['tools']/'continuation-after-stop-02/continue_dx10_y2k_preledger.py');self.e.fps[key]['sha256']='f'*64;self.rejected()
    def test_changed_source_tree(self):self.e.bundles[str(self.p['tools']/'continuation-after-stop-02')].add('__pycache__');self.rejected()
    def test_unexpected_stop(self):self.e.trees[str(self.p['capture'])].add('STOP.json');self.rejected()
    def test_old_capture_tree_changed(self):self.e.trees[str(self.p['candidate_dir']/'maintenance-apply-01')].add('extra');self.rejected()
    def test_recovery_tree_changed(self):self.e.trees[str(self.p['candidate_dir']/'maintenance-recovery-01')].remove('STOP.json');self.rejected()
    def test_disk_link_changed(self):self.e.links[str(self.p['capture']/'phase-01/candidate.dsk')]=str(self.p['primary']);self.rejected()
    def test_printer_link_changed(self):self.e.links[str(self.p['capture']/'phase-01/lp01.out')]='wrong';self.rejected()
    def test_printer_record_changed(self):self.e.printers[str(self.p['capture']/'phase-01/lp01.out')]['target_identity']['inode']+=1;self.rejected()
    def test_spool_root_changed(self):self.e.root['mount']['mount_id']+=1;self.rejected()
    def test_held_file(self):self.e.busy=True;self.rejected()
    def test_listener_occupied(self):self.e.occupied=True;self.rejected()
    def test_changed_raw_during_check(self):self.e.race=str(self.p['capture']/'phase-03/io.jsonl');self.rejected()
    def test_config_identity_changed(self):self.e.fps[str(self.p['capture']/'phase-02/session.cfg')]['inode']+=1;self.rejected()
    def test_capture_permission_changed(self):self.e.dirs[str(self.p['capture'])]['mode']=0o750;self.rejected()
    def test_hardlinked_raw(self):self.e.fps[str(self.p['capture']/'phase-04/io.jsonl')]['links']=2;self.rejected()
    def test_first_observed_raw_not_claimed_historical(self):
        path=str(self.p['capture']/'phase-02/io.jsonl');self.e.fps[path]['sha256']='b'*64
        r=m.check(self.e);self.assertIn(path,r['first_observed_raw_io_not_historically_hash_attested'])


class CLI(unittest.TestCase):
    def test_wrong_account_structured_refusal(self):
        stream=io.StringIO()
        with patch.object(m.os,'getuid',return_value=1001),patch.object(m.sys,'argv',['check']),patch('sys.stdout',stream):
            self.assertEqual(m.main(),2)
        self.assertEqual(json.loads(stream.getvalue())['status'],'STOP_POSTCOMMIT_NO_ACTION')
    def test_no_destructive_or_execution_mode(self):
        for flag in ['--freeze','--boot','--apply','--resume','--force','--candidate']:
            with self.subTest(flag=flag),patch.object(m.sys,'argv',['check',flag]),patch('sys.stderr',io.StringIO()):
                with self.assertRaises(SystemExit) as e:m.main()
                self.assertEqual(e.exception.code,2)
    def test_no_mutating_filesystem_or_native_calls(self):
        tree=ast.parse(Path(m.__file__).read_text());blocked={'mkdir','unlink','rmdir','rename','replace','chmod','chown','truncate','Popen','run','system','execv','execve','kill','create_link'}
        self.assertFalse([n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in blocked])


if __name__=='__main__':unittest.main()
