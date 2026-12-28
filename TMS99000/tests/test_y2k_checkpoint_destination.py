"""Stage18 unit tests: temporary local files and explicit snapshot/kernel fixtures.
Never accesses /home/fred, sudo, real block topology or a simulator.
"""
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
import check_y2k_checkpoint_destination as m
from y2k_test_evidence import evidence_path
CORPUS=evidence_path('uploads/stage17Result.txt')


class Destination(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.parent=Path(self.tmp.name);self.parent.chmod(0o700);self.target=self.parent/'new-checkpoint'
        self.uid=os.getuid();self.device=self.parent.stat().st_dev
        self.vfs=patch.object(m.os,'statvfs',return_value=SimpleNamespace(f_bavail=1000000,f_frsize=4096,f_flag=0));self.vfs.start();self.addCleanup(self.vfs.stop)
    def check(self):return m.destination(self.parent,self.target,self.uid,self.device)
    def test_positive_no_directory_created(self):
        r=self.check();self.assertTrue(r['target_absent']);self.assertEqual(r['required_bytes'],744942112);self.assertFalse(self.target.exists())
    def test_existing_directory(self):
        self.target.mkdir()
        with self.assertRaises(RuntimeError):self.check()
        self.assertTrue(self.target.is_dir())
    def test_existing_regular_file_preserved(self):
        self.target.write_bytes(b'KEEP')
        with self.assertRaises(RuntimeError):self.check()
        self.assertEqual(self.target.read_bytes(),b'KEEP')
    def test_dangling_symlink_preserved(self):
        self.target.symlink_to(self.parent/'absent')
        with self.assertRaises(RuntimeError):self.check()
        self.assertTrue(self.target.is_symlink())
    def test_parent_alias(self):
        alias=self.parent/'alias';alias.symlink_to(self.parent,target_is_directory=True)
        with self.assertRaises(RuntimeError):m.destination(alias,alias/'new',self.uid,self.device)
    def test_wrong_owner(self):
        with self.assertRaises(RuntimeError):m.destination(self.parent,self.target,self.uid+1,self.device)
    def test_wrong_device(self):
        with self.assertRaises(RuntimeError):m.destination(self.parent,self.target,self.uid,self.device+1)
    def test_group_writable_parent(self):
        self.parent.chmod(0o770)
        with self.assertRaises(RuntimeError):self.check()
    def test_low_space(self):
        with patch.object(m.os,'statvfs',return_value=SimpleNamespace(f_bavail=1,f_frsize=4096,f_flag=0)):
            with self.assertRaises(RuntimeError):self.check()
    def test_readonly_filesystem(self):
        with patch.object(m.os,'statvfs',return_value=SimpleNamespace(f_bavail=1000000,f_frsize=4096,f_flag=os.ST_RDONLY)):
            with self.assertRaises(RuntimeError):self.check()
    def test_nested_not_direct_target(self):
        with self.assertRaises(RuntimeError):m.destination(self.parent,self.target/'nested',self.uid,self.device)
    def test_helper_seal_and_change(self):
        p=self.parent/'helper.py';p.write_bytes(b'#test\n');p.chmod(0o600)
        self.assertEqual(m.file_seal(p,self.uid,m.digest(b'#test\n'))['links'],1)
        with self.assertRaises(RuntimeError):m.file_seal(p,self.uid,'0'*64)
    def test_hardlinked_helper_refused(self):
        p=self.parent/'helper.py';p.write_bytes(b'#test');p.chmod(0o600);(self.parent/'alias.py').hardlink_to(p)
        with self.assertRaises(RuntimeError):m.file_seal(p,self.uid)


class KernelFixtures(unittest.TestCase):
    parent=Path('/home/fred/co-scientist-outputs/TI990 regen/host-reference-pristine-SYS300')
    mount='57 1 253:13 / /home/fred/co-scientist-outputs rw,relatime - ext4 /dev/mapper/vgSDD-coSci rw\n'
    def test_mount_fixture(self):self.assertEqual(m.mount_record(self.parent,64781,self.mount)['source'],'/dev/mapper/vgSDD-coSci')
    def test_wrong_mount(self):
        for text in [self.mount.replace('253:13','253:14'),self.mount.replace('ext4','tmpfs'),self.mount.replace('rw,relatime','ro,relatime'),self.mount.replace('vgSDD-coSci','other')]:
            with self.subTest(text=text),self.assertRaises(RuntimeError):m.mount_record(self.parent,64781,text)
    def test_topology_fixture(self):
        data={'blockdevices':[{'name':'/dev/mapper/vgSDD-coSci','type':'lvm','maj:min':'253:13','children':[{'name':'/dev/sdd','type':'disk','maj:min':'8:48','model':'ST1000DM010'}]}]}
        with patch.object(m.Path,'is_file',return_value=True),patch.object(m.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps(data),stderr='')) as run:
            self.assertEqual(m.topology(64781),data);self.assertIn('--inverse',run.call_args.args[0])
    def test_topology_failure(self):
        with patch.object(m.Path,'is_file',return_value=True),patch.object(m.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='fixture refusal')):
            with self.assertRaises(RuntimeError):m.topology(64781)
    def test_wrong_topology_device(self):
        data={'blockdevices':[{'maj:min':'253:14'}]}
        with patch.object(m.Path,'is_file',return_value=True),patch.object(m.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=json.dumps(data),stderr='')):
            with self.assertRaises(RuntimeError):m.topology(64781)


@unittest.skipUnless(CORPUS.exists(),'operator snapshot fixture absent')
class Snapshot(unittest.TestCase):
    def setUp(self):
        t=CORPUS.read_text();self.r,_=json.JSONDecoder().raw_decode(t,t.index('{'))
    def test_accepted_full_snapshot(self):self.assertIsNone(m.validate_snapshot(self.r))
    def test_volatile_timestamp_excluded(self):self.r['utc']='fixture later';m.validate_snapshot(self.r)
    def test_raw_log_changed(self):
        fp=next(x for x in self.r['protected_records'] if '/maintenance-continuation-01/phase-03/io.jsonl' in x['path']);fp['sha256']='f'*64
        with self.assertRaises(RuntimeError):m.validate_snapshot(self.r)
    def test_control_identity_changed(self):self.r['protected_records'][0]['inode']+=1;self.assertRaises(RuntimeError,m.validate_snapshot,self.r)
    def test_helper_metadata_changed(self):self.r['checker']['ctime_ns']+=1;self.assertRaises(RuntimeError,m.validate_snapshot,self.r)
    def test_wrong_action_flag(self):self.r['copy_created']=True;self.assertRaises(RuntimeError,m.validate_snapshot,self.r)
    def test_duplicate_record(self):self.r['protected_records'][-1]=copy.deepcopy(self.r['protected_records'][0]);self.assertRaises(RuntimeError,m.validate_snapshot,self.r)


class CLI(unittest.TestCase):
    def test_wrong_account_refuses_without_alpha_access(self):
        stream=io.StringIO()
        with patch.object(m.os,'getuid',return_value=1001),patch.object(m.sys,'argv',['check']),patch('sys.stdout',stream):self.assertEqual(m.main(),2)
        self.assertEqual(json.loads(stream.getvalue())['status'],'STOP_DESTINATION_READINESS_NO_ACTION')
    def test_mutating_modes_rejected(self):
        for flag in ['--copy','--freeze','--promote','--boot','--mkdir','--force','--target']:
            with self.subTest(flag=flag),patch.object(m.sys,'argv',['check',flag]),patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):m.main()
    def test_source_has_no_filesystem_mutators(self):
        tree=ast.parse(Path(m.__file__).read_text());blocked={'mkdir','chmod','chown','unlink','rename','replace','truncate','rmdir','symlink_to','hardlink_to','kill','Popen','system'}
        self.assertFalse([n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in blocked])
    def test_duplicate_json_key_refused(self):
        with self.assertRaises(RuntimeError):json.loads('{"x":1,"x":2}',object_pairs_hook=m.unique)


if __name__=='__main__':unittest.main()
