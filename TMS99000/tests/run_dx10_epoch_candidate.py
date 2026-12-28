#!/usr/bin/env python3
"""EXPERIMENTAL native 1976 writer/readback trial, not bulk migration.

Ten MPI edits on a pinned private clone; exact closed target; fresh IPL;
CPI aliases under initialized dates; code-only inverse and exact closed check.
No tag allocation, original descriptor normalization, media export or live use.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import datetime
import gzip
import json
from pathlib import Path
import subprocess
import tempfile
import run_media_boot as boot
from dx10_image import Image, SIZE, word
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
import dx10_packed_date_review as review

CASES = [(1976, 'JAN', 1), (1989, 'DEC', 13), (2000, 'FEB', 29),
         (2026, 'JAN', 1), (2099, 'DEC', 13)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path, required=True)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--base-port', type=int, default=26400)
    a = p.parse_args()
    if a.evidence.exists() or boot.PROJECT.parent.resolve() in a.evidence.resolve().parents:
        p.error('Evidence must be NEW and outside source project')
    if not 1024 <= a.base_port <= 65520:
        p.error('Invalid port')
    if boot.sha(a.image) != review.COMPRESSED_SHA or boot.sha(a.rom) != boot.ROM_SHA or a.rom.stat().st_size != 1024:
        p.error('Pinned image/ROM guard failed')
    result = {'success': False, 'scope': 'Experimental initialized-clock 1976 encoder and decoder operand readback; NOT bulk migration/format compatibility/full FILMAP display acceptance',
              'input_sha256': review.COMPRESSED_SHA, 'rom_sha256': boot.ROM_SHA,
              'phases': [], 'copies': [], 'original_descriptors_normalized': False}
    s = None

    def checkpoint():
        a.evidence.parent.mkdir(parents=True, exist_ok=True)
        a.evidence.write_text(json.dumps(result, indent=2) + '\n')

    try:
        with tempfile.TemporaryDirectory(prefix='dx10-epoch-trial-') as temp:
            work = Path(temp)
            with gzip.open(a.image, 'rb') as source:
                data = source.read(SIZE + 1)
            if len(data) != SIZE or review.digest(data) != review.IMAGE_SHA:
                raise ValueError('Expanded original hash/size mismatch')
            disk = work / 'working.dsk'
            disk.write_bytes(data)
            original = Image(disk, review.IMAGE_SHA)
            original_records = original.records()
            original_bytes = b''.join(original_records)
            edits, expected, tasks = epoch.plan(original)
            expected_inventory = review.inventory(expected)
            for ident in range(0xf0, 0xf0 + len(CASES)):
                if any(r['kind'] == 'task' and r['id'] == ident for r in expected_inventory['segments']):
                    raise ValueError('Private alias ID already occupied')
            result['edits'] = edits
            result['expected_library_sha256'] = review.digest(expected)
            exe = work / 'sim990'
            command = ['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0', '-I', str(boot.VENDOR),
                       *[str(boot.VENDOR / (n + '.c')) for n in boot.SOURCES], '-pthread', '-o', str(exe)]
            build = subprocess.run(command, capture_output=True, text=True)
            result['build_returncode'] = build.returncode
            result['legacy_warning_lines'] = len(build.stderr.splitlines())
            if build.returncode:
                raise RuntimeError('Fresh reference build failed')
            result['executable_sha256'] = boot.sha(exe)
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            result['source_sha256'] = {n: boot.sha(Path(__file__).with_name(n)) for n in
                                     ['run_dx10_epoch_candidate.py', 'dx10_epoch_candidate.py', 'dx10_date_candidate.py',
                                      'dx10_packed_date_review.py', 'dx10_image.py', 'run_media_boot.py']}
            with (work / 'private-trace.jsonl').open('w') as trace:
                def start(phase):
                    nonlocal s
                    port = a.base_port + 4 * len(result['phases'])
                    s = boot.Session(exe, a.rom.resolve(), work, 0, port, trace)
                    s.send(b'b d0\n', monitor=True, delay=.4)
                    s.wait_raw(lambda b: b'DX10 "D300 ' in b and b'SYSTEM IPL' in b)
                    s.send(b'\x1b[21~', delay=.2); s.send(b'!', delay=.4)
                    offset = len(s.raw)
                    s.command('SVS', 'SHOW VOLUME STATUS'); s.fields(['SYS300', '', 'ST01', 'NO'])
                    identity = [b'VOLUME NAME: SYS300', b'DEVICE NAME: DS01', b'TILINE ADDRESS :     F800']
                    s.wait_raw(lambda b: all(t in b for t in identity), offset)
                    result['phases'].append({'phase': phase, 'native_identity_verified': True})
                    print('PHASE:', phase, flush=True); checkpoint()

                def close():
                    nonlocal s
                    if s is not None:
                        try: s.close()
                        finally:
                            if s.process.poll() is None:
                                s.process.terminate(); s.process.wait(timeout=4)
                            s = None

                def closed():
                    if s is not None: raise RuntimeError('Refuse open-media inspection')
                    return Image(disk, boot.sha(disk))

                def modify(edit, inverse=False):
                    offset = len(s.raw)
                    s.command('MPI', 'MODIFY PROGRAM IMAGE')
                    s.fields(base.mpi_fields(edit, inverse=inverse))
                    raw = s.wait_raw(lambda b: b'NEW IMAGE:' in b or b'VERIFICATION ERROR' in b or b'CHECKSUM ERROR' in b, offset)
                    if b'NEW IMAGE:' not in raw or b'VERIFICATION ERROR' in raw or b'CHECKSUM ERROR' in raw:
                        raise RuntimeError('Native MPI edit failed')
                    result['phases'][-1].setdefault('edits_verified', []).append(
                        {'task': edit['task'], 'address': edit['address'], 'inverse': inverse})
                    checkpoint()

                try:
                    start('native ten-edit application')
                    for edit in edits: modify(edit)
                    close()
                    if b''.join(closed().records()) != expected:
                        raise RuntimeError('Exact closed code/relocation/library target mismatch')
                    result['phases'][-1]['exact_closed_library_target'] = True
                    start('fresh software IPL, decoder SPI and native dated copies')
                    code, meta, _ = tasks['FILMAP']
                    offset = 0x2338 - meta['link_origin']
                    pos = meta['first_record'] * 256 + offset
                    words = [f'{word(expected, pos + i * 2):04X}' for i in range(7)]
                    begin = len(s.raw)
                    s.command('SPI', 'SHOW PROGRAM IMAGE')
                    s.fields(['SYS300.S$PROGA', 'ST01', 'T', 'FILMAP', '>2338', '7'])
                    needle = ('2338   ' + ' '.join(words)).encode()
                    s.wait_raw(lambda b: needle in b, begin)
                    result['decoder_spi_verified_words'] = words
                    for index, (year, month, day) in enumerate(CASES):
                        date = datetime.datetime.strptime(f'{year}-{month}-{day}', '%Y-%b-%d')
                        name, ident = f'E76T{index}', 0xf0 + index
                        s.command('IDT', 'INITIALIZE DATE AND TIME')
                        s.fields([str(year), month, str(day), '12', '30'])
                        s.send(b'\x1b[20~', delay=.3)
                        begin = len(s.raw); s.enter('SDT')
                        text = f"{date.strftime('%A').upper()}, {month} {day:02d}, {year} ({date.timetuple().tm_yday})"
                        s.wait_raw(lambda b: text.encode() in b, begin)
                        s.command('CPI', 'COPY PROGRAM IMAGE')
                        s.fields(['SYS300.S$PROGA', '', 'IDT', f'{name},>{ident:02X}', 'T', 'ADD'])
                        if 'COPY PROGRAM IMAGE TASK EXTENSION' not in s.term.text():
                            raise RuntimeError('Expected CPI task-extension form')
                        s.fields(['NO', 'NO']); s.pump(2)
                        result['copies'].append({'target_name': name, 'target_id': ident, 'year': year,
                                                 'day_of_year': date.timetuple().tm_yday, 'native_sdt_verified': text})
                        print('COPY:', year, month, day, name, flush=True); checkpoint()
                    close()
                    after = closed(); records = after.records(); current = b''.join(records)
                    actual = review.inventory(current)
                    before_keys = {(r['kind'], r['id']) for r in expected_inventory['segments']}
                    actual_keys = {(r['kind'], r['id']) for r in actual['segments']}
                    if actual_keys - before_keys != {('task', 0xf0 + i) for i in range(len(CASES))}:
                        raise RuntimeError('Unexpected private copy segment set')
                    # Includes original code, relocation bytes, padding and old image records.
                    if current[85 * 256:len(expected)] != expected[85 * 256:]:
                        raise RuntimeError('Original payload/relocation records changed during CPI')
                    tables = {kind: dr for kind, dr, *_ in review.TABLES}
                    for row in expected_inventory['segments']:
                        pdesc = tables[row['kind']] * 256 + row['id'] * 16
                        if current[pdesc:pdesc + 16] != expected[pdesc:pdesc + 16]:
                            raise RuntimeError('Original full descriptor changed during CPI')
                    _, source_meta, _ = tasks['IDT']
                    source_start = source_meta['first_record'] * 256
                    source_code = expected[source_start:source_start + source_meta['length']]
                    source_bitmap = expected[source_start + source_meta['length']:source_start + source_meta['length'] + (source_meta['length'] + 15) // 16]
                    for observation in result['copies']:
                        code, meta = after.task(observation['target_id'])
                        packed = review.encode_date(observation['year'], observation['day_of_year'], 'revised-1976')
                        descriptor = bytes.fromhex(meta['descriptor_hex'])
                        if word(descriptor, 6) != packed:
                            raise RuntimeError(f"Native encoder mismatch for {observation['year']}: {word(descriptor, 6):04X} != {packed:04X}")
                        if code != source_code or base.relocation(records, meta) != source_bitmap:
                            raise RuntimeError('Complete copied image/bitmap mismatch')
                        desired = bytearray.fromhex(source_meta['descriptor_hex'])
                        desired[4:6] = meta['first_record'].to_bytes(2, 'big')
                        desired[6:8] = packed.to_bytes(2, 'big')
                        if descriptor != desired:
                            raise RuntimeError('Unexpected copied descriptor fields')
                        observation.update(closed_date_word=f'{packed:04X}', copied_code_bitmap_and_descriptor_verified=True)
                    result['all_original_full_descriptors_and_payload_records_unchanged_by_copy'] = True
                    for lib in ['S$IMAGES', 'S$SDS$']:
                        if review.digest(b''.join(after.records(lib))) != review.LIBRARIES[lib]:
                            raise RuntimeError('Unrelated library changed')
                    inverse = epoch.inverse_target(current, edits, tasks)
                    result['pre_inverse_library_sha256'] = review.digest(current)
                    start('guarded code-only inverse; aliases discarded with clone afterward')
                    for edit in reversed(edits): modify(edit, inverse=True)
                    close()
                    final = closed()
                    if b''.join(final.records()) != inverse:
                        raise RuntimeError('Exact code-only inverse whole-library mismatch')
                    for name, (code, meta, bitmap) in tasks.items():
                        restored, rm = final.task(meta['task_id'], base.digest(code))
                        if base.relocation(final.records(), rm) != bitmap:
                            raise RuntimeError('Original bitmap not restored')
                    result['phases'][-1]['exact_inverse_target_and_original_four_images_bitmaps_restored'] = True
                    result['rollback_limit'] = 'CODE ONLY. Private revised-date aliases remain unchanged until clone disposal; not migration rollback or an original whole-library restoration.'
                    result['success'] = True
                finally:
                    close()
            result['private_trace_sha256'] = boot.sha(work / 'private-trace.jsonl')
    except Exception as error:
        result['error_type'] = type(error).__name__
        result['error_summary'] = str(error).splitlines()[0][:240]
    finally:
        result['input_sha256_after'] = boot.sha(a.image)
        if result['input_sha256_after'] != review.COMPRESSED_SHA:
            result.update(success=False, error_summary='Original input changed')
        checkpoint()
    print(json.dumps({'success': result['success'], 'error': result.get('error_summary')}), flush=True)
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
