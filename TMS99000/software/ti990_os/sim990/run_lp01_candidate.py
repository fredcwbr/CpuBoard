#!/usr/bin/env python3
"""Offline opt-in printer candidate matrix: default baseline + candidate CPU/IRQ.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol. Never boots or connects.
"""
from pathlib import Path
import argparse, hashlib, json, os, subprocess, tempfile
P=Path(__file__).resolve().parent
EXPECTED='58ebe41152999d1ac675c5b8d7efbbe7f9abffb41f6f0bf87654e84ba052b399'
SOURCES='sim990 simops simfops simeops simio simdsk simfpy simtape sim911 sim945 binloader screen ibmfloat'.split()
def sha(b): return hashlib.sha256(b).hexdigest()
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--sanitize',action='store_true')
    a.add_argument('--fixture',type=Path,default=P.parents[1]/'LP01 printer handoff checkpoint'/'LPDSR-linked.bin')
    a.add_argument('--output-dir',type=Path,required=True)
    args=a.parse_args();data=args.fixture.read_bytes()
    if len(data)!=1086 or sha(data)!=EXPECTED:raise SystemExit('BLOCKED: LPDSR fixture mismatch')
    variant='sanitized' if args.sanitize else 'normal'
    args.output_dir.mkdir(parents=True,exist_ok=True)
    trace=args.output_dir/f'LP01-candidate-{variant}-trace.jsonl'
    result=args.output_dir/f'LP01-candidate-{variant}-results.json'
    if trace.exists() or result.exists():raise SystemExit('Refusing to overwrite evidence')
    files=sorted([*P.glob('*.c'),*P.glob('*.h'),Path(__file__).resolve()])
    before={f.name:sha(f.read_bytes()) for f in files}
    env=dict(os.environ)
    san=['-fsanitize=address,undefined','-fno-omit-frame-pointer'] if args.sanitize else []
    if args.sanitize:
        env['ASAN_OPTIONS']='detect_leaks=1:halt_on_error=1'
        env['UBSAN_OPTIONS']='halt_on_error=1:print_stacktrace=1'
    warnings=[]
    def call(cmd):
        r=subprocess.run(cmd,text=True,capture_output=True,env=env)
        if r.returncode:raise RuntimeError(f'{cmd}: exit {r.returncode}\n{r.stderr}\n{r.stdout[-8000:]}')
        if r.stderr:warnings.append(r.stderr)
        return r.stdout
    git=lambda *x:subprocess.check_output(['git','-C',str(P),*x],text=True).strip()
    metadata={'revision_before_commit':git('rev-parse','HEAD'),'branch':git('branch','--show-current'),
        'tracked_diff_before_build':git('diff','--'),'working_tree_status':git('status','--short'),
        'compiler':call(['gcc','--version']).splitlines()[0]}
    matrix={};candidate_trace=''
    with tempfile.TemporaryDirectory(prefix='lp01-candidate-') as tmp:
        root=Path(tmp);fixture=root/'driver.bin';fixture.write_bytes(data)
        for candidate in [False,True]:
            build=root/('candidate' if candidate else 'default');build.mkdir()
            flags=['-DUNIX','-DLINUX','-DANSICRT','-g','-O0','-I',str(P),*san]
            if candidate:flags+=['-DSIM990_LP01_CANDIDATE']
            for s in SOURCES:
                call(['gcc',*flags,*(['-Dmain=sim990_reference_main'] if s=='sim990' else []),
                    '-c',str(P/(s+'.c')),'-o',str(build/(s+'.o'))])
            objs=[str(build/(s+'.o')) for s in SOURCES if s!='simio']
            runs={}
            for harness in ['test_cru_tb','test_lp01_candidate' if candidate else 'test_lp01_baseline']:
                call(['gcc',*flags,'-c',str(P/(harness+'.c')),'-o',str(build/(harness+'.o'))])
                call(['gcc',*san,*objs,str(build/(harness+'.o')),'-pthread','-o',str(build/harness)])
                output=call([str(build/harness),*([str(fixture)] if harness!='test_cru_tb' else [])])
                if harness=='test_cru_tb':runs[harness]={'stdout':output.strip()}
                else:
                    rows=[json.loads(x) for x in output.splitlines()];summary=rows[-1]
                    if summary.get('kind')!='summary' or summary['failures']:raise RuntimeError('Bad harness verdict')
                    runs[harness]={'summary':summary,'trace_sha256':sha(output.encode())}
                    if candidate:
                        if not summary['real_irq_deliveries']:raise RuntimeError('No real IRQ delivery')
                        candidate_trace=output
                    else:runs[harness]['known_incompatibilities']=[r for r in rows if r['kind']=='known_incompatibility']
            matrix['candidate' if candidate else 'default']={'flags':flags,'runs':runs}
    if before!={f.name:sha(f.read_bytes()) for f in files} or args.fixture.read_bytes()!=data:
        raise RuntimeError('Source/fixture changed during execution')
    evidence={'variant':variant,'status':'OFFLINE_CANDIDATE_TESTED_NOT_LIVE_ACCEPTED',**metadata,
        'fixture_sha256':EXPECTED,'source_sha256':before,'inputs_unchanged':True,'matrix':matrix,
        'compiler_warning_count':sum(w.count('warning:') for w in warnings),
        'compiler_warning_locations':sorted(set(line for w in warnings for line in w.splitlines() if 'warning:' in line)),
        'sanitizer_options':{k:env[k] for k in ['ASAN_OPTIONS','UBSAN_OPTIONS'] if k in env},
        'policies':{'acceptance_edge':'matching SBO after valid LDCR and matching SBZ',
            'initial_ready_irq':'disabled-to-enabled while ready; coalesced pending',
            'completion':'synchronous high-edge completion; request retained independently of CPU mask',
            'host_output':'all recovered bytes preserved; no CR/LF/FF conversion; width mask 7 or 8',
            'interrupt_fixture':'real IRQ14 vector to LPINT in harness workspace >0B00; R6 to harness RTWP >7000'},
        'limitations':['Not full DX10 dispatcher/boot or alpha overlay identity.',
            'No RP2040/hardware timing acceptance; no real printer speed model.',
            'Mixed PRINTER/non-PRINTER sharing one IRQ level unsupported; configured LP01 uses dedicated IRQ14.',
            'stdio buffering means accepted data is not a durable disk-write guarantee.']}
    with trace.open('x') as f:f.write(candidate_trace)
    with result.open('x') as f:json.dump(evidence,f,indent=2);f.write('\n')
    print(variant,json.dumps({k:v['runs'] for k,v in matrix.items()},indent=2))
if __name__=='__main__':main()
