"""Synthetic final-corpus lookup safety and lifecycle tests."""
import hashlib
import io
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from y2k_test_evidence import Evidence, CORPUS_RELATIVE

class CorpusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.archive=self.root/CORPUS_RELATIVE
        self.archive.parent.mkdir(parents=True)
        with tarfile.open(self.archive,'w:gz') as t:
            info=tarfile.TarInfo('uploads/test.json');info.size=5;t.addfile(info,io.BytesIO(b'FINAL'))
        self.e=Evidence(self.root,hashlib.sha256(self.archive.read_bytes()).hexdigest());self.addCleanup(self.e.close)
    def test_archive_preferred_over_loose_intermediate(self):
        (self.root/'uploads').mkdir();(self.root/'uploads/test.json').write_bytes(b'wrong loose copy')
        self.assertEqual(self.e.path('uploads/test.json').read_bytes(),b'FINAL')
    def test_exact_owner_only_temp_and_cleanup(self):
        p=self.e.path('uploads/test.json');self.assertNotIn(self.root,p.parents)
        self.assertEqual(stat.S_IMODE(p.stat().st_mode),0o600);self.e.close();self.assertFalse(p.exists())
    def test_changed_archive_refused(self):
        self.e.path('uploads/test.json');self.archive.write_bytes(self.archive.read_bytes()+b'x')
        with self.assertRaises(ValueError):self.e.path('uploads/test.json')
    def test_wrong_sha_refused(self):
        self.e.expected='0'*64
        with self.assertRaises(ValueError):self.e.path('uploads/test.json')
    def test_unsafe_requested_path_refused(self):
        for p in ['../escape','uploads/../escape','/uploads/test.json','uploads/sub/test.json']:
            with self.subTest(p=p),self.assertRaises(ValueError):self.e.path(p)
    def test_archive_symlink_refused(self):
        other=self.archive.with_name('other.tar.gz');self.archive.rename(other);self.archive.symlink_to(other)
        with self.assertRaises(ValueError):self.e.path('uploads/test.json')
    def test_unarchived_kept_fixture_stays_loose(self):
        (self.root/'uploads').mkdir();p=self.root/'uploads/kept.json';p.write_bytes(b'PRE authority')
        self.assertEqual(self.e.path('uploads/kept.json'),p)

if __name__=='__main__':unittest.main()
