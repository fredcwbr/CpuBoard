#!/usr/bin/env python3
"""Build and test supplied host sources; all build output goes to a temp directory."""
from pathlib import Path
import subprocess,tempfile,os
P=Path(__file__).resolve().parent
sources='sim990 simops simfops simeops simio simdsk simfpy simtape sim911 sim945 binloader screen ibmfloat'.split()
flags=['-DUNIX','-DLINUX','-DANSICRT','-g','-O0','-I',str(P)]
ldflags=[]
if os.environ.get('SIM990_SANITIZE')=='1':
    ldflags=['-fsanitize=address,undefined','-fno-omit-frame-pointer']
    flags+=ldflags
def run(args): subprocess.run(args,check=True)
with tempfile.TemporaryDirectory(prefix='sim990-cru-tests-') as tmp:
    t=Path(tmp)
    for name in sources:
        extra=['-Dmain=sim990_reference_main'] if name=='sim990' else []
        run(['gcc',*flags,*extra,'-c',str(P/(name+'.c')),'-o',str(t/(name+'.o'))])
    run(['gcc',*flags,'-c',str(P/'test_cru_tb.c'),'-o',str(t/'test_cru_tb.o')])
    objs=[str(t/(n+'.o')) for n in sources if n!='simio']
    run(['gcc',*ldflags,*objs,str(t/'test_cru_tb.o'),'-pthread','-o',str(t/'test_cru_tb')])
    run([str(t/'test_cru_tb')])
print('Host source compile and CRU dispatch regression passed; temp build removed.')
