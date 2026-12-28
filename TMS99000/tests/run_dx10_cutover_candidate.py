#!/usr/bin/env python3
"""EXPERIMENTAL native sealed-primary cutover/restart/rollback on a private clone.

Native MPI changes code; native MRF changes guarded descriptor/ledger words.
Host expected bytes stay in memory. No corrected-media/binary export, alpha,
SD/flash access or generic import acceptance. This is not a live installer.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors.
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
import time
import run_media_boot as boot
import dx10_cutover_candidate as cut
import dx10_mapdsc_candidate as candidate
import dx10_date_candidate as base
import dx10_packed_date_review as review
from dx10_image import Image, SIZE, word
from run_dx10_filmap_candidate import listing_bytes

LEDGER = 'E76STATE'


class GuardedSession(boot.Session):
    """Fast typing is never submitted without exact visible field readback.

    A missed character causes field-clear and conservative retyping ONLY;
    completed writes are never automatically resubmitted.
    """
    field_retries = 0

    def labels(self):
        return re.findall(r'^\s*([A-Z][A-Z /?$#0-9()_-]*):', self.term.text(), re.M)

    def value(self, label):
        matches = re.findall(r'^\s*' + re.escape(label) + r':(.*)$', self.term.text(), re.M)
        if len(matches) != 1: raise RuntimeError('Missing/ambiguous native field: ' + label)
        return matches[0].strip()

    def field(self, label, value):
        if len(value) > 47 or not value.isascii(): raise RuntimeError('Unreviewed native field width')
        for attempt, pace in enumerate([.025, .08]):
            self.send(b'\x1b[23~', delay=.15)
            deadline = time.monotonic() + 3
            while self.value(label) and time.monotonic() < deadline: self.pump(.05)
            if self.value(label): raise RuntimeError('Refuse uncleared native field')
            for char in value.encode('ascii'): self.send(bytes([char]), delay=pace)
            self.pump(.10)
            if self.value(label) == value:
                self.record('verified_field', {'label': label, 'characters': len(value), 'attempt': attempt + 1})
                self.send(b'\r', delay=.25)
                return
            self.field_retries += 1
        raise RuntimeError('Refuse submitting mismatched native field: ' + label)

    def checked_fields(self, values):
        deadline = time.monotonic() + 5
        while len(self.labels()) != len(values) and time.monotonic() < deadline: self.pump(.05)
        labels = self.labels()
        if len(labels) != len(values): raise RuntimeError('Unexpected native form field count')
        for label, value in zip(labels, values): self.field(label, value)

    def initialize_clock(self):
        self.command('IDT', 'INITIALIZE DATE AND TIME')
        self.checked_fields(['2026', 'JAN', '1', '20', '30'])
        begin = len(self.raw)
        self.send(b'\x1b[20~', delay=.4); self.enter('SDT')
        self.wait_raw(lambda z: b'THURSDAY, JAN 01, 2026 (1)' in z, begin)


def ledger_record(image, name=LEDGER):
    fdr = image.root_file(name)
    flags = word(fdr, 16)
    # TI flags count from the MSB: relative=0400, unblocked=0020,
    # forced-write(bit12)=0008. Read the aligned >10 word, not a shifted hex slice.
    if word(fdr, 20) != 256 or flags not in (0x0420, 0x0428) or (name == LEDGER and flags != 0x0428):
        raise ValueError(f'Unsupported cutover relative-file shape/forced-write flags: >{flags:04X}')
    records = image.records(name)
    if not records: raise ValueError('Ledger has no ordinary logical records; raw-allocation marker refused')
    return records[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ['image', 'rom', 'evidence']: p.add_argument('--' + key, type=Path, required=True)
    p.add_argument('--source-format', required=True, choices=['original-1900'])
    p.add_argument('--base-port', type=int, default=28200)
    a = p.parse_args()
    if a.evidence.exists() or boot.PROJECT.parent.resolve() in a.evidence.resolve().parents: p.error('Evidence must be NEW and outside source checkout')
    if not 1024 <= a.base_port <= 65440: p.error('Invalid port')
    if boot.sha(a.image) != review.COMPRESSED_SHA or boot.sha(a.rom) != boot.ROM_SHA: p.error('Pinned input image/ROM guard failed')
    result = {'success': False, 'scope': 'Sealed228-zero initial-primary native cutover/restart/data+code rollback only; not general import, OS enforcement or primary acceptance',
              'input_sha256': boot.sha(a.image), 'phases': [], 'native_mrf': [], 'native_mpi': [], 'snapshots': [],
              'source_format_authority': a.source_format, 'ledger_file': LEDGER, 'runtime_global_import_firewall': False}
    s = None

    def checkpoint():
        a.evidence.parent.mkdir(parents=True, exist_ok=True)
        a.evidence.write_text(json.dumps(result, indent=2) + '\n')

    try:
        with tempfile.TemporaryDirectory(prefix='dx10-cutover-trial-') as tmp:
            work = Path(tmp); disk = work / 'working.dsk'
            with gzip.open(a.image, 'rb') as source: data = source.read(SIZE + 1)
            if len(data) != SIZE or base.digest(data) != review.IMAGE_SHA: raise ValueError('Expanded input guard failed')
            disk.write_bytes(data); original = Image(disk, review.IMAGE_SHA)
            edits, code_target, tasks = candidate.plan(original)
            source_libs = {n: code_target if n == 'S$PROGA' else b''.join(original.records(n)) for n in cut.NAMES}
            plan = cut.profile(source_libs, a.source_format)
            changes = [e for n in cut.NAMES for e in plan[n]['edits']]
            reserved = {LEDGER, 'J08SEED', 'E76COPY', 'R08IMG', 'R08PRO', 'R08SDS'}
            if any(original.sector(original.root + i)[4:12].decode('ascii').strip() in reserved
                   for i in range(1, word(original.sector(original.root), 0) + 1)): raise ValueError('Private names occupied')
            result['profile'] = {n: {k: v for k, v in plan[n].items() if k in ['before_sha256', 'after_sha256', 'count']} for n in cut.NAMES}
            result.update(date_changes=228, forward_mrf_groups=len(changes), planned_descriptor_edits=changes)
            exe = work / 'sim990'
            build = subprocess.run(['gcc', '-DUNIX', '-DLINUX', '-DANSICRT', '-DSIM990_LP01_CANDIDATE', '-O0', '-I', str(boot.VENDOR),
                                    *[str(boot.VENDOR / (n + '.c')) for n in boot.SOURCES], '-pthread', '-o', str(exe)], capture_output=True, text=True)
            result.update(build_returncode=build.returncode, legacy_warning_lines=len(build.stderr.splitlines()))
            if build.returncode: raise RuntimeError('Reference build failed')
            result['source_commit'] = subprocess.check_output(['git', '-C', str(boot.PROJECT), 'rev-parse', 'HEAD'], text=True).strip()
            result['source_sha256'] = {n: boot.sha(Path(__file__).with_name(n)) for n in
                                      ['run_dx10_cutover_candidate.py', 'dx10_cutover_candidate.py', 'dx10_mapdsc_candidate.py',
                                       'dx10_filmap_candidate.py', 'dx10_epoch_candidate.py', 'dx10_date_candidate.py',
                                       'dx10_packed_date_review.py', 'dx10_image.py', 'run_media_boot.py', 'run_dx10_filmap_candidate.py']}
            result['executable_sha256'] = boot.sha(exe)
            with (work / 'private-trace.jsonl').open('w') as trace:
                def close():
                    nonlocal s
                    if s is not None:
                        result['verified_field_retries'] = result.get('verified_field_retries', 0) + s.field_retries
                        try: s.close()
                        finally:
                            if s.process.poll() is None: s.process.terminate(); s.process.wait(timeout=4)
                            s = None

                def closed():
                    if s is not None: raise RuntimeError('Refuse open-media inspection')
                    return Image(disk, boot.sha(disk))

                def libraries(image): return {n: b''.join(image.records(n)) for n in cut.NAMES}

                def snapshot(label, state):
                    image = closed(); libs = libraries(image); header = ledger_record(image)
                    observed = cut.assess(libs, header, plan)
                    if observed['state'] != cut.STATES[state]: raise RuntimeError('Unexpected ledger state at closed checkpoint')
                    result['snapshots'].append({'label': label, **observed, 'ledger_header_sha256': base.digest(header),
                                                'libraries': {n: base.digest(v) for n, v in libs.items()}})
                    checkpoint(); return image, libs, header

                def start(label):
                    nonlocal s
                    s = GuardedSession(exe, a.rom.resolve(), work, 0, a.base_port + 4 * len(result['phases']), trace)
                    s.send(b'b d0\n', monitor=True, delay=.4); s.wait_raw(lambda z: b'SYSTEM IPL' in z and b'DX10 "D300 ' in z)
                    s.send(b'\x1b[21~', delay=.2); s.send(b'!', delay=.4)
                    begin = len(s.raw); s.command('SVS', 'SHOW VOLUME STATUS'); s.checked_fields(['SYS300', '', 'ST01', 'NO'])
                    s.wait_raw(lambda z: all(t in z for t in [b'VOLUME NAME: SYS300', b'DEVICE NAME: DS01', b'TILINE ADDRESS :     F800']), begin)
                    result['phases'].append({'phase': label, 'native_identity_verified': True})
                    # Every new emulator/softwareIPL resets the guest clock. Only
                    # phase1 precedes the patched IDT upper bound; all later
                    # phases must initialize and independently verify2026 again.
                    if len(result['phases']) > 1:
                        s.initialize_clock(); result['phases'][-1]['clock_2026_verified'] = True
                    print('PHASE:', label, flush=True); checkpoint()

                def mpi(edit, inverse=False):
                    begin = len(s.raw); s.command('MPI', 'MODIFY PROGRAM IMAGE'); s.checked_fields(base.mpi_fields(edit, inverse))
                    raw = s.wait_raw(lambda z: any(t in z for t in [b'NEW IMAGE:', b'VERIFICATION ERROR', b'CHECKSUM ERROR']), begin)
                    if b'NEW IMAGE:' not in raw or b'VERIFICATION ERROR' in raw or b'CHECKSUM ERROR' in raw: raise RuntimeError('Native MPI refused')
                    result['native_mpi'].append({'task': edit['task'], 'address': edit['address'], 'inverse': inverse}); checkpoint()

                def mrf(name, record, offset, old, new, expected='success', wrong_checksum=False):
                    values = cut.mrf_fields(name, record, offset, old, new, wrong_checksum)
                    s.command('MRF', 'MODIFY RELATIVE TO FILE'); s.checked_fields(['SYS300.' + name, 'NO'])
                    begin = len(s.raw); s.checked_fields(values)
                    raw = s.wait_raw(lambda z: any(t in z for t in [b'NEW DATA : CHECKSUM', b'VERIFICATION FAILED', b'CHECKSUM ERROR', b'CHECKSUM FAILED']), begin)
                    s.pump(.3); raw = bytes(s.raw[begin:])
                    if expected == 'verification':
                        if b'VERIFICATION FAILED' not in raw or b'NEW DATA : CHECKSUM' in raw: raise RuntimeError('Missing native verification refusal')
                    elif expected == 'checksum':
                        if not re.search(rb'CHECKSUM (?:ERROR|FAILED|FAILURE)', raw): raise RuntimeError('Missing native checksum refusal')
                    elif b'NEW DATA : CHECKSUM = ' + values[-1][1:].encode() not in raw or b'VERIFICATION FAILED' in raw:
                        raise RuntimeError('Native MRF result/checksum mismatch')
                    result['native_mrf'].append({'library': name, 'record': record, 'byte_offset': offset,
                                                 'bytes': len(new), 'expected': expected, 'checksum': values[-1]})
                    checkpoint()

                def apply_group(edit, inverse=False):
                    old, new = bytes.fromhex(edit['old']), bytes.fromhex(edit['new'])
                    mrf(edit['library'], edit['record'], edit['byte_offset'], new if inverse else old, old if inverse else new)

                def state_word(old, new): mrf(LEDGER, 0, 8, old.to_bytes(2, 'big'), new.to_bytes(2, 'big'))

                try:
                    start('native24-edit checkpoint07 code profile')
                    for edit in edits: mpi(edit)
                    close()
                    if libraries(closed()) != source_libs: raise RuntimeError('Closed code profile mismatch')
                    start('initialize clock; native logical ledger seed and refusal controls')
                    s.command('MPF', 'MAP PROGRAM FILE'); s.checked_fields(['SYS300.S$SDS$', 'SYS300.J08SEED']); s.pump(2)
                    s.command('CFREL', 'CREATE RELATIVE RECORD FILE'); s.checked_fields(['SYS300.' + LEDGER, '256', '256', '128', '1', 'NO', 'YES']); s.pump(1)
                    s.command('CC', 'COPY/CONCATENATE'); s.checked_fields(['SYS300.J08SEED', 'SYS300.' + LEDGER, 'YES', '256']); s.pump(2)
                    e = changes[0]; old, new = bytes.fromhex(e['old']), bytes.fromhex(e['new']); wrong = bytes([old[0] ^ 1]) + old[1:]
                    mrf(e['library'], e['record'], e['byte_offset'], wrong, new, expected='verification')
                    mrf(e['library'], e['record'], e['byte_offset'], old, new, expected='checksum', wrong_checksum=True)
                    close(); image = closed()
                    if libraries(image) != source_libs: raise RuntimeError('Negative native write control changed a library')
                    seed = ledger_record(image); prepared = cut.ledger(plan, 1)
                    result['native_refusal_controls_preserve_all_three_streams'] = True
                    result['ledger_seed_record_count'] = len(image.records(LEDGER))
                    result['ledger_seed_fdr_flags'] = f'{word(image.root_file(LEDGER), 16):04X}'
                    start('write and close ordinary-file PREPARED ledger before data')
                    for offset in range(0, 256, 16): mrf(LEDGER, 0, offset, seed[offset:offset + 16], prepared[offset:offset + 16])
                    close(); snapshot('complete PREPARED ledger; zero data changes', 1)
                    split = len(changes) // 2
                    start('native descriptor conversion first half')
                    for index, edit in enumerate(changes[:split]):
                        apply_group(edit)
                        if index % 20 == 19: print('FORWARD GROUP', index + 1, '/', len(changes), flush=True)
                    close(); _, libs, header = snapshot('clean stop mid-conversion', 1)
                    if not 0 < cut.assess(libs, header, plan)['converted_dates'] < 228: raise RuntimeError('Missing partial-conversion state')
                    remaining = cut.resume_plan(libs, header, plan)
                    if len(remaining) != len(changes) - split: raise RuntimeError('Unexpected forward resume plan')
                    start('fresh IPL resume remaining descriptor conversion')
                    for index, edit in enumerate(remaining, split):
                        apply_group(edit)
                        if index % 20 == 19: print('FORWARD GROUP', index + 1, '/', len(changes), flush=True)
                    close(); image, libs, header = snapshot('all228 floor dates; still PREPARED', 1)
                    committed = cut.transition(libs, header, plan, 2)
                    start('commit seal; native MPF all228 members; native ledger copy')
                    state_word(1, 2)
                    for name, output in zip(cut.NAMES, ['R08IMG', 'R08PRO', 'R08SDS']):
                        s.command('MPF', 'MAP PROGRAM FILE'); s.checked_fields(['SYS300.' + name, 'SYS300.' + output]); s.pump(2)
                    s.command('CC', 'COPY/CONCATENATE'); s.checked_fields(['SYS300.' + LEDGER, 'SYS300.E76COPY', 'YES', '256']); s.pump(2)
                    close(); image, libs, header = snapshot('COMMITTED sealed primary', 2)
                    # Keep closed native observations in memory; decode only
                    # after guarded native recovery has completed. An analysis-
                    # only framing error must not preempt data/code rollback.
                    native_listings = [(name, listing_bytes(image, output)[0])
                                       for name, output in zip(cut.NAMES, ['R08IMG', 'R08PRO', 'R08SDS'])]
                    result['captured_native_listing_sha256'] = {name: base.digest(data) for name, data in native_listings}
                    if header != committed or ledger_record(image, 'E76COPY') != committed: raise RuntimeError('Native normal-file copy did not preserve authoritative header')
                    result['native_ordinary_ledger_copy_preserves_header'] = True
                    result['ledger_copy_fdr_flags'] = f'{word(image.root_file("E76COPY"), 16):04X}'
                    try: cut.transition(libs, header, plan, 2)
                    except ValueError: result['second_migration_refused_without_writes'] = True
                    else: raise RuntimeError('Double migration not refused')
                    start('native old-date restore injection for committed-seal detection')
                    apply_group(changes[0], inverse=True); close(); image = closed()
                    try: cut.assess(libraries(image), ledger_record(image), plan)
                    except ValueError: result['native_restored_old_descriptor_fragment_detected'] = True
                    else: raise RuntimeError('Committed seal accepted restored legacy fragment')
                    start('repair injected fragment then prepare native rollback')
                    apply_group(changes[0]); state_word(2, 4); close(); snapshot('ROLLING_BACK before data inverse', 4)
                    reverse = list(reversed(changes))
                    start('native descriptor rollback first half')
                    for index, edit in enumerate(reverse[:split]):
                        apply_group(edit, inverse=True)
                        if index % 20 == 19: print('ROLLBACK GROUP', index + 1, '/', len(reverse), flush=True)
                    close(); _, libs, header = snapshot('clean stop mid-rollback', 4)
                    if not 0 < cut.assess(libs, header, plan)['converted_dates'] < 228: raise RuntimeError('Missing partial-rollback state')
                    remaining = cut.resume_plan(libs, header, plan)
                    if len(remaining) != len(reverse) - split: raise RuntimeError('Unexpected rollback resume plan')
                    start('fresh IPL resume remaining descriptor rollback')
                    for index, edit in enumerate(remaining, split):
                        apply_group(edit)
                        if index % 20 == 19: print('ROLLBACK GROUP', index + 1, '/', len(reverse), flush=True)
                    close(); _, libs, header = snapshot('all228 original date words restored', 4)
                    cut.transition(libs, header, plan, 3)
                    start('finish data rollback; native24-edit code inverse')
                    state_word(4, 3)
                    for edit in reversed(edits): mpi(edit, inverse=True)
                    state_word(3, 5); close(); image, libs, header = snapshot('original code and data restored; ordinary files remain', 5)
                    for name in cut.NAMES:
                        if base.digest(libs[name]) != review.LIBRARIES[name]: raise RuntimeError('Original full library not restored')
                    for name, (code, meta, bitmap) in tasks.items():
                        _, restored = image.task(meta['task_id'], base.digest(code))
                        if base.relocation(image.records(), restored) != bitmap: raise RuntimeError('Original bitmap not restored')
                    result.update(original228_date_words_restored=True, all_three_original_library_streams_and_five_images_bitmaps_restored=True,
                                  rollback_limit='Code AND original228 date words restored exactly in all three streams. Six explicit private ordinary files, allocation/FDR/native metadata remain until clone disposal; NOT whole-media restoration.')
                    result['native_floor_listings'] = [cut.check_floor_listing(data, name, plan, datetime.date(2026, 1, 1))
                                                      for name, data in native_listings]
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


if __name__ == '__main__': raise SystemExit(main())
