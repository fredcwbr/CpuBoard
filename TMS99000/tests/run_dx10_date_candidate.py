#!/usr/bin/env python3
"""EXPERIMENTAL cloud-only native IDT/TINFO candidate trial, not deployment.

Build/clone -> wrong-checksum control -> MPI -> closed whole-library readback ->
fresh software IPL/date probes -> native inverse -> exact original library.
No original media writes; no raw-image correction; no backup refresh. Other
utilities/locales/rollover/file operations are NOT accepted by this script.
Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import argparse
import datetime
import gzip
import json
import re
import subprocess
import tempfile
from pathlib import Path
import run_media_boot as boot
from dx10_image import Image, SIZE
import dx10_date_candidate as candidate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path, required=True)
    p.add_argument('--expect-sha256', required=True)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--base-port', type=int, default=25100)
    a = p.parse_args()
    image, rom, evidence = a.image.resolve(), a.rom.resolve(), a.evidence.resolve()
    if evidence.exists() or boot.PROJECT.parent.resolve() in evidence.parents:
        p.error('Evidence must be NEW and outside source project')
    if not 1024 <= a.base_port <= 65520:
        p.error('Invalid base port')
    before = boot.sha(image)
    if before != a.expect_sha256 or boot.sha(rom) != boot.ROM_SHA or rom.stat().st_size != 1024:
        p.error('Input hash/ROM guard failed; no clone or guest started')
    result = {'success': False, 'scope': 'Experimental IDT/TINFO candidate only; not whole-system acceptance',
              'input_sha256': before, 'rom_sha256': boot.ROM_SHA, 'stages': [], 'dates': [],
              'attribution': 'Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors; Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux'}
    s = None

    def checkpoint():
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(json.dumps(result, indent=2) + '\n')

    try:
        with tempfile.TemporaryDirectory(prefix='dx10-date-candidate-') as temp:
            work = Path(temp)
            disk = work / 'working.dsk'
            opener = gzip.open if image.suffix.lower() == '.gz' else open
            with opener(image, 'rb') as source, disk.open('xb') as dest:
                count = 0
                while chunk := source.read(1024 * 1024):
                    count += len(chunk)
                    if count > SIZE: raise ValueError('Expanded image exceeds pinned geometry')
                    dest.write(chunk)
            original = Image(disk, boot.sha(disk), 'SYS300')
            edits, expected, tasks = candidate.plan(original)
            result['expected_program_file_sha256'] = candidate.digest(expected)
            result['edits'] = edits
            result['task_targets'] = {}
            for name, (data, meta, bitmap) in tasks.items():
                start = meta['first_record'] * 256
                result['task_targets'][name] = {'original_image_sha256': candidate.digest(data),
                    'target_image_sha256': candidate.digest(expected[start:start + len(data)]),
                    'target_bitmap_sha256': candidate.digest(expected[start + len(data):start + len(data) + len(bitmap)]),
                    'unchanged_length': len(data), 'unchanged_descriptor': meta['descriptor_hex']}
            exe = work / 'sim990'
            command = ['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0', '-I', str(boot.VENDOR),
                       *[str(boot.VENDOR / (n + '.c')) for n in boot.SOURCES], '-pthread', '-o', str(exe)]
            build = subprocess.run(command, capture_output=True, text=True)
            result['build_returncode'] = build.returncode
            result['legacy_warning_lines'] = len(build.stderr.splitlines())
            if build.returncode: raise RuntimeError('Build failed: ' + build.stderr[-2000:])
            result['host_executable_sha256'] = boot.sha(exe)
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            result['source_sha256'] = {name: boot.sha(Path(__file__).with_name(name)) for name in
                                     ['run_dx10_date_candidate.py', 'dx10_date_candidate.py', 'tinfo_year_candidate.asm', 'dx10_image.py', 'run_media_boot.py']}
            with (work / 'private-trace.jsonl').open('w') as trace:
                def start(phase):
                    nonlocal s
                    index = len(result['stages'])
                    s = boot.Session(exe, rom, work, 0, a.base_port + index * 4, trace)
                    s.send(b'b d0\n', monitor=True, delay=.4)
                    s.wait_raw(lambda b: b'DX10 "D300 ' in b and b'SYSTEM IPL' in b)
                    s.send(b'\x1b[21~', delay=.2); s.send(b'!', delay=.4)
                    offset = len(s.raw)
                    s.command('SVS', 'SHOW VOLUME STATUS'); s.fields(['SYS300', '', 'ST01', 'NO'])
                    markers = [b'VOLUME NAME: SYS300', b'DEVICE NAME: DS01', b'TILINE ADDRESS :     F800']
                    s.wait_raw(lambda b: all(m in b for m in markers), offset)
                    result['stages'].append({'phase': phase, 'native_identity_verified': True})
                    print('PHASE:', phase, flush=True)
                    checkpoint()

                def close():
                    nonlocal s
                    if s is not None:
                        try: s.close()
                        finally:
                            if s.process.poll() is None:
                                s.process.terminate(); s.process.wait(timeout=4)
                            s = None

                def closed_bytes():
                    if s is not None: raise RuntimeError('Refusing open-medium inspection')
                    return b''.join(Image(disk, boot.sha(disk), 'SYS300').records())

                def modify(edit, inverse=False, wrong_checksum=False):
                    offset = len(s.raw)
                    s.command('MPI', 'MODIFY PROGRAM IMAGE')
                    s.fields(candidate.mpi_fields(edit, inverse, wrong_checksum))
                    marker = b'CHECKSUM ERROR' if wrong_checksum else b'NEW IMAGE:'
                    raw = s.wait_raw(lambda b: marker in b or b'VERIFICATION ERROR' in b, offset)
                    if marker not in raw: raise RuntimeError('Native MPI verification failed')
                    if not wrong_checksum and (b'VERIFICATION ERROR' in raw or b'CHECKSUM ERROR' in raw):
                        raise RuntimeError('Native MPI reported an error')
                    result['stages'][-1].setdefault('native_edits_verified', []).append(
                        {'task': edit['task'], 'address': edit['address'], 'inverse': inverse, 'marker': marker.decode()})
                    checkpoint()

                try:
                    start('wrong-checksum negative control')
                    modify(edits[-1], wrong_checksum=True)
                    close()
                    if candidate.digest(closed_bytes()) != candidate.PROGA_SHA: raise RuntimeError('Checksum control changed library')
                    result['stages'][-1]['closed_library_unchanged'] = True
                    start('native candidate application')
                    for edit in edits: modify(edit)
                    close()
                    if closed_bytes() != expected: raise RuntimeError('Closed library differs from exact planned bytes/relocation')
                    result['stages'][-1]['closed_exact_image_and_relocation_match'] = True
                    start('fresh software IPL and date probes')
                    cases = [(1989, 'DEC', 13), (1999, 'DEC', 13), (2000, 'DEC', 13), (2026, 'DEC', 13),
                             (2099, 'DEC', 13), (2000, 'FEB', 29), (2026, 'JAN', 1)]
                    for year, month, day in cases:
                        date = datetime.datetime.strptime(f'{year}-{month}-{day}', '%Y-%b-%d')
                        s.command('IDT', 'INITIALIZE DATE AND TIME')
                        s.fields([str(year), month, str(day), '12', '30'])
                        s.send(b'\x1b[20~', delay=.3)
                        offset = len(s.raw)
                        s.enter('SDT'); s.pump(.5)
                        expected_text = f"{date.strftime('%A').upper()}, {month} {day:02d}, {year} ({date.timetuple().tm_yday})"
                        raw = s.wait_raw(lambda b: expected_text.encode() in b, offset)
                        result['dates'].append({'input': [year, month, day], 'native_display_verified': expected_text})
                        print('DATE:', expected_text, flush=True)
                        checkpoint()
                    s.command('IDT', 'INITIALIZE DATE AND TIME')
                    try:
                        s.fields(['2100', 'JAN', '1', '12', '30'])
                    except RuntimeError as error:
                        if 'PARAMETER OUT OF RANGE' not in str(error): raise
                    if 'PARAMETER OUT OF RANGE' not in s.term.text(): raise RuntimeError('2100 not rejected')
                    result['year_2100_rejected'] = True
                    close()
                    if closed_bytes() != expected: raise RuntimeError('Behavior trial changed program library')
                    start('native inverse rollback')
                    # Hash guard immediately precedes this private, non-shared session.
                    for edit in reversed(edits): modify(edit, inverse=True)
                    close()
                    if candidate.digest(closed_bytes()) != candidate.PROGA_SHA: raise RuntimeError('Rollback failed exact library guard')
                    result['stages'][-1]['closed_original_library_and_relocation_restored'] = True
                    result['success'] = True
                except Exception:
                    if s is not None: result['failure_screen'] = s.term.text()
                    raise
                finally:
                    close()
    except Exception as error:
        result['error'] = str(error)
    finally:
        result['input_sha256_after'] = boot.sha(image)
        if result['input_sha256_after'] != before: result.update(success=False, error='Original input changed')
        evidence.parent.mkdir(parents=True, exist_ok=True)
        evidence.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'success': result['success'], 'error': result.get('error'), 'completed_dates': len(result['dates'])}))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
