#!/usr/bin/env python3
"""Build real CPU/CRU baseline and regressions in /tmp; never boot a guest.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; see LP01-BASELINE.md.
"""
from pathlib import Path
import argparse, hashlib, json, os, shutil, subprocess, tempfile

P = Path(__file__).resolve().parent
FIXTURE = P.parents[1] / 'LP01 printer handoff checkpoint' / 'LPDSR-linked.bin'
EXPECTED = '58ebe41152999d1ac675c5b8d7efbbe7f9abffb41f6f0bf87654e84ba052b399'
SOURCES = 'sim990 simops simfops simeops simio simdsk simfpy simtape sim911 sim945 binloader screen ibmfloat'.split()

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture', type=Path, default=FIXTURE)
    ap.add_argument('--sanitize', action='store_true')
    ap.add_argument('--output-dir', type=Path, required=True, help='Evidence output only; existing files are never overwritten')
    args = ap.parse_args()
    fixture = args.fixture.resolve()
    data = fixture.read_bytes()
    if len(data) != 1086 or hashlib.sha256(data).hexdigest() != EXPECTED:
        raise SystemExit('BLOCKED: frozen LPDSR hash/length mismatch; no build performed')
    paths = [P/(s+'.c') for s in SOURCES] + [P/'simdef.h', P/'test_cru_tb.c', P/'test_lp01_baseline.c', Path(__file__).resolve()]
    before = {p.name: digest(p) for p in paths}
    variant = 'sanitized' if args.sanitize else 'normal'
    args.output_dir.mkdir(parents=True, exist_ok=True)
    trace_path = args.output_dir / f'LP01-baseline-{variant}-trace.jsonl'
    result_path = args.output_dir / f'LP01-baseline-{variant}-results.json'
    if trace_path.exists() or result_path.exists():
        raise SystemExit('Refusing to overwrite prior evidence; choose an unused output directory')
    flags = ['-DUNIX', '-DLINUX', '-DANSICRT', '-g', '-O0', '-I', str(P)]
    san = ['-fsanitize=address,undefined', '-fno-omit-frame-pointer'] if args.sanitize else []
    flags += san
    env = dict(os.environ)
    if args.sanitize:
        env['ASAN_OPTIONS'] = 'detect_leaks=1:halt_on_error=1'
        env['UBSAN_OPTIONS'] = 'halt_on_error=1:print_stacktrace=1'
    warnings = []
    def call(cmd):
        r = subprocess.run(cmd, text=True, capture_output=True, env=env)
        if r.returncode:
            raise RuntimeError(f'Command failed ({r.returncode}): {cmd}\n{r.stdout}\n{r.stderr}')
        if r.stderr:
            warnings.append(r.stderr)
        return r.stdout
    git = lambda *a: subprocess.check_output(['git', '-C', str(P), *a], text=True).strip()
    revision, status = git('rev-parse', 'HEAD'), git('status', '--short')
    diff = git('diff', '--')
    compiler = call(['gcc', '--version']).splitlines()[0]
    with tempfile.TemporaryDirectory(prefix='lp01-baseline-') as tmp:
        t = Path(tmp)
        frozen = t/'LPDSR-linked.bin'
        frozen.write_bytes(data)
        for s in SOURCES:
            extra = ['-Dmain=sim990_reference_main'] if s == 'sim990' else []
            call(['gcc', *flags, *extra, '-c', str(P/(s+'.c')), '-o', str(t/(s+'.o'))])
        objs = [str(t/(s+'.o')) for s in SOURCES if s != 'simio']
        outputs = {}
        for name in ['test_cru_tb', 'test_lp01_baseline']:
            call(['gcc', *flags, '-c', str(P/(name+'.c')), '-o', str(t/(name+'.o'))])
            call(['gcc', *san, *objs, str(t/(name+'.o')), '-pthread', '-o', str(t/name)])
            outputs[name] = call([str(t/name), *([str(frozen)] if name == 'test_lp01_baseline' else [])])
    rows = [json.loads(s) for s in outputs['test_lp01_baseline'].splitlines()]
    summary = rows[-1]
    if summary.get('kind') != 'summary' or summary['failures'] or not summary['baseline_reproduced']:
        raise RuntimeError('Missing/failed harness summary')
    after = {p.name: digest(p) for p in paths}
    if before != after or fixture.read_bytes() != data:
        raise RuntimeError('Source or fixture changed during test run')
    result = {
        'variant': variant, 'status': 'BASELINE_REPRODUCED_NOT_REPAIRED',
        'source_revision_before_commit': revision, 'working_tree_status_before_build': status,
        'tracked_diff_before_build': diff, 'compiler': compiler,
        'compile_flags': flags, 'sanitizer_options': {k: env[k] for k in ['ASAN_OPTIONS','UBSAN_OPTIONS'] if k in env},
        'fixture_sha256': EXPECTED, 'fixture_bytes': len(data),
        'source_sha256': before, 'inputs_unchanged': True,
        'harness_summary': summary, 'existing_regression_stdout': outputs['test_cru_tb'].strip(),
        'known_incompatibilities': [r for r in rows if r['kind']=='known_incompatibility'],
        'step_trace_rows': sum(r['kind']=='step' for r in rows),
        'compiler_warning_count': sum(w.count('warning:') for w in warnings),
        'compiler_stderr_sha256': hashlib.sha256(''.join(warnings).encode()).hexdigest(),
        'production_cpu_device_code_changed': False,
        'limitations': ['Post-gate snippets are explicit diagnostic entries, not successful ready-gate executions.',
            'stepprog does not schedule CPU IRQ delivery; LPINT entry is explicit, not interrupt integration.',
            'No candidate latch/strobe adapter, scheduler, DX10 services, disk boot, live alpha, or RP2040 test.']}
    with trace_path.open('x') as f:
        f.write(outputs['test_lp01_baseline'])
    with result_path.open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(f'{variant}: {summary["checks"]} baseline assertions, {summary["failures"]} failures; compatibility NOT accepted')
    print(outputs['test_cru_tb'].strip())
    print(f'{result["step_trace_rows"]} step records; {result["compiler_warning_count"]} compiler warnings; temporary build removed')

if __name__ == '__main__':
    main()
