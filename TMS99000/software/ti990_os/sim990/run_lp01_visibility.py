#!/usr/bin/env python3
"""Offline LP01 visibility tests; no live process, sockets or guest boot.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
"""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile
from run_lp01_candidate import SOURCES
P=Path(__file__).resolve().parent
CAPTURE_SHA='4d4162c856dd701a4c6e20ef2493fa2d6c607c1fc29b314b7ce2796b4b03a433'
def digest(b): return hashlib.sha256(b).hexdigest()
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--sanitize',action='store_true')
    a.add_argument('--baseline-ref',help='Optional Git reference before visibility patch; audit default preprocessed simio equality')
    a.add_argument('--output-dir',type=Path,required=True)
    args=a.parse_args()
    fixture=P/'lp01-fixtures/LP01-live-buffer.bin'; data=fixture.read_bytes()
    if len(data)!=3439 or digest(data)!=CAPTURE_SHA: raise SystemExit('STOP: capture fixture mismatch')
    files=sorted([*P.glob('*.c'),*P.glob('*.h'),P/'run_lp01_visibility.py',P/'run_lp01_candidate.py'])
    before={x.name:digest(x.read_bytes()) for x in files}
    env=dict(os.environ)
    san=['-fsanitize=address,undefined','-fno-omit-frame-pointer'] if args.sanitize else []
    if args.sanitize:
        env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    warnings=[]
    def call(cmd,input=None):
        r=subprocess.run(cmd,input=input,text=True,capture_output=True,env=env)
        if r.returncode: raise RuntimeError(f'{cmd}: exit {r.returncode}\n{r.stdout}\n{r.stderr}')
        if r.stderr: warnings.append(r.stderr)
        return r.stdout
    git=lambda *x:call(['git','-C',str(P),*x]).strip()
    audit=None
    if args.baseline_ref:
        old=call(['git','-C',str(P),'show',f'{args.baseline_ref}:{git("rev-parse","--show-prefix")}simio.c'])
        cmd=['gcc','-DUNIX','-DLINUX','-DANSICRT','-E','-P','-x','c','-','-I',str(P)]
        oldpp=call(cmd,old); newpp=call(cmd,(P/'simio.c').read_text())
        if oldpp!=newpp: raise SystemExit('STOP: default simio preprocessed tokens changed')
        audit={'ref':args.baseline_ref,'default_preprocessed_equal':True,'sha256':digest(newpp.encode())}
    result={'variant':'sanitized' if args.sanitize else 'normal','revision':git('rev-parse','HEAD'),
            'branch':git('branch','--show-current'),'compiler':call(['gcc','--version']).splitlines()[0],
            'source_sha256':before,'capture_sha256':CAPTURE_SHA,'baseline_audit':audit,'matrix':{},
            'live_process_accessed':False,'guest_booted':False,'durability_claimed':False}
    with tempfile.TemporaryDirectory(prefix='lp01-visibility-') as tmp:
        root=Path(tmp)
        for candidate in [False,True]:
            key='candidate' if candidate else 'default'; build=root/key; build.mkdir()
            work=build/'files with spaces'; work.mkdir()
            flags=['-DUNIX','-DLINUX','-DANSICRT','-g','-O0','-I',str(P),*san]
            if candidate: flags+=['-DSIM990_LP01_CANDIDATE']
            for src in SOURCES:
                call(['gcc',*flags,*(['-Dmain=sim990_reference_main'] if src=='sim990' else []),'-c',str(P/(src+'.c')),'-o',str(build/(src+'.o'))])
            call(['gcc',*flags,'-c',str(P/'test_lp01_visibility.c'),'-o',str(build/'test.o')])
            objs=[str(build/(s+'.o')) for s in SOURCES if s!='simio']
            call(['gcc',*san,*objs,str(build/'test.o'),'-pthread','-o',str(build/'visibility')])
            output=call([str(build/'visibility'),str(work),str(fixture)])
            summary=json.loads(output)
            if summary['failures']: raise RuntimeError('Visibility test failed')
            call(['gcc',*flags,'-c',str(P/'sim990.c'),'-o',str(build/'full-main.o')])
            full=[str(build/(s+'.o')) for s in SOURCES if s!='sim990']
            call(['gcc',*san,str(build/'full-main.o'),*full,'-pthread','-o',str(build/'sim990-full')])
            result['matrix'][key]={'flags':flags,'summary':summary,'full_executable_linked_not_launched':True}
    if before!={x.name:digest(x.read_bytes()) for x in files} or fixture.read_bytes()!=data:
        raise RuntimeError('Inputs changed during test')
    result.update(inputs_unchanged=True,status='OFFLINE_VISIBILITY_TESTED_NOT_DEPLOYED',
                  compiler_warning_count=sum(x.count('warning:') for x in warnings),
                  compiler_warning_locations=sorted({line.strip() for w in warnings for line in w.splitlines() if 'warning:' in line}))
    args.output_dir.mkdir(parents=True,exist_ok=False)
    (args.output_dir/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result['matrix'],indent=2))
    print('Results:',args.output_dir/'results.json')
if __name__=='__main__': main()
