"""Read final Y2K regression corpus into owner-only TEMP files for tests.
No workspace/Alpha write or guest action. No tar extraction API is used.
"""
import atexit
import hashlib
import os
from pathlib import Path
import stat
import tarfile
import tempfile

CORPUS_RELATIVE = 'co-scientist-outputs/Y2K date-format correction handover/SYS300-Y2K-FINAL-REGRESSION-CORPUS.tar.gz'
CORPUS_SHA256 = '34ed0cf60ec68567747f87cb0d053001c34ce0c740c9f73d4adcb44ad3cf07af'

def workspace_root():
    return next(p for p in Path(__file__).resolve().parents if (p/'uploads').is_dir())

class Evidence:
    def __init__(self, root, expected=CORPUS_SHA256):
        self.root=Path(root); self.expected=expected; self.temp=None; self.names=None; self.identity=None
    def close(self):
        if self.temp is not None: self.temp.cleanup(); self.temp=None
    def path(self, relative):
        rel=Path(relative)
        if len(rel.parts)!=2 or rel.parts[0]!='uploads' or '..' in rel.parts or str(rel)!=relative:
            raise ValueError('only exact uploads/filename fixture lookups are allowed')
        archive=self.root/CORPUS_RELATIVE
        if archive.exists():
            s=archive.lstat(); current=(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
            if not stat.S_ISREG(s.st_mode) or archive.resolve()!=archive or s.st_nlink!=1:
                raise ValueError('unsafe final corpus')
            if self.identity is not None and current!=self.identity:
                raise ValueError('final corpus changed during tests')
            if self.names is None:
                with archive.open('rb') as f:
                    h=hashlib.file_digest(f,'sha256').hexdigest()
                if h!=self.expected: raise ValueError('final regression corpus SHA256 mismatch')
                with tarfile.open(archive,'r:gz') as t:
                    members=t.getmembers(); self.names={m.name for m in members}
                    if len(self.names)!=len(members) or any(not m.isfile() or len(Path(m.name).parts)!=2 or Path(m.name).parts[0]!='uploads' or m.size>67108864 for m in members):
                        raise ValueError('unsafe final corpus members')
                self.identity=current
            if relative in self.names:
                if self.temp is None:
                    self.temp=tempfile.TemporaryDirectory(prefix='y2k-final-regression-')
                    # Register AFTER tempfile's weakref exit handler is installed.
                    atexit.register(self.close)
                path=Path(self.temp.name)/rel.name
                if not path.exists():
                    with tarfile.open(archive,'r:gz') as t:
                        with t.extractfile(relative) as f:data=f.read(67108865)
                    if len(data)>67108864:raise ValueError('oversized fixture')
                    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                    with os.fdopen(fd,'wb') as f:f.write(data)
                return path
        path=self.root/rel
        if path.resolve(strict=False)!=path:raise ValueError('aliased loose fixture')
        return path

_instance=None

def evidence_path(relative):
    global _instance
    if _instance is None:
        _instance=Evidence(workspace_root())
    return _instance.path(relative)

def evidence_available(relative):
    return evidence_path(relative).is_file()
