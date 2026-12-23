"""Independent RORG object/link check using Ralph Benzinger's xas99.
The assembler is supplied by path; no download/install/media operation occurs.
All object files, listings, and linked test binaries are temporary.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import patch


def verify(xas):
    xas=Path(xas).resolve()
    checks=[]
    variants=[('worker',lambda base:patch.worker(base)),
              ('VCONC',lambda base:patch.driver(base,0x5bc0)),
              ('D300C',lambda base:patch.driver(base,0x5f00))]
    with tempfile.TemporaryDirectory(prefix='native-eoj-xas-') as tmp:
        tmp=Path(tmp)
        for name,make in variants:
            src=tmp/(name+'.asm');obj=tmp/(name+'.obj')
            src.write_text(make(0).source())
            subprocess.run([sys.executable,str(xas),'-R','--quiet-opts','-o',str(obj),str(src)],check=True,capture_output=True)
            for base in (0x8000,0x9000,0xc000,0xe000):
                linked=tmp/(name+f'-{base:04x}.bin')
                subprocess.run([sys.executable,str(xas),'-b','-a',f'>{base:04X}','-l',str(obj),'-o',str(linked)],check=True,capture_output=True)
                actual=linked.read_bytes();expected=make(base).finish()
                if actual!=expected:raise AssertionError(f'xas99 object relocation mismatch: {name} at >{base:04X}')
                checks.append(dict(module=name,base=f'>{base:04X}',length=len(actual),sha256=hashlib.sha256(actual).hexdigest()))
    return dict(checks=checks,passed=len(checks),assembler_sha256=hashlib.sha256(xas.read_bytes()).hexdigest(),
                xcommon_sha256=hashlib.sha256((xas.parent/'xcommon.py').read_bytes()).hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--xas',required=True)
    print(json.dumps(verify(p.parse_args().xas),indent=2))
