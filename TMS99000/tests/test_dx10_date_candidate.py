#!/usr/bin/env python3
"""Synthetic candidate/metadata tests; native execution is a separate trial."""
import unittest
from pathlib import Path
from unittest.mock import patch
import dx10_date_candidate as c
from dx10_image import word


class CandidateTests(unittest.TestCase):
    def test_assembled_footprint(self):
        self.assertEqual(len(c.CODE), 0x25d8 - 0x258a)
        self.assertEqual(c.CODE[-2:], bytes.fromhex('0380'))
        # Independent xas99 cross-check pins the exact reviewed source/artifact.
        self.assertEqual(c.digest(Path(__file__).with_name('tinfo_year_candidate.asm').read_bytes()),
                         'c18ad5273eb7fc230b9a441ea9ef8b4c70f533d8b4cb03fb02a390db53277886')

    def test_address_annotations(self):
        actual = {0x258a + off for off in range(0, len(c.CODE), 2)
                  if 0x2616 <= word(c.CODE, off) <= 0x269c}
        self.assertEqual(actual, c.ADDRESS_WORDS)

    def test_early_branch_target(self):
        self.assertEqual(0x2500 + 2 + 0x54 * 2, 0x25aa)
        self.assertEqual(word(c.CODE, 0x25aa - 0x258a), 0x0606)

    def test_flags_msb_first(self):
        self.assertEqual(c.flags(bytes([0x81, 0x40]), 0, 10),
                         [True, False, False, False, False, False, False, True, False, True])

    def test_flags_bounds(self):
        for offset, count in [(-2, 1), (1, 1), (16, 1)]:
            with self.assertRaises(ValueError): c.flags(b'\0', offset, count)

    def test_native_fields_and_inverse(self):
        edit = {'task': 'IDT', 'address': 0x192e, 'old': '07cf', 'new': '0833',
                'old_relocation': [False], 'new_relocation': [False]}
        f = c.mpi_fields(edit)
        self.assertEqual(f[4:], ['>192E', '>07CF', '>0833', '>0833', 'NO'])
        self.assertEqual(c.mpi_fields(edit, inverse=True)[5:8], ['>0833', '>07CF', '>07CF'])
        self.assertEqual(c.mpi_fields(edit, wrong_checksum=True)[7], '>0832')

    def test_multivalue_xor_and_flags(self):
        edit = {'task': 'TINFO', 'address': 0x258a, 'old': '00000000', 'new': 'c020261a',
                'old_relocation': [False, False], 'new_relocation': [False, True]}
        self.assertEqual(c.mpi_fields(edit)[5:], ['>0000,>0000', '>C020,>261A', '>E63A', 'NO,YES'])

    def test_complete_library_guard(self):
        class WrongImage:
            def records(self): return [b'not an original library']
            def task(self, *args): raise AssertionError('Must reject before inspecting tasks')
        with self.assertRaisesRegex(ValueError, 'complete original'): c.plan(WrongImage())

    def test_fdr_date_full_year_and_seconds_high_bit(self):
        for year in [1989, 1999, 2000, 2026, 2099]:
            for day in [1, 59, 60, 347, 366]:
                for seconds in [0, 65535, 65536, 86399]:
                    for offset in (0x36, 0x3c):
                        fdr = bytearray(256)
                        fdr[offset:offset + 6] = b''.join(x.to_bytes(2, 'big') for x in
                                                       [year, day * 2 + (seconds >> 16), seconds & 65535])
                        self.assertEqual(c.fdr_date(fdr, offset), {'year': year, 'day_of_year': day, 'seconds': seconds})

    def test_fdr_date_bounds(self):
        for fdr, offset in [(b'\0' * 256, 0x35), (b'\0' * 20, 0x36)]:
            with self.assertRaises(ValueError): c.fdr_date(fdr, offset)


if __name__ == '__main__':
    unittest.main()
