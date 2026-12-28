#!/usr/bin/env python3
"""Build/test numbered LP attachments in temporary directories; never boot.
Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
sys.dont_write_bytecode = True
P = Path(__file__).resolve().parent
SOURCES = 'sim990 simops simfops simeops simio simdsk simfpy simtape sim911 sim945 binloader screen ibmfloat'.split()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sanitize', action='store_true')
    parser.add_argument('--driver', type=Path, help='Optional frozen 1086-byte LPDSR fixture for additional existing CPU/IRQ regressions')
    args = parser.parse_args()
    driver = args.driver.resolve() if args.driver else None
    if driver and hashlib.sha256(driver.read_bytes()).hexdigest() != '58ebe41152999d1ac675c5b8d7efbbe7f9abffb41f6f0bf87654e84ba052b399':
        raise SystemExit('Frozen driver fixture identity mismatch')
    fixture = P / 'lp01-fixtures/LP01-live-buffer.bin'
    if hashlib.sha256(fixture.read_bytes()).hexdigest() != '4d4162c856dd701a4c6e20ef2493fa2d6c607c1fc29b314b7ce2796b4b03a433':
        raise SystemExit('Visibility fixture identity mismatch')
    inputs = [*P.glob('*.c'), *P.glob('*.h'), Path(__file__), fixture, *([driver] if driver else [])]
    before = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}
    san = ['-fsanitize=address,undefined', '-fno-omit-frame-pointer'] if args.sanitize else []
    env = dict(os.environ)
    if args.sanitize:
        env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1', UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    warnings = []
    def call(cmd, cwd=None):
        result = subprocess.run(cmd, text=True, capture_output=True, env=env, cwd=cwd)
        if result.returncode:
            raise RuntimeError(f'Exit {result.returncode}: {cmd}\n{result.stderr}\n{result.stdout[-4000:]}')
        warnings.append(result.stderr)
        return result.stdout
    matrix = {}
    with tempfile.TemporaryDirectory(prefix='lpa-') as tmp:
        for candidate in (False, True):
            mode = 'candidate' if candidate else 'default'
            build = Path(tmp) / mode
            build.mkdir()
            flags = ['-DUNIX', '-DLINUX', '-DANSICRT', '-g', '-O0', '-I', str(P), *san]
            if candidate:
                flags.append('-DSIM990_LP01_CANDIDATE')
            for name in SOURCES:
                extra = ['-Dmain=sim990_reference_main'] if name == 'sim990' else []
                call(['gcc', *flags, *extra, '-c', str(P / (name + '.c')), '-o', str(build / (name + '.o'))])
            objs = [str(build / (name + '.o')) for name in SOURCES if name != 'simio']
            tests = [('test_multi_lp_attach', [str(build)]),
                     ('test_monitor_capacity', []),
                     ('test_cru_tb', []),
                     ('test_lp01_visibility', [str(build), str(fixture)])]
            if driver:
                tests.append(('test_lp01_candidate' if candidate else 'test_lp01_baseline', [str(driver)]))
            matrix[mode] = {}
            for name, extra in tests:
                call(['gcc', *flags, '-c', str(P / (name + '.c')), '-o', str(build / (name + '.o'))])
                test_objs = ([str(build / (n + '.o')) for n in SOURCES if n != 'sim990']
                             if name == 'test_monitor_capacity' else objs)
                call(['gcc', *san, *test_objs, str(build / (name + '.o')), '-pthread', '-o', str(build / name)])
                output = call([str(build / name), *extra], cwd=build)
                last = output.splitlines()[-1]
                try:
                    summary = json.loads(last)
                    if summary.get('failures', 0):
                        raise RuntimeError(f'{name}: nonzero failures')
                except json.JSONDecodeError:
                    summary = last
                matrix[mode][name] = summary
            call(['gcc', *flags, '-c', str(P / 'sim990.c'), '-o', str(build / 'full-main.o')])
            full = [str(build / (name + '.o')) for name in SOURCES if name != 'sim990']
            call(['gcc', *san, str(build / 'full-main.o'), *full, '-pthread', '-o', str(build / 'sim990-linked-not-launched')])
            matrix[mode]['full_binary_linked_not_launched'] = True
    after = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}
    if before != after:
        raise RuntimeError('Source or fixture changed during test')
    print(json.dumps({'status': 'HOST_ATTACH_TESTED_NOT_DEPLOYED', 'sanitize': args.sanitize,
                      'matrix': matrix, 'inputs_unchanged': True,
                      'compiler_warning_count': sum(w.count('warning:') for w in warnings),
                      'guest_booted': False, 'services_started': False,
                      'core1_slip_implemented': False, 'native_shared_irq_acceptance': False}, indent=2))

if __name__ == '__main__':
    main()
