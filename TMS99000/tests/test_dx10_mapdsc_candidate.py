#!/usr/bin/env python3
"""Synthetic MD active-path, FDR field semantics and output-observer tests."""
import datetime
from functools import reduce
from operator import xor
import unittest
from unittest.mock import patch
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
import dx10_filmap_candidate as mpf
import dx10_mapdsc_candidate as candidate
from dx10_image import word
from run_dx10_mapdsc_candidate import observe_stamp, check_md
from test_dx10_filmap_candidate import ListingFixture


class Synthetic:
    def __init__(self):
        self.code = bytearray(0x2200)
        self.bitmap = bytearray((len(self.code) + 15) // 16)
        self.meta = {'task_id': 0x22, 'link_origin': 0x10e0, 'first_record': 85, 'length': len(self.code)}
        for address, old, _ in candidate.CHANGES:
            self.put(address, bytes.fromhex(old))
        for address, data in [(0x2af6, '06a01050'), (0x2bf6, '04c004601066'),
                              (0x2850, '06a02c06'), (0x29e6, '06a02c06'),
                              (0x2840, '0201003d'), (0x29cc, '02010035')]: self.put(address, bytes.fromhex(data))
        for address in [0x2b94, 0x2ba2, 0x2b28, 0x2c58]: self.flag(address)

    def put(self, address, data):
        self.code[address - 0x10e0:address - 0x10e0 + len(data)] = data

    def flag(self, address):
        bit = (address - 0x10e0) // 2; self.bitmap[bit // 8] |= 0x80 >> (bit % 8)

    def task(self, ident, sha):
        if ident != 0x22 or base.digest(self.code) != sha: raise ValueError('SHA/ID guard')
        return bytes(self.code), self.meta

    def prior(self, image):
        data = bytes(85 * 256) + bytes(self.code) + bytes(self.bitmap)
        return [], data, {}

    def records(self):
        data = self.prior(self)[1]
        return [data[i:i + 256] for i in range(0, len(data), 256)]

    def plan(self, pin=None, parent=None):
        pin = pin or (0x22, 0x10e0, base.digest(self.code), base.digest(self.bitmap))
        with patch.object(candidate, 'PIN', pin):
            return candidate.plan(self, original_plan=parent or self.prior)


def listing_fixture(long_form):
    fixture = ListingFixture()
    data = (b'DISK MAP OF SYS300.F07T0 TODAY IS 20:30:30 SUNDAY, DEC 13, 2099. LAST UPDATE '
            b'F07T0 S 182 3 3 12/13/2099\x01\x04 20:30: 4')
    if long_form: data += b' ALLOC: PRI=3 ' + bytes(b' ' * 110) + b' CREATED  1/ 1/1976\x01\x04 20:30: 7'
    fixture.set_data(data)
    expected = {'update': {'year': 2099, 'day_of_year': 347, 'seconds': 73804},
                'creation': {'year': 1976, 'day_of_year': 1, 'seconds': 73807}}
    return fixture, expected


class MapdscTests(unittest.TestCase):
    def test_header_algorithm_identical_except_divisor_address(self):
        self.assertEqual(len(candidate.CODE), 28)
        self.assertEqual(candidate.CODE[:8], mpf.CODE[:8]); self.assertEqual(candidate.CODE[10:], mpf.CODE[10:])
        self.assertEqual(word(candidate.CODE, 8), 0x2ae4)

    def test_five_native_edits_and_word_checksums(self):
        edits, _, _ = Synthetic().plan()
        self.assertEqual(len(edits), 5)
        for edit in edits:
            data = bytes.fromhex(edit['new'])
            self.assertEqual(len(edit['old']), len(edit['new'])); self.assertLessEqual(len(data), 16)
            self.assertEqual(edit['checksum'], reduce(xor, [word(data, i) for i in range(0, len(data), 2)], 0))

    def test_exact_code_inverse(self):
        fixture = Synthetic(); edits, target, tasks = fixture.plan()
        self.assertEqual(epoch.inverse_target(target, edits, tasks), fixture.prior(fixture)[1])

    def test_fdr_division_relocation_removed_common_return_retained(self):
        edits, _, _ = Synthetic().plan()
        self.assertEqual(edits[-1]['address'], 0x2c56)
        self.assertEqual(edits[-1]['old_relocation'], [False, True])
        self.assertEqual(edits[-1]['new_relocation'], [False, False])
        self.assertTrue(edits[1]['new_relocation'][-1])

    def test_full_member_hash_refusal(self):
        with self.assertRaisesRegex(ValueError, 'SHA'): Synthetic().plan(pin=(0x22, 0x10e0, '0' * 64, '0' * 64))

    def test_old_code_boundary_refusals(self):
        for address, _, _ in candidate.CHANGES:
            fixture = Synthetic(); fixture.code[address - 0x10e0] ^= 1
            with self.assertRaises(ValueError): fixture.plan()

    def test_unreviewed_incoming_branch_refusal(self):
        fixture = Synthetic(); fixture.put(0x2b60, bytes.fromhex('1014'))
        with self.assertRaisesRegex(ValueError, 'incoming branch'): fixture.plan()

    def test_incoming_relocated_pointer_refusal(self):
        fixture = Synthetic(); fixture.put(0x2900, bytes.fromhex('2b90')); fixture.flag(0x2900)
        with self.assertRaisesRegex(ValueError, 'relocated pointer'): fixture.plan()

    def test_origin_and_bitmap_guards(self):
        fixture = Synthetic(); pin = (0x22, 0x10e2, base.digest(fixture.code), base.digest(fixture.bitmap))
        with self.assertRaisesRegex(ValueError, 'origin/bitmap'): fixture.plan(pin=pin)
        pin = (0x22, 0x10e0, base.digest(fixture.code), '0' * 64)
        with self.assertRaisesRegex(ValueError, 'origin/bitmap'): fixture.plan(pin=pin)

    def test_caller_status_and_column_guards(self):
        for address in [0x2bf6, 0x2850, 0x29e6, 0x2840, 0x29cc]:
            fixture = Synthetic(); fixture.code[address - 0x10e0 + 1] ^= 1
            with self.assertRaisesRegex(ValueError, 'caller/status/80-column'): fixture.plan()

    def test_parent_overlap_refused(self):
        fixture = Synthetic()
        def parent(image):
            edits, data, tasks = fixture.prior(image); data = bytearray(data)
            data[85 * 256 + 0x2aa8 - 0x10e0] ^= 1
            return edits, data, tasks
        with self.assertRaisesRegex(ValueError, 'Overlapping'): fixture.plan(parent=parent)

    def test_asymmetric_fdr_offsets_and_high_seconds_bit(self):
        fdr = bytearray(256)
        for offset, year, day, seconds in [(0x36, 2099, 347, 73804), (0x3c, 1976, 1, 73807)]:
            fdr[offset:offset + 2] = year.to_bytes(2, 'big')
            fdr[offset + 2:offset + 4] = (day * 2 + (seconds >> 16)).to_bytes(2, 'big')
            fdr[offset + 4:offset + 6] = (seconds & 65535).to_bytes(2, 'big')
        dates = candidate.fdr_dates(fdr)
        self.assertEqual(dates['update'], {'year': 2099, 'day_of_year': 347, 'seconds': 73804})
        self.assertEqual(dates['creation'], {'year': 1976, 'day_of_year': 1, 'seconds': 73807})

    def test_observed_leap_date_and_padding(self):
        self.assertEqual(observe_stamp(b' 2/29/2000\x01\x04 20:30: 7'), {'year': 2000, 'day_of_year': 60, 'seconds': 73807})
        for value in [b'2/29/2001 20:30:07', b'2/30/2000 20:30:07', b'1/1/99 20:30:07', b'1/1/1999 25:30:07', b'1/1/1999 20:60:07']:
            with self.assertRaises(ValueError): observe_stamp(value)

    def test_native_short_and_long_observations(self):
        for long_form in [False, True]:
            fixture, expected = listing_fixture(long_form)
            result = check_md(fixture, 'MAP', 'F07T0', expected, datetime.date(2099, 12, 13), long_form)
            self.assertEqual(result['observed_update'], expected['update'])
            self.assertEqual(result['observed_creation'], expected['creation'] if long_form else None)

    def test_header_and_date_mismatches_refused(self):
        for old, new in [(b', 2099.', b', 1999.'), (b'12/13/2099', b'12/13/1999'), (b'1/ 1/1976', b'1/ 1/2076')]:
            fixture, expected = listing_fixture(True)
            from run_dx10_filmap_candidate import listing_bytes
            data, _ = listing_bytes(fixture, 'MAP'); fixture.set_data(data.replace(old, new))
            with self.assertRaises(ValueError): check_md(fixture, 'MAP', 'F07T0', expected, datetime.date(2099, 12, 13), True)

    def test_short_long_and_duplicate_target_refusals(self):
        fixture, expected = listing_fixture(False)
        with self.assertRaisesRegex(ValueError, 'long-form'): check_md(fixture, 'MAP', 'F07T0', expected, datetime.date(2099, 12, 13), True)
        fixture, expected = listing_fixture(True)
        with self.assertRaisesRegex(ValueError, 'Short-form'): check_md(fixture, 'MAP', 'F07T0', expected, datetime.date(2099, 12, 13), False)

    def test_new_twenty_character_date_time_fits_existing_columns(self):
        self.assertEqual(2 + 1 + 2 + 1 + 4 + 2 + 8, 20)
        self.assertEqual(61 + 20 - 1, 80)
        self.assertEqual(53 + len('CREATED '), 61)
        self.assertEqual(candidate.CHANGES[-1][2], bytes.fromhex('02030004'))


if __name__ == '__main__':
    unittest.main()
