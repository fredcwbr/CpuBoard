#!/usr/bin/env python3
"""Disposable native CPI date probe; never a migration or deployment installer.

Pinned original SYS300 only. Set historical clock dates and copy IDT to two
previously absent aliases in the PRIVATE clone; inspect only after host closes.
No host-image correction, exported binaries, live access or backup refresh.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote headless Linux.
"""
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import tempfile
import run_media_boot as boot
from dx10_image import Image, word, SIZE
import dx10_packed_date_review as review


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', type=Path, required=True)
    p.add_argument('--rom', type=Path, required=True)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--base-port', type=int, default=26300)
    a = p.parse_args()
    if a.evidence.exists() or boot.PROJECT.parent.resolve() in a.evidence.resolve().parents:
        p.error('Evidence must be new and outside source project')
    if not 1024 <= a.base_port <= 65532:
        p.error('Invalid port')
    if boot.sha(a.image) != review.COMPRESSED_SHA or boot.sha(a.rom) != boot.ROM_SHA or a.rom.stat().st_size != 1024:
        p.error('Pinned image/ROM guard failed; no guest started')
    result = {'success': False, 'scope': 'Original native CPI historical-date behavior only, not 1976-format migration acceptance',
              'input_sha256': review.COMPRESSED_SHA, 'rom_sha256': boot.ROM_SHA, 'observations': []}
    s = None
    try:
        with tempfile.TemporaryDirectory(prefix='dx10-copy-date-') as temp:
            work = Path(temp)
            with gzip.open(a.image, 'rb') as stream:
                data = stream.read(SIZE + 1)
            if len(data) != SIZE or review.digest(data) != review.IMAGE_SHA:
                raise ValueError('Expanded original guard failed')
            disk = work / 'working.dsk'
            disk.write_bytes(data)
            original = Image(disk, review.IMAGE_SHA)
            original_records = b''.join(original.records())
            baseline = review.inventory(original_records, review.LIBRARIES['S$PROGA'])
            original_rows = {(r['kind'], r['id']): r for r in baseline['segments']}
            idt, _ = original.task(0x19, 'e8d4f372cc668f6ed1bc84206a621a78c376ee3e4e2726415f3aaf33cb3b7008')
            for ident in (0xf0, 0xf1):
                if any(r['kind'] == 'task' and r['id'] == ident for r in baseline['segments']):
                    raise ValueError('Copy target is occupied')
            exe = work / 'sim990'
            command = ['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0', '-I', str(boot.VENDOR),
                       *[str(boot.VENDOR / (n + '.c')) for n in boot.SOURCES], '-pthread', '-o', str(exe)]
            build = subprocess.run(command, capture_output=True, text=True)
            result['build_returncode'] = build.returncode
            result['legacy_warning_lines'] = len(build.stderr.splitlines())
            if build.returncode:
                raise RuntimeError('Reference build failed')
            result['executable_sha256'] = boot.sha(exe)
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            result['source_sha256'] = {n: boot.sha(Path(__file__).with_name(n)) for n in
                                     ['run_dx10_copy_date_probe.py', 'dx10_packed_date_review.py', 'dx10_image.py', 'run_media_boot.py']}
            with (work / 'private-trace.jsonl').open('w') as trace:
                try:
                    s = boot.Session(exe, a.rom.resolve(), work, 0, a.base_port, trace)
                    s.send(b'b d0\n', monitor=True, delay=.4)
                    s.wait_raw(lambda b: b'DX10 "D300 ' in b and b'SYSTEM IPL' in b)
                    s.send(b'\x1b[21~', delay=.2)
                    s.send(b'!', delay=.4)
                    start = len(s.raw)
                    s.command('SVS', 'SHOW VOLUME STATUS')
                    s.fields(['SYS300', '', 'ST01', 'NO'])
                    identity = [b'VOLUME NAME: SYS300', b'DEVICE NAME: DS01', b'TILINE ADDRESS :     F800']
                    s.wait_raw(lambda b: all(t in b for t in identity), start)
                    result['native_identity_verified'] = True
                    for year, source, name, ident in [(1989, 'IDT', 'EPOCH89', 0xf0), (1999, 'EPOCH89', 'EPOCH99', 0xf1)]:
                        print('NATIVE CPI:', year, source, name, flush=True)
                        s.command('IDT', 'INITIALIZE DATE AND TIME')
                        s.fields([str(year), 'DEC', '13', '12', '30'])
                        s.send(b'\x1b[20~', delay=.3)
                        start = len(s.raw)
                        s.enter('SDT')
                        expected = f'DEC 13, {year} (347)'.encode()
                        s.wait_raw(lambda b: expected in b, start)
                        s.command('CPI', 'COPY PROGRAM IMAGE')
                        s.fields(['SYS300.S$PROGA', '', source, f'{name},>{ident:02X}', 'T', 'ADD'])
                        # Actual pinned 3.7 session presents this follow-on form,
                        # even with the output-library field submitted blank.
                        # Do not mistake form submission for completed copying.
                        if 'COPY PROGRAM IMAGE TASK EXTENSION' not in s.term.text():
                            raise RuntimeError('Expected native CPI task-extension form')
                        s.fields(['NO', 'NO'])
                        s.pump(2)
                        # stdout is a private scratch log, never an exported capture.
                        print('PRIVATE CPI SCREEN:\n' + s.term.text(), flush=True)
                        result['observations'].append({'clock_year': year, 'day_of_year': 347,
                                                       'clock_display_verified': True, 'source': source,
                                                       'target_name': name, 'target_id': ident})
                finally:
                    if s is not None:
                        try:
                            s.close()
                        finally:
                            if s.process.poll() is None:
                                s.process.terminate()
                                s.process.wait(timeout=4)
                            s = None
            closed = Image(disk, boot.sha(disk))
            final = review.inventory(b''.join(closed.records()))
            final_rows = {(r['kind'], r['id']): r for r in final['segments']}
            for key, row in original_rows.items():
                if final_rows.get(key) != row:
                    raise ValueError('An original segment/descriptor changed')
            new_keys = set(final_rows) - set(original_rows)
            result['closed_new_segments'] = [final_rows[key] for key in sorted(new_keys)]
            if new_keys != {('task', 0xf0), ('task', 0xf1)}:
                raise ValueError('Unexpected new segment set')
            for observation in result['observations']:
                code, meta = closed.task(observation['target_id'])
                if code != idt:
                    raise ValueError('Copied image differs from original complete IDT image')
                packed = word(bytes.fromhex(meta['descriptor_hex']), 6)
                date = review.decode_date(packed, 'original-1900')
                observation.update(installed_date_word=f'{packed:04X}',
                                   original_format_decoded_date=list(date), complete_idt_image_equal=True)
            for lib in ['S$IMAGES', 'S$SDS$']:
                if review.digest(b''.join(closed.records(lib))) != review.LIBRARIES[lib]:
                    raise ValueError('Unrelated program library changed')
            result['all_original_segments_and_other_two_libraries_unchanged'] = True
            result['private_trace_sha256'] = boot.sha(work / 'private-trace.jsonl')
            result['success'] = True
    except Exception as error:
        # Do not export raw screens/private traffic in the evidence file.
        result['error_type'] = type(error).__name__
        result['error_summary'] = str(error).splitlines()[0][:240]
    finally:
        result['input_sha256_after'] = boot.sha(a.image)
        if result['input_sha256_after'] != review.COMPRESSED_SHA:
            result.update(success=False, error_summary='Original input changed')
        a.evidence.parent.mkdir(parents=True, exist_ok=True)
        with a.evidence.open('x') as output:
            json.dump(result, output, indent=2)
            output.write('\n')
    print(json.dumps({'success': result['success'], 'error': result.get('error_summary')}), flush=True)
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
