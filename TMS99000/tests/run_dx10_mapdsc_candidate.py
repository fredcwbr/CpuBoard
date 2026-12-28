#!/usr/bin/env python3
"""EXPERIMENTAL native MD/FDR full-year trial on an isolated disposable clone.

Native MPI only; no packed-date migration, live deployment or media export.
Native MPF writes ordinary fixture files; MD short/long listing files are
observed after close, including asymmetric creation/update across centuries.
Frederico Carlos Wilhelms; TI / Dave Pitts / original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import datetime
import gzip
import json
from pathlib import Path
import re
import subprocess
import tempfile
import run_media_boot as boot
from dx10_image import Image, SIZE, word
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
import dx10_mapdsc_candidate as candidate
import dx10_packed_date_review as review
from run_dx10_filmap_candidate import listing_bytes

CASES = [(1976, 'JAN', 1), (1989, 'DEC', 13), (1999, 'DEC', 13),
         (2000, 'FEB', 29), (2026, 'JAN', 1), (2099, 'DEC', 13)]
DATE_TIME = re.compile(rb'(?<![0-9]) *([0-9]{1,2})/ *([0-9]{1,2})/([0-9]{4})(?![0-9])')
TIME = re.compile(rb'(?<![0-9]) *([0-9]{1,2}): *([0-9]{1,2}): *([0-9]{1,2})(?![0-9])')


def observe_stamp(data):
    matched = DATE_TIME.search(data)
    if not matched: raise ValueError('Missing four-digit date field')
    month, day, year = map(int, matched.groups())
    date = datetime.date(year, month, day)
    time = TIME.search(data, matched.end(), min(len(data), matched.end() + 32))
    if not time: raise ValueError('Missing associated FDR time field')
    hour, minute, second = map(int, time.groups())
    if not (hour < 24 and minute < 60 and second < 60): raise ValueError('Invalid observed FDR time')
    return {'year': year, 'day_of_year': date.timetuple().tm_yday,
            'seconds': hour * 3600 + minute * 60 + second}


def check_md(image, listing, target, expected, header_date, long_form):
    data, _ = listing_bytes(image, listing)
    if ('DISK MAP OF SYS300.' + target).encode() not in data or b'LAST UPDATE' not in data:
        raise ValueError('Missing native MD output sections')
    header = f"{header_date.strftime('%A').upper()}, {header_date.strftime('%b').upper()} {header_date.day:02d}, {header_date.year}."
    if header.encode() not in data: raise ValueError('Native MD current-header mismatch')
    token = target.encode()
    if data.count(token) != 2: raise ValueError('Expected one MD pathname and one target row')
    pos = data.rindex(token)
    updated = observe_stamp(data[pos:pos + 96])
    if updated != expected['update']: raise ValueError(f'Native MD update field mismatch in {listing}')
    created = None
    if long_form:
        if data.count(b'CREATED ') != 1 or b'ALLOC: PRI=' not in data:
            raise ValueError('Missing complete long-form MD creation section')
        pos = data.index(b'CREATED ')
        created = observe_stamp(data[pos:pos + 64])
        if created != expected['creation']: raise ValueError(f'Native MD creation field mismatch in {listing}')
    elif b'CREATED ' in data: raise ValueError('Short-form map unexpectedly has long-form fields')
    return {'listing': listing, 'target': target, 'long_form': long_form, 'header': header,
            'observed_update': updated, 'observed_creation': created,
            'encoded_sha256': base.digest(data), 'encoded_bytes': len(data)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ['image', 'rom', 'evidence']: p.add_argument('--' + key, type=Path, required=True)
    p.add_argument('--base-port', type=int, default=27300)
    a = p.parse_args()
    if a.evidence.exists() or boot.PROJECT.parent.resolve() in a.evidence.resolve().parents:
        p.error('Evidence must be NEW and outside source project')
    if not 1024 <= a.base_port <= 65516: p.error('Invalid port')
    if boot.sha(a.image) != review.COMPRESSED_SHA or boot.sha(a.rom) != boot.ROM_SHA:
        p.error('Pinned original image/ROM guard failed')
    result = {'success': False, 'scope': 'Native MD short/long FDR formatting and bounded file rewrite; not packed-date migration/full primary acceptance',
              'input_sha256': boot.sha(a.image), 'phases': [], 'fixtures': [], 'maps': [], 'original_descriptors_normalized': False,
              'field_semantics': {'update': '>36', 'creation': '>3C'}, 'command_target': 'S$PROC.MD bids task>22 MAPDSC, not FILMAP>38'}
    s = None

    def checkpoint():
        a.evidence.parent.mkdir(parents=True, exist_ok=True)
        a.evidence.write_text(json.dumps(result, indent=2) + '\n')

    try:
        with tempfile.TemporaryDirectory(prefix='dx10-mapdsc-trial-') as tmp:
            work = Path(tmp); disk = work / 'working.dsk'
            with gzip.open(a.image, 'rb') as source: data = source.read(SIZE + 1)
            if len(data) != SIZE or base.digest(data) != review.IMAGE_SHA: raise ValueError('Expanded original guard')
            disk.write_bytes(data); original = Image(disk, review.IMAGE_SHA)
            original_library = b''.join(original.records())
            edits, expected_library, tasks = candidate.plan(original)
            reserved = {f'{p}07T{i}' for p in ['F', 'S', 'L'] for i in range(len(CASES))} | {'D07UN', 'R07OLD', 'U07S', 'U07L'}
            count = word(original.sector(original.root), 0)
            if any(original.sector(original.root + i)[4:12].decode('ascii').strip() in reserved for i in range(1, count + 1)):
                raise ValueError('Private root names occupied')
            result.update(native_edit_count=len(edits), expected_library_sha256=base.digest(expected_library), edits=edits)
            exe = work / 'sim990'
            build = subprocess.run(['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0', '-I', str(boot.VENDOR),
                                    *[str(boot.VENDOR / (n + '.c')) for n in boot.SOURCES], '-pthread', '-o', str(exe)], capture_output=True, text=True)
            result.update(build_returncode=build.returncode, legacy_warning_lines=len(build.stderr.splitlines()))
            if build.returncode: raise RuntimeError('Reference host build failed')
            result['executable_sha256'] = boot.sha(exe)
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            result['source_sha256'] = {n: boot.sha(Path(__file__).with_name(n)) for n in
                                      ['run_dx10_mapdsc_candidate.py', 'dx10_mapdsc_candidate.py', 'mapdsc_year_candidate.asm',
                                       'run_dx10_filmap_candidate.py', 'dx10_filmap_candidate.py', 'dx10_epoch_candidate.py',
                                       'dx10_date_candidate.py', 'dx10_image.py', 'run_media_boot.py']}
            with (work / 'private-trace.jsonl').open('w') as trace:
                def close():
                    nonlocal s
                    if s is not None:
                        try: s.close()
                        finally:
                            if s.process.poll() is None: s.process.terminate(); s.process.wait(timeout=4)
                            s = None

                def closed():
                    if s is not None: raise RuntimeError('Refuse open-media inspection')
                    return Image(disk, boot.sha(disk))

                def start(phase):
                    nonlocal s
                    s = boot.Session(exe, a.rom.resolve(), work, 0, a.base_port + 4 * len(result['phases']), trace)
                    s.send(b'b d0\n', monitor=True, delay=.4)
                    s.wait_raw(lambda z: b'SYSTEM IPL' in z and b'DX10 "D300 ' in z)
                    s.send(b'\x1b[21~', delay=.2); s.send(b'!', delay=.4)
                    begin = len(s.raw); s.command('SVS', 'SHOW VOLUME STATUS'); s.fields(['SYS300', '', 'ST01', 'NO'])
                    s.wait_raw(lambda z: all(t in z for t in [b'VOLUME NAME: SYS300', b'DEVICE NAME: DS01', b'TILINE ADDRESS :     F800']), begin)
                    result['phases'].append({'phase': phase, 'native_identity_verified': True})
                    print('PHASE:', phase, flush=True); checkpoint()

                def modify(edit, inverse=False):
                    begin = len(s.raw); s.command('MPI', 'MODIFY PROGRAM IMAGE'); s.fields(base.mpi_fields(edit, inverse=inverse))
                    raw = s.wait_raw(lambda z: any(t in z for t in [b'NEW IMAGE:', b'VERIFICATION ERROR', b'CHECKSUM ERROR']), begin)
                    if b'NEW IMAGE:' not in raw or b'VERIFICATION ERROR' in raw or b'CHECKSUM ERROR' in raw:
                        raise RuntimeError('Native MPI edit failed')
                    result['phases'][-1].setdefault('edits_verified', []).append({'task': edit['task'], 'address': edit['address'], 'inverse': inverse}); checkpoint()

                def initialize(year, month, day):
                    s.command('IDT', 'INITIALIZE DATE AND TIME'); s.fields([str(year), month, str(day), '20', '30'])
                    s.send(b'\x1b[20~', delay=.3); begin = len(s.raw); s.enter('SDT')
                    d = datetime.datetime.strptime(f'{year}-{month}-{day}', '%Y-%b-%d')
                    text = f"{d.strftime('%A').upper()}, {month} {day:02d}, {year} ({d.timetuple().tm_yday})"
                    s.wait_raw(lambda z: text.encode() in z, begin)
                    return d.date()

                def write_fixture(name):
                    s.command('MPF', 'MAP PROGRAM FILE'); s.fields(['SYS300.S$PROGA', 'SYS300.' + name]); s.pump(5)

                def map_file(target, listing, long_form):
                    s.command('MD', 'MAP DISK'); s.fields(['SYS300.' + target, 'SYS300.' + listing,
                                                         'NO' if long_form else 'YES', 'YES', 'NO', 'F']); s.pump(5)

                try:
                    start('native24-edit integrated application')
                    for edit in edits: modify(edit)
                    close()
                    if b''.join(closed().records()) != expected_library: raise RuntimeError('Exact closed library target mismatch')
                    result['phases'][-1]['exact_closed_library_target'] = True
                    start('fresh IPL; native MD no-clock header and six create/short/long cases')
                    map_file('S$PROGA', 'D07UN', False)
                    for index, (year, month, day) in enumerate(CASES):
                        date = initialize(year, month, day); name = f'F07T{index}'
                        write_fixture(name); map_file(name, f'S07T{index}', False); map_file(name, f'L07T{index}', True)
                        result['fixtures'].append({'name': name, 'year': year, 'month': date.month, 'day': day, 'day_of_year': date.timetuple().tm_yday})
                        print('CREATE/MD SHORT/LONG:', date, flush=True); checkpoint()
                    close(); image = closed()
                    if b''.join(image.records()) != expected_library: raise RuntimeError('Library changed by ordinary-file operations')
                    data, _ = listing_bytes(image, 'D07UN')
                    if not re.search(rb'TODAY IS [0-9]{2}:[0-9]{2}:[0-9]{2}', data) or b'DAY,' in data[:150]:
                        raise RuntimeError('MD uninitialized-clock header mismatch')
                    result['no_clock_header_verified'] = True
                    snapshots = {}
                    for index, item in enumerate(result['fixtures']):
                        fdr = image.root_file(item['name']); stamps = candidate.fdr_dates(fdr)
                        for stamp in stamps.values():
                            if stamp['year'] != item['year'] or stamp['day_of_year'] != item['day_of_year'] or not 65536 <= stamp['seconds'] < 86400:
                                raise RuntimeError('Native full-year/high-seconds-bit FDR mismatch')
                        item.update(stamps, encoded_sha256=base.digest(listing_bytes(image, item['name'])[0]))
                        date = datetime.date(item['year'], item['month'], item['day'])
                        result['maps'].append(check_md(image, f'S07T{index}', item['name'], stamps, date, False))
                        result['maps'].append(check_md(image, f'L07T{index}', item['name'], stamps, date, True))
                        snapshots[item['name']] = (fdr, item['encoded_sha256'])
                    result['all_six_closed_create_short_long_and_high_time_bit_verified'] = True; checkpoint()
                    start('fresh IPL; persistent1976 reread then2099 native rewrite and asymmetric MD')
                    date = initialize(2099, 'DEC', 13)
                    map_file('F07T0', 'R07OLD', True)
                    write_fixture('F07T0'); map_file('F07T0', 'U07S', False); map_file('F07T0', 'U07L', True)
                    close(); image = closed()
                    if b''.join(image.records()) != expected_library: raise RuntimeError('Library changed across restart/rewrite')
                    first = result['fixtures'][0]
                    old_stamps = {field: first[field] for field in ['creation', 'update']}
                    result['maps'].append(check_md(image, 'R07OLD', 'F07T0', old_stamps, date, True))
                    new_stamps = candidate.fdr_dates(image.root_file('F07T0'))
                    if new_stamps['creation'] != old_stamps['creation'] or new_stamps['update']['year'] != 2099 or new_stamps['update']['day_of_year'] != 347 or not 65536 <= new_stamps['update']['seconds'] < 86400:
                        raise RuntimeError('Asymmetric native rewrite did not preserve creation/update semantics')
                    rewritten = listing_bytes(image, 'F07T0')[0]
                    if base.digest(rewritten) == first['encoded_sha256']: raise RuntimeError('Native rewrite did not change payload')
                    result['maps'].append(check_md(image, 'U07S', 'F07T0', new_stamps, date, False))
                    result['maps'].append(check_md(image, 'U07L', 'F07T0', new_stamps, date, True))
                    for name, (fdr, sha) in snapshots.items():
                        if name != 'F07T0' and (image.root_file(name) != fdr or base.digest(listing_bytes(image, name)[0]) != sha):
                            raise RuntimeError('Unrelated fixture changed across rewrite')
                    result['cross_century_rewrite'] = {'before': old_stamps, 'after': new_stamps, 'creation_preserved': True,
                                                       'payload_changed': True, 'other_five_fixture_fdrs_and_payloads_unchanged': True}
                    for lib in ['S$IMAGES', 'S$SDS$']:
                        if base.digest(b''.join(image.records(lib))) != review.LIBRARIES[lib]: raise RuntimeError('Other library changed')
                    if epoch.inverse_target(expected_library, edits, tasks) != original_library: raise RuntimeError('In-memory original inverse mismatch')
                    start('native24-edit inverse; no later date/listing command')
                    for edit in reversed(edits): modify(edit, inverse=True)
                    close(); image = closed()
                    if b''.join(image.records()) != original_library: raise RuntimeError('Original whole-library stream not restored')
                    for name, (code, meta, bitmap) in tasks.items():
                        restored, rm = image.task(meta['task_id'], base.digest(code))
                        if base.relocation(image.records(), rm) != bitmap: raise RuntimeError('Original image bitmap not restored')
                    for lib in ['S$IMAGES', 'S$SDS$']:
                        if base.digest(b''.join(image.records(lib))) != review.LIBRARIES[lib]: raise RuntimeError('Other library changed during inverse')
                    result['phases'][-1]['exact_three_original_libraries_and_five_task_images_bitmaps_restored'] = True
                    result['rollback_limit'] = 'Code-only experiment without copied program aliases: original program-library stream restored exactly.22 private ordinary/listing files and allocation metadata remain until clone disposal; not original media restoration or migration rollback.'
                    result['success'] = True
                finally: close()
            result['private_trace_sha256'] = boot.sha(work / 'private-trace.jsonl')
    except Exception as error:
        result.update(error_type=type(error).__name__, error_summary=str(error).splitlines()[0][:240])
    finally:
        result['input_sha256_after'] = boot.sha(a.image)
        if result['input_sha256_after'] != result['input_sha256']: result.update(success=False, error_summary='Original input changed')
        checkpoint()
    print(json.dumps({'success': result['success'], 'error': result.get('error_summary')}), flush=True)
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
