#!/usr/bin/env python3
"""Synthetic epoch plan/inverse and pre-host refusal checks; no guest payloads."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import dx10_date_candidate as base
import dx10_epoch_candidate as e


class Synthetic:
    def __init__(self):
        self.data = bytearray(160 * 256)
        self.items = {}
        for name, ident, origin, first, length, offset, old in [
                ('TINFO', 131, 0x1220, 85, 0x1400, 0x12de, 0x07b9),
                ('PF$LIN', 9, 0xc000, 110, 0xe00, 0xdac, 0xf894),
                ('FILMAP', 56, 0x10e0, 130, 0x1300, 0x1260, 0x076c)]:
            code = bytearray(length)
            code[offset:offset + 2] = old.to_bytes(2, 'big')
            bitmap = bytes((length + 15) // 16)
            meta = {'task_id': ident, 'link_origin': origin, 'first_record': first,
                    'length': length, 'descriptor_hex': '00' * 16}
            self.items[name] = (bytes(code), meta, bitmap)
            start = first * 256
            self.data[start:start + length] = code
        self.pins = {n: (v[1]['task_id'], v[1]['link_origin'], base.digest(v[0]), base.digest(v[2]))
                     for n, v in self.items.items() if n != 'TINFO'}

    def records(self):
        return [bytes(self.data[i:i + 256]) for i in range(0, len(self.data), 256)]

    def task(self, ident, sha):
        code, meta, _ = next(v for v in self.items.values() if v[1]['task_id'] == ident)
        if base.digest(code) != sha:
            raise ValueError('Pinned SHA mismatch')
        return code, meta

    def prior(self, image):
        return [], bytes(self.data), {'TINFO': self.items['TINFO']}

    def plan(self):
        with patch.dict(e.PINS, self.pins):
            return e.plan(self, original_plan=self.prior)


class EpochTests(unittest.TestCase):
    def setUp(self):
        self.image = Synthetic()

    def test_native_addresses_and_constants(self):
        self.assertEqual(e.EXTRA, [('TINFO', 0x24fe, 1977, 1976),
                                   ('PF$LIN', 0xcdac, (65536 - 1900), (65536 - 1976)),
                                   ('FILMAP', 0x2340, 1900, 1976)])

    def test_only_three_words_change_and_exact_inverse(self):
        original = bytes(self.image.data)
        edits, target, tasks = self.image.plan()
        self.assertEqual(len(edits), 3)
        allowed = set()
        for edit in edits:
            meta = tasks[edit['task']][1]
            pos = meta['first_record'] * 256 + edit['offset']
            allowed.update([pos, pos + 1])
            self.assertEqual(edit['old_relocation'], [False])
            self.assertEqual(edit['new_relocation'], [False])
        self.assertTrue(all(a == b or i in allowed for i, (a, b) in enumerate(zip(original, target))))
        self.assertEqual(e.inverse_target(target, edits, tasks), original)
        self.assertEqual(bytes(self.image.data), original)

    def test_whole_member_sha_guard(self):
        ident, origin, _, bm = self.image.pins['PF$LIN']
        self.image.pins['PF$LIN'] = ident, origin, '0' * 64, bm
        with self.assertRaisesRegex(ValueError, 'SHA'): self.image.plan()

    def test_origin_and_bitmap_guards(self):
        for field, bad in [(1, 0xc002), (3, '0' * 64)]:
            image = Synthetic()
            pin = list(image.pins['PF$LIN']); pin[field] = bad
            image.pins['PF$LIN'] = tuple(pin)
            with self.assertRaisesRegex(ValueError, 'origin/bitmap'): image.plan()

    def test_old_operand_guard(self):
        code, meta, bitmap = self.image.items['TINFO']
        code = bytearray(code); code[0x12de:0x12e0] = b'\0\0'
        self.image.items['TINFO'] = bytes(code), meta, bitmap
        with self.assertRaisesRegex(ValueError, 'operand'): self.image.plan()

    def test_constant_relocation_refusal(self):
        code, meta, bitmap = self.image.items['TINFO']
        bitmap = bytearray(bitmap); bit = 0x12de // 2
        bitmap[bit // 8] |= 0x80 >> (bit % 8)
        self.image.items['TINFO'] = code, meta, bytes(bitmap)
        with self.assertRaisesRegex(ValueError, 'relocatable'): self.image.plan()

    def test_overlap_refusal(self):
        meta = self.image.items['TINFO'][1]
        p = meta['first_record'] * 256 + 0x12de
        self.image.data[p:p + 2] = b'\0\0'
        with self.assertRaisesRegex(ValueError, 'Overlapping'): self.image.plan()

    def test_inverse_guard_and_preserved_private_tail(self):
        edits, target, tasks = self.image.plan()
        tail = b'PRIVATE-DATE\0\1'
        self.assertEqual(e.inverse_target(target + tail, edits, tasks), bytes(self.image.data) + tail)
        data = bytearray(target)
        edit = edits[-1]; meta = tasks[edit['task']][1]
        pos = meta['first_record'] * 256 + edit['offset']; data[pos] ^= 1
        with self.assertRaisesRegex(ValueError, 'code guard'): e.inverse_target(data, edits, tasks)

    def test_original_library_guard_before_extra_tasks(self):
        class Wrong:
            def records(self): return [b'wrong library']
            def task(self, *args): raise AssertionError('Must refuse first')
        with self.assertRaisesRegex(ValueError, 'complete original'): e.plan(Wrong())

    def test_native_cli_bad_hash_and_port_refuse_before_rom(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); image = root / 'bad.gz'; image.write_bytes(b'bad')
            output = root / 'out.json'
            cmd = [sys.executable, '-B', str(Path(__file__).with_name('run_dx10_epoch_candidate.py')),
                   '--image', str(image), '--rom', str(root / 'absent.rom'), '--evidence', str(output)]
            for extra, text in [([], 'Pinned image/ROM'), (['--base-port', '65521'], 'Invalid port')]:
                r = subprocess.run(cmd + extra, capture_output=True, text=True)
                self.assertEqual(r.returncode, 2); self.assertIn(text, r.stderr)
                self.assertFalse(output.exists())

    def test_native_cli_existing_evidence_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); output = root / 'out.json'; output.write_text('KEEP')
            cmd = [sys.executable, '-B', str(Path(__file__).with_name('run_dx10_epoch_candidate.py')),
                   '--image', str(root / 'absent.gz'), '--rom', str(root / 'absent.rom'), '--evidence', str(output)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2); self.assertIn('NEW', r.stderr)
            self.assertEqual(output.read_text(), 'KEEP')


if __name__ == '__main__':
    unittest.main()
