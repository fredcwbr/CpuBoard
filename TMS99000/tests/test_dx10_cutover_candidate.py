#!/usr/bin/env python3
"""Synthetic cutover/ledger/resume/refusal tests; no historical image writes."""
import datetime
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import dx10_cutover_candidate as c
from dx10_image import word
from run_dx10_cutover_candidate import GuardedSession, ledger_record
from test_dx10_packed_date_review import fixture, put


def setup():
    libs = {}
    for index, name in enumerate(c.NAMES):
        data = fixture() + bytearray(256); data[0x54] = 0xe0
        p = 9 * 256 + 32
        for off, value in [(0, 8), (2, 0x0100), (4, 88), (8, 0x1000)]: put(data, p + off, value)
        data[256 + 16:256 + 24] = b'TASKTWO '
        data[88 * 256:88 * 256 + 8] = bytes([index + 1]) * 8
        libs[name] = bytes(data)
    pins = {n: c.review.digest(d) for n, d in libs.items()}
    return libs, c.profile(libs, 'original-1900', pins, dict.fromkeys(c.NAMES, 4)), pins


def apply(libs, edits):
    result = {n: bytearray(d) for n, d in libs.items()}
    for e in edits:
        pos = e['record'] * 256 + e['byte_offset']; old = bytes.fromhex(e['old']); new = bytes.fromhex(e['new'])
        assert result[e['library']][pos:pos + len(old)] == old
        result[e['library']][pos:pos + len(old)] = new
    return {n: bytes(d) for n, d in result.items()}


def encoded(lines):
    blocks = []; block = bytearray(b'\0\0')
    for line in lines:
        text = line.encode(); body = bytes([0, (len(text) + 1) // 2]) + text.ljust((len(text) + 1) & ~1, b' ')
        fragment = len(body).to_bytes(2, 'big') + body + len(body).to_bytes(2, 'big')
        if len(block) + len(fragment) > 768: blocks.append(bytes(block).ljust(768, b'\0')); block = bytearray(b'\0\0')
        block.extend(fragment)
    blocks.append(bytes(block)); return b''.join(blocks)


def floor_lines(name, plan):
    result = ['     FILE MAP OF SYS300.' + name, ' TODAY IS 20:30:01 THURSDAY, JAN 01, 2026.']
    for kind, label in [('task', 'TASKS:'), ('procedure', 'PROCEDURES:'), ('overlay', 'OVERLAYS:')]:
        result.append(label + ' MAXIMUM POSSIBLE = 255')
        for row in plan[name]['rows']:
            if row['kind'] == kind: result.append(f" {row['id']:02X}  {row['name']:<8}".ljust(70) + ' 1/ 1/1976')
    return result


class CutoverTests(unittest.TestCase):
    def setUp(self): self.libs, self.plan, self.pins = setup()

    def test_explicit_source_epoch_required(self):
        for fmt in [None, '', 'auto', 'revised-1976']:
            with self.assertRaises(ValueError): c.profile(self.libs, fmt, self.pins, dict.fromkeys(c.NAMES, 4))

    def test_pinned_whole_source_hashes_required(self):
        data = dict(self.libs); v = bytearray(data[c.NAMES[0]]); v[-1] ^= 1; data[c.NAMES[0]] = bytes(v)
        with self.assertRaises(ValueError): c.profile(data, 'original-1900', self.pins, dict.fromkeys(c.NAMES, 4))

    def test_no_generic_dated_import_even_with_explicit_epoch(self):
        data = dict(self.libs); name = c.NAMES[0]; v = bytearray(data[name]); put(v, self.plan[name]['rows'][0]['position'], 0xb35b); data[name] = bytes(v)
        pins = dict(self.pins); pins[name] = c.review.digest(v)
        with self.assertRaisesRegex(ValueError, 'all-zero'): c.profile(data, 'original-1900', pins, dict.fromkeys(c.NAMES, 4))

    def test_active_count_guard(self):
        with self.assertRaises(ValueError): c.profile(self.libs, 'original-1900', self.pins, dict.fromkeys(c.NAMES, 5))

    def test_only_active_date_words_change_in_all_three_kinds(self):
        for name, item in self.plan.items():
            self.assertEqual({r['kind'] for r in item['rows']}, {'task', 'procedure', 'overlay'})
            projected = bytearray(item['after'])
            for row in item['rows']:
                self.assertEqual(word(projected, row['position']), 1); put(projected, row['position'], 0)
            self.assertEqual(bytes(projected), self.libs[name])

    def test_grouped_native_windows_exactly_build_target(self):
        edits = [e for n in c.NAMES for e in self.plan[n]['edits']]
        self.assertTrue(any(len(e['members']) > 1 for e in edits))
        self.assertEqual(apply(self.libs, edits), {n: v['after'] for n, v in self.plan.items()})
        for e in edits:
            fields = c.mrf_fields(e['library'], e['record'], e['byte_offset'], bytes.fromhex(e['old']), bytes.fromhex(e['new']))
            self.assertLessEqual(max(len(fields[3]), len(fields[4])), 47)
            self.assertLessEqual(e['byte_offset'] + len(bytes.fromhex(e['old'])), 256)

    def test_ledger_layout_and_bindings(self):
        header = c.ledger(self.plan, 1)
        self.assertEqual(len(header), 256); self.assertEqual(header[:8], b'E76CUT01')
        self.assertEqual([word(header, p) for p in [8, 10, 12, 14]], [1, 1900, 1976, 12])
        for index, name in enumerate(c.NAMES):
            p = 16 + index * 80; self.assertEqual(header[p:p + 8], name.encode().ljust(8, b' '))
            self.assertEqual(header[p + 12:p + 44].hex(), self.plan[name]['before_sha256'])
            self.assertEqual(header[p + 44:p + 76].hex(), self.plan[name]['after_sha256'])

    def test_missing_and_truncated_ledger_refused(self):
        for header in [None, b'', c.ledger(self.plan, 1)[:-1], bytearray(c.ledger(self.plan, 1))]:
            with self.assertRaises(ValueError): c.assess(self.libs, header, self.plan)

    def test_every_header_region_is_bound_not_reserved_bits(self):
        for pos in [0, 7, 8, 10, 12, 14, 16, 24, 26, 30, 80, 95, 96, 170, 255]:
            header = bytearray(c.ledger(self.plan, 1)); header[pos] ^= 0x40
            with self.assertRaises(ValueError): c.assess(self.libs, bytes(header), self.plan)

    def test_prepared_is_not_primary_acceptance(self):
        result = c.assess(self.libs, c.ledger(self.plan, 1), self.plan)
        self.assertFalse(result['primary_use_approved']); self.assertFalse(result['sealed_cutover_complete'])
        self.assertEqual(result['resume_direction'], 'forward')

    def test_resume_handles_partial_group_without_epoch_guess(self):
        name = c.NAMES[0]; data = dict(self.libs); v = bytearray(data[name]); put(v, self.plan[name]['rows'][0]['position'], 1); data[name] = bytes(v)
        header = c.ledger(self.plan, 1); self.assertEqual(c.assess(data, header, self.plan)['converted_dates'], 1)
        edits = c.resume_plan(data, header, self.plan)
        self.assertNotEqual(edits[0]['old'], self.plan[name]['edits'][0]['old'])
        done = apply(data, edits)
        self.assertEqual(done, {n: v['after'] for n, v in self.plan.items()})
        self.assertEqual(c.resume_plan(done, header, self.plan), [])

    def test_cannot_commit_partial(self):
        with self.assertRaisesRegex(ValueError, 'incomplete'): c.transition(self.libs, c.ledger(self.plan, 1), self.plan, 2)

    def test_commit_and_double_migration_refusal(self):
        data = {n: v['after'] for n, v in self.plan.items()}; header = c.transition(data, c.ledger(self.plan, 1), self.plan, 2)
        self.assertTrue(c.assess(data, header, self.plan)['sealed_cutover_complete'])
        self.assertFalse(c.assess(data, header, self.plan)['primary_use_approved'])
        with self.assertRaises(ValueError): c.transition(data, header, self.plan, 2)
        with self.assertRaises(ValueError): c.resume_plan(data, header, self.plan)

    def test_committed_rejects_restored_legacy_word(self):
        with self.assertRaisesRegex(ValueError, 'Committed'): c.assess(self.libs, c.ledger(self.plan, 2), self.plan)

    def test_nondate_code_bitmap_unused_and_padding_changes_refused(self):
        for pos in [230, 3 * 256, 9 * 256 + 48, 85 * 256, len(self.libs[c.NAMES[0]]) - 1]:
            data = dict(self.libs); v = bytearray(data[c.NAMES[0]]); v[pos] ^= 1; data[c.NAMES[0]] = bytes(v)
            with self.assertRaises(ValueError): c.assess(data, c.ledger(self.plan, 1), self.plan)

    def test_unexpected_date_cannot_be_inferred(self):
        for value in [2, 0x01ff, 0xb35b, 0xf801]:
            data = dict(self.libs); v = bytearray(data[c.NAMES[0]]); put(v, self.plan[c.NAMES[0]]['rows'][0]['position'], value); data[c.NAMES[0]] = bytes(v)
            with self.assertRaises(ValueError): c.assess(data, c.ledger(self.plan, 1), self.plan)

    def test_missing_or_extra_library_refused(self):
        for data in [{}, {**self.libs, 'FOREIGN': b''}]:
            with self.assertRaises(ValueError): c.assess(data, c.ledger(self.plan, 1), self.plan)

    def test_resumable_data_rollback_and_completion(self):
        data = {n: v['after'] for n, v in self.plan.items()}; header = c.transition(data, c.ledger(self.plan, 2), self.plan, 4)
        with self.assertRaises(ValueError): c.transition(data, header, self.plan, 3)
        first = c.resume_plan(data, header, self.plan)[:1]; partial = apply(data, first)
        result = c.assess(partial, header, self.plan); self.assertEqual(result['resume_direction'], 'rollback')
        self.assertTrue(0 < result['converted_dates'] < 12)
        restored = apply(partial, c.resume_plan(partial, header, self.plan)); self.assertEqual(restored, self.libs)
        header = c.transition(restored, header, self.plan, 3)
        self.assertEqual(c.assess(restored, header, self.plan)['state'], 'DATA_ROLLED_BACK')

    def test_illegal_state_transitions_refused(self):
        for state, target in [(1, 4), (1, 5), (2, 1), (3, 2), (4, 2), (5, 1)]:
            data = {n: v['after'] for n, v in self.plan.items()} if state in (2, 4) else self.libs
            with self.assertRaises(ValueError): c.transition(data, c.ledger(self.plan, state), self.plan, target, self.pins)

    def test_original_code_state_requires_original_full_hash(self):
        header = c.transition(self.libs, c.ledger(self.plan, 3), self.plan, 5)
        self.assertEqual(c.assess(self.libs, header, self.plan, self.pins)['state'], 'ORIGINAL_CODE_RESTORED')
        wrong = dict(self.pins); wrong[c.NAMES[0]] = '0' * 64
        with self.assertRaises(ValueError): c.assess(self.libs, header, self.plan, wrong)

    def test_mrf_first_word_is_byte_not_word_index(self):
        fields = c.mrf_fields('S$SDS$', 17, 96, bytes.fromhex('00550000'), bytes.fromhex('00550001'))
        self.assertEqual(fields, ['ST01', '17', '96', '>55,0', '>55,>1', '>0054'])
        self.assertEqual(c.mrf_fields('S$SDS$', 17, 96, bytes.fromhex('00550000'), bytes.fromhex('00550001'), True)[-1], '>0055')

    def test_mrf_bounds_names_and_expression_limits(self):
        for args in [('BAD.NAME', 0, 0, b'\0\0', b'\0\1'), ('X', True, 0, b'\0\0', b'\0\1'),
                     ('X', 0, 1, b'\0\0', b'\0\1'), ('X', 0, 254, bytes(4), bytes(4)),
                     ('X', 0, 0, b'', b''), ('X', 0, 0, b'\0', b'\1'),
                     ('X', 0, 0, b'\xff\xff' * 10, b'\xff\xff' * 10)]:
            with self.assertRaises(ValueError): c.mrf_fields(*args)

    def test_native_blank_decoder_literal_rows(self):
        rows = ['HELLO', ' ' * 80, 'A' * 80]
        self.assertEqual(c.decode_listing(encoded(rows)), [s.ljust(80) for s in rows])
        # A native odd final blank-run byte takes its zero literal count from padding.
        self.assertEqual(c.decode_listing(b'\0\0\0\1\1\0\0\1'), [' ' * 80])

    def test_full_physical_native_unframed_tail_can_retain_stale_bytes(self):
        # Full native buffers observed with 2/4 unused bytes, not zero-filled.
        for length, tail in [(68, bytes.fromhex('33340030')), (70, bytes.fromhex('003C'))]:
            lines = ['A' * 80] * 8 + ['B' * length]
            packet = encoded(lines) + tail
            self.assertEqual(len(packet), 768)
            self.assertEqual(c.decode_listing(packet), [s.ljust(80) for s in lines])

    def test_stale_full_buffer_tail_does_not_hide_truncated_partial_record(self):
        packet = encoded(['A' * 80] * 8 + ['B' * 68]) + bytes.fromhex('3334')
        self.assertEqual(len(packet), 766)
        with self.assertRaises(ValueError): c.decode_listing(packet)
        packet = bytearray((packet + b'XX')); packet[2:4] = b'\x7f\xff'
        with self.assertRaises(ValueError): c.decode_listing(bytes(packet))

    def test_native_blank_decoder_physical_continuation(self):
        body = b'\0\x08ABCDEFGHIJKLMNOP'
        parts = [body[:6], body[6:12], body[12:]]; blocks = []
        for flags, part in zip([0x4000, 0xc000, 0x8000], parts):
            block = flags.to_bytes(2, 'big') + len(part).to_bytes(2, 'big') + part + len(part).to_bytes(2, 'big')
            blocks.append(block.ljust(768, b'\0'))
        self.assertEqual(c.decode_listing(b''.join(blocks)), ['ABCDEFGHIJKLMNOP'.ljust(80)])

    def test_native_blank_decoder_refuses_damage(self):
        for data in [b'', b'\0', b'\x80\0', b'\x40\0', b'\0\1', b'\0\0\0\2\0\1\0\3',
                     b'\0\0\0\2\0\x10\0\2', encoded(['A' * 82]), encoded(['\x01'])]:
            with self.assertRaises(ValueError): c.decode_listing(data)

    def test_all_member_floor_listing_observer(self):
        for name in c.NAMES:
            result = c.check_floor_listing(encoded(floor_lines(name, self.plan)), name, self.plan, datetime.date(2026, 1, 1))
            self.assertEqual(result['verified_members'], 4)

    def test_floor_listing_missing_duplicate_name_date_and_header_refusals(self):
        name = c.NAMES[0]; rows = floor_lines(name, self.plan)
        variants = [rows[:-1], rows + [rows[-1]], [r.replace('1976', '2076') for r in rows],
                    [r.replace('JAN 01, 2026', 'JAN 01, 1999') for r in rows],
                    [r.replace('TASKTWO ', 'WRONG   ') for r in rows]]
        for lines in variants:
            with self.assertRaises(ValueError): c.check_floor_listing(encoded(lines), name, self.plan, datetime.date(2026, 1, 1))

    def test_ledger_requires_normal_readable_records_and_forced_write(self):
        class Fake:
            flags = 0x0428; rows = [bytes(256)]
            def root_file(self, name):
                data = bytearray(256); put(data, 16, self.flags); put(data, 20, 256); return data
            def records(self, name): return self.rows
        f = Fake(); self.assertEqual(ledger_record(f), bytes(256)); f.rows = []
        with self.assertRaises(ValueError): ledger_record(f)
        f.rows = [bytes(256)]; f.flags = 0x0420
        with self.assertRaises(ValueError): ledger_record(f)
        self.assertEqual(ledger_record(f, 'E76COPY'), bytes(256))

    def test_native_ledger_flag_word_uses_aligned_offset_and_ti_msb_bits(self):
        relative, unblocked, forced = 1 << (15 - 5), 1 << (15 - 10), 1 << (15 - 12)
        self.assertEqual(relative | unblocked | forced, 0x0428)
        class NativeShape:
            def root_file(self, name):
                data = bytearray(256); data[16:22] = bytes.fromhex('042801000100'); return data
            def records(self, name): return [bytes(256)]
        self.assertEqual(ledger_record(NativeShape()), bytes(256))

    def test_cli_refuses_existing_evidence_and_automatic_epoch(self):
        script = Path(__file__).with_name('run_dx10_cutover_candidate.py')
        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / 'existing.json'; evidence.write_text('KEEP')
            for fmt in ['original-1900', 'auto']:
                p = subprocess.run([sys.executable, '-B', str(script), '--image', 'missing', '--rom', 'missing', '--evidence', str(evidence), '--source-format', fmt], capture_output=True)
                self.assertEqual(p.returncode, 2); self.assertEqual(evidence.read_text(), 'KEEP')


class FakeFields(GuardedSession):
    def __init__(self, lose):
        self.current = ''; self.clears = 0; self.submitted = 0; self.events = []; self.lose = lose; self.field_retries = 0
        self.term = type('Term', (), {'text': lambda _: '     DATA:' + self.current})()
    def send(self, data, monitor=False, delay=.18):
        if data == b'\x1b[23~': self.current = ''; self.clears += 1
        elif data == b'\r': self.submitted += 1
        elif not self.lose or (self.lose == 'first' and self.clears > 1): self.current += data.decode()
    def pump(self, seconds): pass
    def record(self, kind, value): self.events.append((kind, value))


class FieldSafetyTests(unittest.TestCase):
    def test_echo_mismatch_retypes_field_before_single_submission(self):
        s = FakeFields('first'); s.field('DATA', '>55,>1')
        self.assertEqual(s.submitted, 1); self.assertEqual(s.field_retries, 1); self.assertEqual(s.clears, 2)
        self.assertEqual(s.events[0][0], 'verified_field')

    def test_persistent_echo_mismatch_never_submits(self):
        s = FakeFields('always')
        with self.assertRaises(RuntimeError): s.field('DATA', '>55,>1')
        self.assertEqual(s.submitted, 0)

    def test_fresh_ipl_clock_setup_requires_native_idt_and_sdt(self):
        events = []
        class Clock:
            raw = b'old'
            def command(self, *args): events.append(('command', args))
            def checked_fields(self, values): events.append(('fields', values))
            def send(self, data, **kwargs): events.append(('send', data))
            def enter(self, value): events.append(('enter', value))
            def wait_raw(self, predicate, offset):
                self_checked = predicate(b'THURSDAY, JAN 01, 2026 (1)')
                if not self_checked or predicate(b'THURSDAY, JAN 01, 1926 (1)'): raise AssertionError('Clock observation missing')
                events.append(('verified', offset))
        GuardedSession.initialize_clock(Clock())
        self.assertEqual([e[0] for e in events], ['command', 'fields', 'send', 'enter', 'verified'])
        self.assertEqual(events[1][1], ['2026', 'JAN', '1', '20', '30'])
        self.assertEqual(events[-1], ('verified', 3))

    def test_clock_verification_failure_is_not_ignored(self):
        class FailedClock:
            raw = b''
            def command(self, *args): pass
            def checked_fields(self, values): raise RuntimeError('Clock field failure')
            def send(self, *args, **kwargs): raise AssertionError('Must not proceed')
        with self.assertRaisesRegex(RuntimeError, 'Clock field'): GuardedSession.initialize_clock(FailedClock())

    def test_field_width_and_wrong_form_never_submit(self):
        s = FakeFields(False)
        with self.assertRaises(RuntimeError): s.field('DATA', 'X' * 48)
        with patch('run_dx10_cutover_candidate.time.monotonic', side_effect=[0, 10]):
            with self.assertRaises(RuntimeError): s.checked_fields(['ONE', 'TWO'])
        self.assertEqual(s.submitted, 0)


if __name__ == '__main__': unittest.main()
