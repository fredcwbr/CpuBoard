"""Synthetic-only closeout tests; no historical media or real host commands."""
import hashlib
import json
import os
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import cleanup_y2k_transfers as c

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

class CloseoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / c.OUT; self.out.mkdir(parents=True)
        self.path = self.out / 'old.md'; self.path.write_bytes(b'Historical command\0' * 100); self.path.chmod(0o600)
        self.keep = self.out / 'Technical-Paper.pdf'; self.keep.write_bytes(b'FINAL paper'); self.keep.chmod(0o600)
        self.m = {'schema':c.SCHEMA, 'host':'cloud', 'purge':[{'path':str(self.path.relative_to(self.root)),
                   'sha256':digest(self.path), 'evidence':True}],
                  'keep':[{'path':str(self.keep.relative_to(self.root)), 'sha256':digest(self.keep)}],
                  'trees':[], 'receipt_directory':c.RECEIPT_DIRS['cloud']}
    def plan(self): return c.make_plan(self.root, self.m)
    def apply(self, plan=None, token=None):
        p,t = self.plan()
        return c.apply_plan(self.root,self.m,p if plan is None else plan,t if token is None else token)
    def test_preview_no_writes(self):
        before = sorted(str(p) for p in self.root.rglob('*'))
        self.plan(); self.assertEqual(before,sorted(str(p) for p in self.root.rglob('*')))
    def test_token_stable(self): self.assertEqual(self.plan(),self.plan())
    def test_wrong_token(self):
        with self.assertRaises(c.Refuse): self.apply(token='0'*64)
        self.assertTrue(self.path.exists())
    def test_changed_metadata(self):
        p,t=self.plan(); self.path.chmod(0o400)
        with self.assertRaises(c.Refuse): self.apply(p,t)
    def test_changed_content(self):
        self.path.write_bytes(b'wrong')
        with self.assertRaises(c.Refuse): self.plan()
    def test_missing_file(self):
        self.path.unlink(); plan, token = self.plan()
        self.assertEqual(plan['purge'], []); self.assertEqual(plan['purge_bytes'], 0)
        self.assertEqual(plan['evidence_bytes'], 0)
        self.assertEqual(plan['warnings'], [{'code':'MISSING_PURGE_FILE',
                         'path':self.m['purge'][0]['path'],'evidence_not_archived':True}])
    def test_missing_keep_still_refused(self):
        self.keep.unlink()
        with self.assertRaises(FileNotFoundError): self.plan()
    def test_missing_parent_of_purge_is_warning(self):
        rel=c.EXPERIMENT+'y2k-traces/missing.jsonl.gz'
        self.m['purge'].append({'path':rel,'sha256':'0'*64,'evidence':True})
        plan, token=self.plan()
        self.assertEqual(len(plan['purge']),1); self.assertEqual(plan['warnings'][0]['path'],rel)
        self.assertEqual(plan['evidence_bytes'],self.path.stat().st_size)
    def test_missing_tree_is_warning(self):
        self.m['trees']=[c.EXPERIMENT+'y2k-traces']; plan, token=self.plan()
        self.assertEqual(plan['directories'],[])
        self.assertEqual(plan['warnings'],[{'code':'MISSING_PURGE_TREE','path':self.m['trees'][0]}])
    def test_missing_leaf_under_alias_still_refused(self):
        alias=self.root/c.EXPERIMENT/'y2k-traces';alias.parent.mkdir(parents=True)
        real=self.root/'real'; real.mkdir();alias.symlink_to(real,target_is_directory=True)
        self.m['purge'].append({'path':c.EXPERIMENT+'y2k-traces/absent.jsonl.gz','sha256':'0'*64,'evidence':True})
        with self.assertRaises(c.Refuse):self.plan()
    def test_mixed_missing_apply_archives_only_present_evidence(self):
        rel=c.OUT+'missing.md';self.m['purge'].insert(0,{'path':rel,'sha256':'0'*64,'evidence':False})
        result=self.apply();self.assertEqual(result['status'],'COMPLETE_WITH_WARNINGS')
        self.assertEqual(result['preserved_evidence_members'],1)
        final=self.root/result['receipt_directory']
        with tarfile.open(final/'FINAL-EVIDENCE.tar.gz','r:gz') as archive:
            self.assertEqual(archive.getnames(),[self.m['purge'][1]['path']])
        self.assertEqual(json.loads((final/'PRESERVED.json').read_text())['warnings'],result['warnings'])
    def test_all_missing_apply_does_not_claim_archival(self):
        self.path.unlink();result=self.apply()
        self.assertEqual(result['status'],'COMPLETE_WITH_WARNINGS')
        self.assertEqual(result['preserved_evidence_members'],0)
        self.assertEqual(result['removed_files_and_links'],[])
        self.assertEqual(result['purge_logical_bytes'],0)
    def test_alpha_missing_targets_excluded_from_holder_audit(self):
        r,m,keep,capture=self.alpha_fixture();missing=r/m['purge'][0]['path'];missing.unlink()
        p,t=c.make_plan(r,m);audits=[]
        with patch.object(c.Path,'home',return_value=self.root),patch.object(c,'mount_guard'),patch.object(c,'ALPHA_UID',os.getuid()):
            result=c.apply_plan(r,m,p,t,audit=lambda paths:audits.append(paths))
        self.assertEqual(len(audits),2)
        self.assertTrue(all(missing not in paths for paths in audits))
        self.assertEqual(result['preserved_evidence_members'],1)
    def test_missing_file_returns_after_preview_requires_fresh_preview(self):
        data=self.path.read_bytes();self.path.unlink();plan,token=self.plan();self.path.write_bytes(data)
        with self.assertRaises(c.Refuse):self.apply(plan,token)
        self.assertFalse((self.root/self.m['receipt_directory']).exists())
    def test_present_file_disappears_after_preview_requires_fresh_preview(self):
        plan,token=self.plan();self.path.unlink()
        with self.assertRaises(c.Refuse):self.apply(plan,token)
        self.assertFalse((self.root/self.m['receipt_directory']).exists())
    def test_dangling_purge_symlink_is_not_missing_warning(self):
        self.path.unlink();self.path.symlink_to(self.root/'nonexistent')
        with self.assertRaises(c.Refuse):self.plan()
    def test_keep_mismatch(self):
        self.keep.write_bytes(b'changed')
        with self.assertRaises(c.Refuse): self.plan()
    def test_hardlink(self):
        os.link(self.path,self.out/'linked')
        with self.assertRaises(c.Refuse): self.plan()
    def test_leaf_symlink_regular_refused(self):
        self.path.unlink(); self.path.symlink_to(self.keep)
        with self.assertRaises(c.Refuse): self.plan()
    def test_parent_symlink(self):
        renamed=self.out.parent/'renamed'; self.out.rename(renamed); self.out.symlink_to(renamed)
        with self.assertRaises(c.Refuse): self.plan()
    def test_group_writable(self):
        self.path.chmod(0o664)
        result=self.apply()
        self.assertEqual(result['status'],'COMPLETE_WITH_WARNINGS')
        self.assertIn('GROUP_WRITABLE_PURGE_FILE',[w['code'] for w in result['warnings']])
        self.assertFalse(self.path.exists())
    def test_world_writable_remains_refused(self):
        self.path.chmod(0o666)
        with self.assertRaises(c.Refuse):self.plan()
    def test_protected_group_writable_warns_and_is_untouched(self):
        self.keep.chmod(0o664);before=c.fingerprint(self.keep.lstat())
        result=self.apply()
        self.assertIn('GROUP_WRITABLE_PROTECTED_FILE',[w['code'] for w in result['warnings']])
        self.assertEqual(c.fingerprint(self.keep.lstat()),before)
        self.assertNotIn(str(self.keep.relative_to(self.root)),result['removed_files_and_links'])
    def test_protected_world_writable_warns_and_is_untouched(self):
        self.keep.chmod(0o666);before=c.fingerprint(self.keep.lstat());result=self.apply()
        self.assertIn('WORLD_WRITABLE_PROTECTED_FILE',[w['code'] for w in result['warnings']])
        self.assertEqual(c.fingerprint(self.keep.lstat()),before)
    def test_protected_hardlink_warns_without_unlinking_either(self):
        alias=self.out/'kept-alias';os.link(self.keep,alias)
        before=c.fingerprint(self.keep.lstat());result=self.apply()
        self.assertIn('PROTECTED_LINK_COUNT',[w['code'] for w in result['warnings']])
        self.assertEqual(c.fingerprint(self.keep.lstat()),before)
        self.assertTrue(alias.is_file());self.assertEqual(alias.read_bytes(),b'FINAL paper')
    def test_protected_group_mismatch_warns(self):
        with patch.object(c.os,'getgid',return_value=os.getgid()+10000):result=self.apply()
        self.assertIn('PROTECTED_GROUP_MISMATCH',[w['code'] for w in result['warnings']])
        self.assertTrue(self.keep.is_file())
    def test_protected_symlink_still_refused(self):
        other=self.out/'real-keep';self.keep.rename(other);self.keep.symlink_to(other)
        with self.assertRaises(c.Refuse):self.plan()
    def test_protected_metadata_warning_never_bypasses_hash(self):
        self.keep.chmod(0o664);self.keep.write_bytes(b'wrong protected contents')
        with self.assertRaisesRegex(c.Refuse,'hash mismatch'):self.plan()
        self.assertTrue(self.path.exists())
    def test_protected_change_during_backup_refuses_before_purge(self):
        original=c.write_exclusive
        def changed(path,obj):
            original(path,obj)
            if path.name=='PRESERVED.json':self.keep.chmod(0o664)
        with patch.object(c,'write_exclusive',side_effect=changed),self.assertRaises(c.Refuse):self.apply()
        self.assertTrue(self.path.exists())
    def test_protected_warning_needs_no_chmod_chown(self):
        self.keep.chmod(0o664);before=c.fingerprint(self.keep.lstat())
        with patch.object(c.os,'chmod',side_effect=AssertionError('no chmod')),patch.object(c.os,'chown',side_effect=AssertionError('no chown')):result=self.apply()
        self.assertEqual(result['status'],'COMPLETE_WITH_WARNINGS')
        self.assertEqual(c.fingerprint(self.keep.lstat()),before)
    def test_foreign_owner_warns_and_is_removed(self):
        self.m['keep']=[]; other=os.getuid()+10000
        with patch.object(c.os,'getuid',return_value=other),patch.object(c.os,'geteuid',return_value=other):
            result=self.apply()
        warning=next(w for w in result['warnings'] if w['code']=='PURGE_OWNER_MISMATCH')
        self.assertEqual(warning['actual'],os.getuid());self.assertEqual(warning['expected'],other)
        self.assertFalse(self.path.exists());self.assertEqual(result['preserved_evidence_members'],1)
    def test_foreign_group_warns_and_is_removed(self):
        other=os.getgid()+10000
        with patch.object(c.os,'getgid',return_value=other):result=self.apply()
        warning=next(w for w in result['warnings'] if w['code']=='PURGE_GROUP_MISMATCH')
        self.assertEqual(warning['actual'],os.getgid());self.assertEqual(warning['expected'],other)
        self.assertFalse(self.path.exists())
    def test_protected_foreign_owner_warns_and_is_kept(self):
        other=os.getuid()+10000;before=c.fingerprint(self.keep.lstat())
        with patch.object(c.os,'getuid',return_value=other),patch.object(c.os,'geteuid',return_value=other):result=self.apply()
        self.assertIn('PROTECTED_OWNER_MISMATCH',[w['code'] for w in result['warnings']])
        self.assertEqual(c.fingerprint(self.keep.lstat()),before)
    def group_tree_fixture(self):
        tree=self.root/c.EXPERIMENT/'y2k-traces';tree.mkdir(parents=True)
        p=tree/'one.jsonl.gz';p.write_bytes(b'evidence');p.chmod(0o600)
        self.m['purge'].append({'path':str(p.relative_to(self.root)),'sha256':digest(p),'evidence':True})
        self.m['trees']=[str(tree.relative_to(self.root))]
        return tree
    def test_group_writable_directory_warns_and_is_removed(self):
        tree=self.group_tree_fixture();tree.chmod(0o775)
        result=self.apply()
        self.assertIn('GROUP_WRITABLE_PURGE_DIRECTORY',[w['code'] for w in result['warnings']])
        self.assertFalse(tree.exists())
    def test_foreign_directory_owner_group_warn(self):
        tree=self.group_tree_fixture();self.m['keep']=[]
        with patch.object(c.os,'getuid',return_value=os.getuid()+10000),patch.object(c.os,'getgid',return_value=os.getgid()+10000):
            plan,token=self.plan()
        codes={w['code'] for w in plan['warnings'] if w.get('kind')=='DIRECTORY'}
        self.assertEqual(codes,{'PURGE_OWNER_MISMATCH','PURGE_GROUP_MISMATCH'})
    def test_symlink_metadata_reports_owner_group_not_777_mode(self):
        identity=c.fingerprint(self.path.lstat());identity[2]+=10000;identity[3]+=10000;identity[4]=stat.S_IFLNK|0o777
        warnings=c.purge_metadata_warnings('capture/lp01.out',identity,'LINK')
        self.assertEqual({w['code'] for w in warnings},{'PURGE_OWNER_MISMATCH','PURGE_GROUP_MISMATCH'})
    def test_group_writable_hash_mismatch_still_refused(self):
        self.path.chmod(0o664);self.path.write_bytes(b'changed content')
        with self.assertRaises(c.Refuse):self.plan()
    def test_warned_file_requires_no_chmod_or_chown(self):
        self.path.chmod(0o664)
        with patch.object(c.os,'chmod',side_effect=AssertionError('no chmod')),patch.object(c.os,'chown',side_effect=AssertionError('no chown')):
            result=self.apply()
        self.assertEqual(result['status'],'COMPLETE_WITH_WARNINGS')
    def test_directory_instead_of_file(self):
        self.path.unlink(); self.path.mkdir()
        with self.assertRaises(c.Refuse): self.plan()
    def test_path_traversal(self):
        for p in ['../escape','/absolute','x/../y']:
            with self.subTest(p=p),self.assertRaises(c.Refuse): c.safe_path(self.root,p)
    def test_source_scope(self):
        for p in ['CpuBoard/.git/HEAD','CpuBoard/TMS99000/source.c',c.BASE+'system.dsk',c.BASE+'baseline-promotion-assessed-Y2K-20261218/assessed-postboot-system.dsk',c.TOOLS+'SYS300-Y2K-prepatch.dsk.gz','tmspool/lp01.out','tmspool/spoolripper/print.lst']:
            with self.subTest(p=p): self.assertFalse(c.eligible('alpha',p))
    def test_known_scope(self):
        for p in [c.CANDIDATE+'system.dsk',c.RUN+'system.dsk',c.TOOLS+'preflight.py','projectPurge/SYS300-Y2K-STAGE21-promote-assessed-main.py','tmspool/SYS300-phase-01-ahwpghr8/lp01.out']:
            self.assertTrue(c.eligible('alpha',p))
    def test_final_scope(self):
        self.assertFalse(c.eligible('cloud',c.OUT+'SYS300-Y2K-Technical-Paper.pdf'))
        self.assertFalse(c.eligible('alpha','projectPurge/SYS300-Y2K-FINAL-EVIDENCE.tar.gz'))
    def test_manifest_tamper(self):
        path=self.root/'manifest.json'; path.write_text(json.dumps(self.m))
        with self.assertRaises(c.Refuse): c.load_manifest(path,'0'*64)
    def test_manifest_valid(self):
        path=self.root/'manifest.json'; path.write_text(json.dumps(self.m))
        self.assertEqual(c.load_manifest(path,digest(path)),self.m)
    def test_manifest_overlap(self):
        self.m['keep']=self.m['purge'][:]
        path=self.root/'m.json'; path.write_text(json.dumps(self.m))
        with self.assertRaises(c.Refuse): c.load_manifest(path,digest(path))
    def test_receipt_directory_cannot_be_redirected(self):
        self.m['receipt_directory']='other/FINAL'
        with self.assertRaises(c.Refuse): self.apply()
    def test_insufficient_space(self):
        with patch.object(c.shutil,'disk_usage',return_value=type('D',(),{'free':0})()),self.assertRaises(c.Refuse): self.apply()
        self.assertTrue(self.path.exists())
    def test_already_absent_planned_directory_is_recorded(self):
        tree=self.root/c.EXPERIMENT/'y2k-traces';tree.mkdir(parents=True)
        p=tree/'one.jsonl.gz';p.write_bytes(b'evidence');p.chmod(0o600)
        self.m['purge'].append({'path':str(p.relative_to(self.root)),'sha256':digest(p),'evidence':True})
        self.m['trees']=[str(tree.relative_to(self.root))]
        original=c.Path.rmdir
        def removed(path):
            original(path)
            if path==tree:raise FileNotFoundError('storage already pruned empty directory')
        with patch.object(c.Path,'rmdir',new=removed):result=self.apply()
        journal=(self.root/result['receipt_directory']/'PURGE-JOURNAL.jsonl').read_text()
        self.assertIn('already_absent_planned_directory',journal);self.assertFalse(tree.exists())
    def test_root_apply(self):
        p,t=self.plan()
        with patch.object(c.os,'getuid',return_value=0),self.assertRaises(c.Refuse): c.apply_plan(self.root,self.m,p,t)
    def test_success_exact_archive(self):
        payload=self.path.read_bytes(); keep_before=self.keep.stat()
        r=self.apply(); self.assertFalse(self.path.exists())
        final=self.root/r['receipt_directory']
        with tarfile.open(final/'FINAL-EVIDENCE.tar.gz','r:gz') as t:
            self.assertEqual(t.getnames(),[self.m['purge'][0]['path']])
            self.assertEqual(t.extractfile(t.getmembers()[0]).read(),payload)
        self.assertEqual(c.fingerprint(self.keep.stat()),c.fingerprint(keep_before))
        self.assertTrue((final/'COMPLETE.json').is_file())
        self.assertEqual(len((final/'PURGE-JOURNAL.jsonl').read_text().splitlines()),2)
    def test_purge_disposable_not_archived(self):
        self.m['purge'][0]['evidence']=False
        r=self.apply()
        with tarfile.open(self.root/r['receipt_directory']/'FINAL-EVIDENCE.tar.gz','r:gz') as t:
            self.assertEqual(t.getnames(),[])
    def test_readonly_file_supported(self):
        self.path.chmod(0o400); self.apply(); self.assertFalse(self.path.exists())
    def test_existing_final_refused(self):
        (self.root/self.m['receipt_directory']).mkdir()
        with self.assertRaises(c.Refuse): self.apply()
        self.assertTrue(self.path.exists())
    def test_archive_failure_before_delete(self):
        with patch.object(c.tarfile,'open',side_effect=OSError('fail')),self.assertRaises(OSError): self.apply()
        self.assertTrue(self.path.exists())
    def test_readback_failure_before_delete(self):
        original=c.stream_hash
        def bad(f):
            if isinstance(f,tarfile.ExFileObject): return '0'*64
            return original(f)
        with patch.object(c,'stream_hash',side_effect=bad),self.assertRaises(c.Refuse): self.apply()
        self.assertTrue(self.path.exists())
    def test_fuser_diagnostic_not_idle(self):
        r=type('R',(),{'returncode':1,'stdout':b'','stderr':b'usage'})()
        with patch.object(c.shutil,'which',return_value='/mock'),patch.object(c.subprocess,'run',return_value=r),self.assertRaises(c.Refuse): c.holders([self.path])
    def test_fuser_busy(self):
        r=type('R',(),{'returncode':0,'stdout':b'123','stderr':b''})()
        with patch.object(c.shutil,'which',return_value='/mock'),patch.object(c.subprocess,'run',return_value=r),self.assertRaises(c.Refuse): c.holders([self.path])
    def test_fuser_clean_idle_and_no_separator(self):
        r=type('R',(),{'returncode':1,'stdout':b'','stderr':b''})()
        with patch.object(c.shutil,'which',return_value='/mock'),patch.object(c.subprocess,'run',return_value=r) as run:
            c.holders([self.path]); self.assertNotIn('--',run.call_args.args[0])
    def test_fuser_batches(self):
        r=type('R',(),{'returncode':1,'stdout':b'','stderr':b''})()
        with patch.object(c.shutil,'which',return_value='/mock'),patch.object(c.subprocess,'run',return_value=r) as run:
            c.holders([self.path]*130); self.assertEqual(run.call_count,3)
    def test_out_of_scope_manifest(self):
        self.m['purge'][0]['path']='CpuBoard/main.c'
        with self.assertRaises(c.Refuse): self.plan()
    def test_unexpected_tree_file_refused(self):
        # Alpha-shaped synthetic tree; plan only, never Alpha apply.
        tree=self.root/c.CANDIDATE; tree.mkdir(parents=True)
        (tree/'surprise').write_text('unknown'); self.m['host']='alpha'; self.m['purge']=[]; self.m['trees']=[c.CANDIDATE.rstrip('/')]
        with self.assertRaises(c.Refuse): self.plan()
    def test_tree_symlink_recorded_not_followed(self):
        tree=self.root/c.CANDIDATE; tree.mkdir(parents=True)
        (tree/'lp01.out').symlink_to('/nonexistent/target')
        self.m['host']='alpha'; self.m['purge']=[]; self.m['trees']=[c.CANDIDATE.rstrip('/')]
        p,t=self.plan(); self.assertEqual(p['links'][0]['target'],'/nonexistent/target')
    def alpha_fixture(self):
        r=self.root/'co-scientist-outputs'; (r/'projectPurge').mkdir(parents=True)
        tree=r/c.TOOLS; tree.mkdir()
        purge=tree/'consumed.py'; purge.write_text('old helper'); purge.chmod(0o600)
        keep=tree/'SYS300-Y2K-prepatch.dsk.gz'; keep.write_text('PRE'); keep.chmod(0o400)
        capture=r/c.CANDIDATE; capture.mkdir(parents=True)
        raw=capture/'io.jsonl'; raw.write_text('evidence'); raw.chmod(0o600)
        (capture/'lp01.out').symlink_to('/nonexistent/protected-target')
        m={'schema':c.SCHEMA,'host':'alpha','purge':[{'path':str(p.relative_to(r)),'sha256':digest(p),'evidence':True} for p in (purge,raw)],
           'keep':[{'path':str(keep.relative_to(r)),'sha256':digest(keep)}],
           'trees':[c.TOOLS.rstrip('/'),c.CANDIDATE.rstrip('/')], 'receipt_directory':c.RECEIPT_DIRS['alpha']}
        return r,m,keep,capture
    def test_alpha_shaped_purge_links_and_kept_pre(self):
        r,m,keep,capture=self.alpha_fixture(); p,t=c.make_plan(r,m); before=c.fingerprint(keep.stat())
        with patch.object(c.Path,'home',return_value=self.root),patch.object(c,'mount_guard'),patch.object(c,'ALPHA_UID',os.getuid()):
            result=c.apply_plan(r,m,p,t,audit=lambda paths:None)
        self.assertEqual(c.fingerprint(keep.stat()),before); self.assertFalse(capture.exists())
        self.assertEqual(len(result['removed_files_and_links']),3)
    def test_alpha_busy_before_backup(self):
        r,m,keep,capture=self.alpha_fixture(); p,t=c.make_plan(r,m)
        def busy(paths): raise c.Refuse('busy')
        with patch.object(c.Path,'home',return_value=self.root),patch.object(c,'mount_guard'),patch.object(c,'ALPHA_UID',os.getuid()),self.assertRaises(c.Refuse):
            c.apply_plan(r,m,p,t,audit=busy)
        self.assertFalse((r/m['receipt_directory']).exists()); self.assertTrue(capture.exists())
    def test_overlap_trees_refused(self):
        tree=self.root/c.CANDIDATE/'phase'; tree.mkdir(parents=True)
        self.m['host']='alpha'; self.m['purge']=[]; self.m['trees']=[c.CANDIDATE.rstrip('/'),c.CANDIDATE+'phase']
        with self.assertRaises(c.Refuse): self.plan()

if __name__=='__main__': unittest.main()
