#!/usr/bin/env python3
"""EXPERIMENTAL native MPF full-year trial; no bulk migration/live installer.

Only MPI edits disposable guest media. Native CPI/MPF generate private aliases
and listing files, verified after close. No historical payload or raw trace export.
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
import dx10_filmap_candidate as candidate
import dx10_packed_date_review as review

CASES = [(1976, 'JAN', 1), (1989, 'DEC', 13), (1999, 'DEC', 13),
         (2000, 'FEB', 29), (2026, 'JAN', 1), (2099, 'DEC', 13)]


def listing_bytes(image, name):
    """Bounded allocation reader for this native 768/80 compressed text shape.

    Returns encoded bytes, NOT decoded lines. Only contiguous date/name tokens
    are observed; no general compressed-text decoder or table parser is claimed.
    """
    fdr = image.root_file(name)
    if word(fdr, 18) != 768 or word(fdr, 20) != 80 or fdr[66:68] != b'\x01\x05':
        raise ValueError('Unsupported native listing allocation')
    extents = [(word(fdr, 22), word(fdr, 24))]
    ended = False
    for p in range(70, 134, 4):
        length, start = word(fdr, p), word(fdr, p + 2)
        if not length:
            ended = True
            if start: raise ValueError('Malformed listing extent')
        elif ended: raise ValueError('Noncontiguous listing extent table')
        else: extents.append((length, start))
    chunks, intervals = [], []
    for length, start in extents:
        lo, hi = 16 + start * image.adu, 16 + (start + length) * image.adu
        if not length or lo < 16 or hi > len(image.data) or any(lo < b and a < hi for a, b in intervals):
            raise ValueError('Invalid listing extent')
        intervals.append((lo, hi)); chunks.append(image.data[lo:hi])
    allocated = b''.join(chunks)
    full, partial = int.from_bytes(fdr[36:40], 'big'), word(fdr, 40)
    size = full * 768 + partial
    if partial >= 768 or not 0 < size <= min(len(allocated), 65536):
        raise ValueError('Listing EOF outside bounded allocation')
    return allocated[:size], fdr


def check_listing(image, name, copies, date=None):
    data, fdr = listing_bytes(image, name)
    if b'FILE MAP OF SYS300.S$PROGA' not in data or b'OVERLAYS:' not in data:
        raise ValueError(f'Missing MPF output sections in {name}: header={b"FILE MAP OF SYS300.S$PROGA" in data}, overlays={b"OVERLAYS:" in data}')
    if date is None:
        header = re.search(rb'TODAY IS [0-9]{2}:[0-9]{2}:[0-9]{2}', data)
        if not header or b'DAY,' in data[:150]: raise ValueError('Unexpected uninitialized-clock header')
    else:
        expected = f"{date.strftime('%A').upper()}, {date.strftime('%b').upper()} {date.day:02d}, {date.year}."
        if expected.encode() not in data: raise ValueError(f'Native MPF four-digit header mismatch in {name}: expected {expected}')
        header = expected.encode()
    dates = {}
    for item in copies:
        token = item['target_name'].encode()
        if data.count(token) != 1: raise ValueError('Missing/duplicate alias in MPF output')
        pos = data.index(token)
        # A single logical 80-column row fits inside this 96-byte encoded window.
        window = data[pos:pos + 96]
        expected = rf"(?<![0-9]) *{item['month']}/ *{item['day']}/{item['year']}(?![0-9])".encode()
        matched = re.search(expected, window)
        if not matched: raise ValueError(f"Native MPF installed year mismatch: {item['target_name']}")
        dates[item['target_name']] = matched.group().decode().strip()
    return {'listing': name, 'encoded_sha256': base.digest(data), 'encoded_bytes': len(data),
            'header': header.decode() if isinstance(header, bytes) else header.group().decode(),
            'verified_alias_dates': dates, 'creation': base.fdr_date(fdr, 0x3c),
            'update': base.fdr_date(fdr, 0x36)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['image', 'rom', 'evidence']: p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--base-port', type=int, default=26900)
    a = p.parse_args()
    if a.evidence.exists() or boot.PROJECT.parent.resolve() in a.evidence.resolve().parents:
        p.error('Evidence must be NEW and outside source project')
    if not 1024 <= a.base_port <= 65516: p.error('Invalid port')
    if boot.sha(a.image) != review.COMPRESSED_SHA or boot.sha(a.rom) != boot.ROM_SHA:
        p.error('Pinned image/ROM guard failed')
    result = {'success': False, 'scope': 'MPF current header and newly installed task dates only; not bulk normalization, all FILMAP paths or full primary acceptance',
              'input_sha256': boot.sha(a.image), 'phases': [], 'copies': [], 'listings': [], 'original_descriptors_normalized': False}
    s = None

    def checkpoint():
        a.evidence.parent.mkdir(parents=True, exist_ok=True)
        a.evidence.write_text(json.dumps(result, indent=2) + '\n')

    try:
        with tempfile.TemporaryDirectory(prefix='dx10-filmap-trial-') as tmp:
            work = Path(tmp); disk = work / 'working.dsk'
            with gzip.open(a.image, 'rb') as source: data = source.read(SIZE + 1)
            if len(data) != SIZE or base.digest(data) != review.IMAGE_SHA: raise ValueError('Original expanded image guard')
            disk.write_bytes(data); original = Image(disk, review.IMAGE_SHA)
            edits, expected, tasks = candidate.plan(original)
            inventory = review.inventory(expected)
            if any(x['kind'] == 'task' and 0xf0 <= x['id'] < 0xf0 + len(CASES) for x in inventory['segments']):
                raise ValueError('Private alias IDs occupied')
            reserved = {f'M76T{i}' for i in range(len(CASES))} | {'M76UN', 'M76RE'}
            count = word(original.sector(original.root), 0)
            if any(original.sector(original.root + i)[4:12].decode('ascii').strip() in reserved for i in range(1, count + 1)):
                raise ValueError('Private listing names occupied')
            result.update(native_edit_count=len(edits), expected_library_sha256=base.digest(expected), edits=edits)
            exe = work / 'sim990'
            build = subprocess.run(['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0', '-I', str(boot.VENDOR),
                                    *[str(boot.VENDOR / (n + '.c')) for n in boot.SOURCES], '-pthread', '-o', str(exe)], capture_output=True, text=True)
            result['build_returncode'] = build.returncode
            if build.returncode: raise RuntimeError('Reference build failed')
            result['legacy_warning_lines'] = len(build.stderr.splitlines())
            result['executable_sha256'] = boot.sha(exe)
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            result['source_sha256'] = {n: boot.sha(Path(__file__).with_name(n)) for n in
                                      ['run_dx10_filmap_candidate.py', 'dx10_filmap_candidate.py', 'filmap_year_candidate.asm',
                                       'dx10_epoch_candidate.py', 'dx10_date_candidate.py', 'dx10_image.py', 'run_media_boot.py']}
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
                        raise RuntimeError('MPI edit failed')
                    result['phases'][-1].setdefault('edits_verified', []).append({'task': edit['task'], 'address': edit['address'], 'inverse': inverse})
                    checkpoint()

                def map_file(name):
                    s.command('MPF', 'MAP PROGRAM FILE'); s.fields(['SYS300.S$PROGA', 'SYS300.' + name]); s.pump(5)

                try:
                    start(f'native {len(edits)}-edit application')
                    for edit in edits: modify(edit)
                    close()
                    if b''.join(closed().records()) != expected: raise RuntimeError('Exact closed candidate library mismatch')
                    result['phases'][-1]['exact_closed_library_target'] = True
                    start('fresh IPL; no-clock header; six native dates, copies and MPF files')
                    map_file('M76UN')
                    for index, (year, month, day) in enumerate(CASES):
                        date = datetime.datetime.strptime(f'{year}-{month}-{day}', '%Y-%b-%d')
                        name, ident = f'F76T{index}', 0xf0 + index
                        s.command('IDT', 'INITIALIZE DATE AND TIME'); s.fields([str(year), month, str(day), '12', '30'])
                        s.send(b'\x1b[20~', delay=.3); begin = len(s.raw); s.enter('SDT')
                        expected_sdt = f"{date.strftime('%A').upper()}, {month} {day:02d}, {year} ({date.timetuple().tm_yday})"
                        s.wait_raw(lambda z: expected_sdt.encode() in z, begin)
                        s.command('CPI', 'COPY PROGRAM IMAGE')
                        s.fields(['SYS300.S$PROGA', '', 'IDT', f'{name},>{ident:02X}', 'T', 'ADD'])
                        if 'COPY PROGRAM IMAGE TASK EXTENSION' not in s.term.text(): raise RuntimeError('Missing task extension form')
                        s.fields(['NO', 'NO']); s.pump(2); map_file(f'M76T{index}')
                        result['copies'].append({'target_name': name, 'target_id': ident, 'year': year, 'month': date.month,
                                                 'day': day, 'day_of_year': date.timetuple().tm_yday, 'native_sdt_verified': expected_sdt})
                        print('COPY/MAP:', year, month, day, flush=True); checkpoint()
                    close(); image = closed(); current = b''.join(image.records()); rows = review.inventory(current)['segments']
                    keys = {(x['kind'], x['id']) for x in inventory['segments']}
                    if {(x['kind'], x['id']) for x in rows} - keys != {('task', 0xf0 + i) for i in range(len(CASES))}:
                        raise RuntimeError('Unexpected private segment set')
                    if current[85 * 256:len(expected)] != expected[85 * 256:]: raise RuntimeError('Original payload changed by copying')
                    tables = {kind: dr for kind, dr, *_ in review.TABLES}
                    for row in inventory['segments']:
                        pos = tables[row['kind']] * 256 + row['id'] * 16
                        if current[pos:pos + 16] != expected[pos:pos + 16]: raise RuntimeError('Original full descriptor changed')
                    _, source_meta, _ = tasks['IDT']; pos = source_meta['first_record'] * 256
                    source_code = expected[pos:pos + source_meta['length']]
                    source_bitmap = expected[pos + source_meta['length']:pos + source_meta['length'] + (source_meta['length'] + 15) // 16]
                    result['listings'].append(check_listing(image, 'M76UN', []))
                    for index, item in enumerate(result['copies']):
                        code, meta = image.task(item['target_id']); packed = review.encode_date(item['year'], item['day_of_year'], 'revised-1976')
                        desired = bytearray.fromhex(source_meta['descriptor_hex']); desired[4:6] = meta['first_record'].to_bytes(2, 'big'); desired[6:8] = packed.to_bytes(2, 'big')
                        if code != source_code or base.relocation(image.records(), meta) != source_bitmap or bytes.fromhex(meta['descriptor_hex']) != desired:
                            raise RuntimeError('Complete copied code/bitmap/descriptor mismatch')
                        item.update(closed_date_word=f'{packed:04X}', full_copy_verified=True)
                        date = datetime.date(item['year'], item['month'], item['day'])
                        checked = check_listing(image, f'M76T{index}', result['copies'][:index + 1], date)
                        for field in ['creation', 'update']:
                            if checked[field]['year'] != item['year'] or checked[field]['day_of_year'] != item['day_of_year']:
                                raise RuntimeError('Native listing FDR date mismatch')
                        result['listings'].append(checked)
                    result['original_descriptors_payload_and_copied_bitmaps_verified'] = True; checkpoint()
                    start('fresh IPL; persistent six-date native MPF output')
                    s.command('IDT', 'INITIALIZE DATE AND TIME'); s.fields(['2026', 'JAN', '1', '12', '30']); map_file('M76RE')
                    close(); image = closed()
                    if b''.join(image.records()) != current: raise RuntimeError('Program library changed across MPF restart')
                    result['listings'].append(check_listing(image, 'M76RE', result['copies'], datetime.date(2026, 1, 1)))
                    for lib in ['S$IMAGES', 'S$SDS$']:
                        if base.digest(b''.join(image.records(lib))) != review.LIBRARIES[lib]: raise RuntimeError('Other library changed')
                    inverse = epoch.inverse_target(current, edits, tasks)
                    start('native code-only inverse; no later date/listing command')
                    for edit in reversed(edits): modify(edit, inverse=True)
                    close(); image = closed()
                    if b''.join(image.records()) != inverse: raise RuntimeError('Exact closed inverse library mismatch')
                    for name, (code, meta, bitmap) in tasks.items():
                        restored, rm = image.task(meta['task_id'], base.digest(code))
                        if base.relocation(image.records(), rm) != bitmap: raise RuntimeError('Original bitmap not restored')
                    result['phases'][-1]['exact_closed_code_inverse_and_four_original_images_bitmaps_restored'] = True
                    result['rollback_limit'] = 'CODE ONLY; six revised-date aliases and private listing files remain until clone disposal. Not original media restoration or migration rollback.'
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
