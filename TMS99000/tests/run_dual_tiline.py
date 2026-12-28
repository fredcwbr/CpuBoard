#!/usr/bin/env python3
"""Build/test both production controller paths using disposable synthetic media.
Academia Co-scientist / GPT-6.1 Sol. No TI images are needed or distributed.
"""
from pathlib import Path
import argparse
import os
import subprocess
import tempfile

P = Path(__file__).resolve().parents[1]
V = P / 'software/ti990_os/sim990'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--sanitize', action='store_true')
parser.add_argument('--controllers-only', action='store_true',
                    help='Skip original native CPU self-tests; retain dual-controller and reference CRU tests')
a = parser.parse_args()
flags = ['-g', '-O1']
if a.sanitize:
    flags += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-fno-pie', '-no-pie']
env = dict(os.environ)
env.setdefault('ASAN_OPTIONS', 'detect_leaks=1:abort_on_error=1')
env['UBSAN_OPTIONS'] = 'halt_on_error=1:print_stacktrace=1'

def run(cmd, cwd=None):
    subprocess.run([str(x) for x in cmd], cwd=cwd, env=env, check=True)

with tempfile.TemporaryDirectory(prefix='dual-tiline-') as directory:
    t = Path(directory)
    native = ['gcc', '-std=c99', '-Wall', '-Wextra', '-Werror', *flags, '-I', P/'include']
    run([*native, P/'tests/test_dual_tiline.c',
         *[P/'src'/n for n in ['ti990_ds10.c', 'ti990_mmu.c', 'ti990_exfat.c', 'tms99000.c', 'ti990_rgb.c']],
         '-o', t/'native'])
    run([t/'native'])
    source_names = ['tms99000', 'tms99000_uart', 'tms99000_mon', 'ti990_mmu',
                    'ti990_ds10', 'ti990_exfat', 'ti990_pager', 'ti990_mux',
                    'ti990_rtc', 'ti990_ds1307', 'ti990_rgb', 'main_host']
    run([*native, *[P/'src'/(n+'.c') for n in source_names], '-o', t/'original-selftests'])
    if not a.controllers_only:
        run([t/'original-selftests'])
    reference = ['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', *flags, '-I', V]
    objects = []
    for n in ['sim990', 'simops', 'simfops', 'simeops', 'simio', 'simdsk', 'simfpy',
              'simtape', 'sim911', 'sim945', 'binloader', 'screen', 'ibmfloat']:
        extra = ['-Dmain=sim990_reference_main'] if n == 'sim990' else []
        run([*reference, *extra, '-c', V/(n+'.c'), '-o', t/(n+'.o')])
        if n != 'simio':
            objects.append(t/(n+'.o'))
    for test in ['test_dual_tiline', 'test_cru_tb', 'test_irq_concurrency']:
        run([*reference, V/(test+'.c'), *objects, '-pthread', '-o', t/test])
        run([t/test], cwd=t)
print('PASS: native dual-controller, reference dual-controller, CRU, and IRQ concurrency regressions.'
      + (' Original native CPU self-tests explicitly skipped.' if a.controllers_only
         else ' Original native CPU self-tests also passed.')
      + (' ASan/UBSan enabled, halt on first finding.' if a.sanitize else ' Normal build.'))
