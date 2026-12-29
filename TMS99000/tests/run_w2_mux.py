#!/usr/bin/env python3
"""Reproduce W2 mux48 host validation with synthetic data and disposable builds.

No real USB, guest media, boot, service, flash or remote operation. Use --sanitize
for C ASan/UBSan. Both modes run the same Python/C interoperability and 48-PTY tests.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, under Frederico's direction.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

P = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--sanitize', action='store_true')
parser.add_argument('--log-dir', type=Path, help='Optional new output directory; refuse existing log files')
a = parser.parse_args()
flags = ['-std=c99','-Wall','-Wextra','-Werror','-O1','-g','-I',str(P/'include')]
if a.sanitize:
    flags += ['-fsanitize=address,undefined','-fno-omit-frame-pointer','-fno-pie','-no-pie']
env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
           ASAN_OPTIONS='detect_leaks=1:abort_on_error=1',
           UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
results = []
if a.log_dir:
    a.log_dir.mkdir(parents=True, exist_ok=True)

def run(name, cmd, cwd=None):
    result = subprocess.run([str(x) for x in cmd], cwd=cwd, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    raw = result.stdout
    print(raw.decode(errors='replace'), end='')
    results.append(dict(id=name, command=[str(x) for x in cmd], exit=result.returncode,
                        sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw)))
    if a.log_dir:
        with (a.log_dir/(name+'.log')).open('xb') as f:f.write(raw)
    if result.returncode:
        raise SystemExit(result.returncode)

with tempfile.TemporaryDirectory(prefix='w2-mux48-') as td:
    temp=Path(td)
    peer=temp/'peer'
    run('build-w2-peer',['gcc',*flags,P/'tests/test_w2_mux.c',
        *[P/'src'/n for n in ['ti990_mux.c','tms99000_uart.c','ti990_mmu.c','tms99000.c','ti990_rgb.c']],'-o',peer])
    env['W2_MUX_PEER']=str(peer)
    run('w2-firmware-codec',[peer])
    native=['tms99000.c','tms99000_uart.c','ti990_mmu.c','ti990_ds10.c',
            'ti990_exfat.c','ti990_pager.c','ti990_devtab.c','ti990_memstat.c',
            'ti990_mux.c','ti990_rtc.c','ti990_ds1307.c','ti990_rgb.c']
    run('build-w2-monitor',['gcc',*flags,P/'tests/test_w2_monitor.c',
        *[P/'src'/n for n in native],'-o',temp/'monitor'])
    run('w2-real-monitor',[temp/'monitor'])
    run('w2-python-pty-cross-language',['python3','-B','-m','unittest','discover',
        '-s',P/'tests','-p','test_w2_mux.py','-v'])
    # Re-run W1's target resource/IRQ/pager harness against the actual W2 source.
    run('build-w1-target',['gcc',*flags,P/'tests/test_w1_target_capacity.c',
        *[P/'src'/n for n in native],'-o',temp/'w1-target'])
    run('retained-w1-target',[temp/'w1-target'])
    for pattern,label in [('test_usb_mirror.py','retained-usb-recorder'),
                          ('test_mux_passthrough_inspector.py','retained-inspector')]:
        run(label,['python3','-B','-m','unittest','discover','-s',P/'tests','-p',pattern,'-v'])
    v=P/'software/ti990_os/sim990'
    run('build-w1-sim911',['gcc','-DUNIX','-DLINUX','-DANSICRT','-O1','-g','-Wall','-Wextra','-Werror',
        *(['-fsanitize=address,undefined','-fno-pie','-no-pie'] if a.sanitize else []),
        '-I',v,v/'test_sim911_lifecycle.c',v/'sim911.c','-pthread','-o',temp/'sim911'])
    run('retained-w1-sim911',[temp/'sim911'])
    if not a.sanitize:
        # Keep the already documented CPU signed-shift finding out of a scoped pass.
        run('native-selftests',['make','-B','test','TARGET='+os.path.relpath(temp/'native',P)],cwd=P)
    source=[P/'include/ti990_mux.h',P/'src/ti990_mux.c',P/'src/tms99000_mon.c',
            *[P/'tools'/n for n in ['ti990_mux.py','ti990_mux_protocol.py','ti990_mux_io.py',
                                  'ti990_mux_session.py','ti990_usb_mirror.py']]]
    source += [P/'src/main_rp2040.c',P/'src/ti990_memstat.c',
               *[P/'tests'/n for n in ['run_w2_mux.py','test_w2_mux.c','test_w2_monitor.c','test_w2_mux.py']]]
    report=dict(status='W2_SCOPED_HOST_VALIDATION_PASS',sanitize=a.sanitize,commands=results,
                source_sha256={str(x.relative_to(P)):hashlib.sha256(x.read_bytes()).hexdigest() for x in source},
                hardware_accessed=False,guest_booted=False,arm_build_performed=False,
                target_only_code_not_compiled=['src/main_rp2040.c','src/ti990_memstat.c:PICO_ON_DEVICE'],
                warning='Full-native sanitizer has the separately recorded CPU negative-shift finding; hardware/ARM acceptance is not claimed.')
    if a.log_dir:
        with (a.log_dir/'receipt.json').open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(report,indent=2))
