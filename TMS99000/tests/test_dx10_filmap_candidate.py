#!/usr/bin/env python3
"""Synthetic FILMAP code/relocation, year-output and bounded observer tests."""
import datetime
from functools import reduce
from operator import xor
import unittest
import dx10_date_candidate as base
import dx10_epoch_candidate as epoch
import dx10_filmap_candidate as candidate
from dx10_image import word
from run_dx10_filmap_candidate import check_listing, listing_bytes


class Synthetic:
    def __init__(self):
        self.code = bytearray(0x1800)
        self.bitmap = bytearray((len(self.code) + 15) // 16)
        self.meta = {'link_origin': 0x10e0, 'first_record': 85, 'length': len(self.code), 'task_id': 56}
        for address, old, _ in candidate.CHANGES:
            off = address - 0x10e0
            self.code[off:off + len(bytes.fromhex(old))] = bytes.fromhex(old)
        self.code[0x2532-0x10e0:0x2536-0x10e0] = bytes.fromhex('06a01050')
        self.code[0x2632-0x10e0:0x2638-0x10e0] = bytes.fromhex('04c004601066')
        for address in [0x2564, 0x25d0, 0x25de]: self.flag(address)

    def flag(self, address):
        bit = (address - 0x10e0) // 2
        self.bitmap[bit // 8] |= 0x80 >> (bit % 8)

    def prior(self, image):
        data = bytes(85 * 256) + bytes(self.code) + bytes(self.bitmap)
        return [], data, {'FILMAP': (bytes(self.code), self.meta, bytes(self.bitmap))}

    def plan(self): return candidate.plan(self, original_plan=self.prior)


class ListingFixture:
    def __init__(self):
        self.adu = 3840
        self.fdr = bytearray(256)
        for pos, value in [(18, 768), (20, 80), (22, 1), (24, 1)]:
            self.fdr[pos:pos + 2] = value.to_bytes(2, 'big')
        self.fdr[66:68] = b'\x01\x05'
        self.set_data(b' FILE MAP OF SYS300.S$PROGA TODAY IS 12:30:00 WEDNESDAY, DEC 13, 1989. '
                      b' F0 F76T0 0AA4 10E0 04 12/13/1989 OVERLAYS:')

    def set_data(self, data):
        self.fdr[40:42] = len(data).to_bytes(2, 'big')
        self.data = bytes(16 + self.adu) + data + bytes(self.adu - len(data))

    def root_file(self, name): return bytes(self.fdr)


def execute_year_tail(year, destination):
    """Small independent semantic executor of the actual new tail words.

    BL R5 is an explicit stub of the unchanged two-digit helper, deliberately
    clobbering R9. This is a host model, NOT native instruction execution.
    """
    regs = [0] * 16
    regs[6], regs[7] = destination, 0
    template = b' 1..'
    output = bytearray(b'?' * (destination + 32))
    pc = 0

    def put(value):
        output[regs[6]] = value; regs[6] += 1

    while pc < 20:
        opcode = word(candidate.CODE, pc); pc += 2
        if opcode == 0xddb7: put(template[regs[7]]); regs[7] += 1
        elif opcode == 0xc251: regs[9] = year
        elif opcode == 0x04c8: regs[8] = 0
        elif opcode == 0x3e20:
            if word(candidate.CODE, pc) != 0x2520: raise AssertionError('Wrong century divisor')
            pc += 2; regs[8], regs[9] = divmod((regs[8] << 16) | regs[9], 100)
        elif opcode == 0xc109: regs[4] = regs[9]
        elif opcode == 0x0695:
            if not 0 <= regs[8] <= 99: raise AssertionError('Helper value outside two digits')
            for c in f'{regs[8]:02d}'.encode(): put(c)
            put(template[regs[7]]); regs[7] += 1; regs[9] = 0xffff
        elif opcode == 0x0606: regs[6] -= 1
        elif opcode == 0xc204: regs[8] = regs[4]
        else: raise AssertionError(f'Unexpected opcode {opcode:04X}')
    return bytes(output[destination:regs[6]]), regs


class FilmapTests(unittest.TestCase):
    def test_same_footprint_and_nine_edits(self):
        fixture = Synthetic(); edits, target, tasks = fixture.plan()
        self.assertEqual(len(candidate.CODE), 28)
        self.assertEqual(len(edits), 9)
        self.assertTrue(all(0 < len(bytes.fromhex(x['new'])) <= 16 for x in edits))
        for x in edits:
            self.assertEqual(len(x['new']), len(x['old']))
            data = bytes.fromhex(x['new'])
            self.assertEqual(x['checksum'], reduce(xor, [word(data, i) for i in range(0, len(data), 2)], 0))

    def test_exact_inverse_and_private_tail_preservation(self):
        fixture = Synthetic(); edits, target, tasks = fixture.plan()
        original = fixture.prior(fixture)[1]
        self.assertEqual(epoch.inverse_target(target, edits, tasks), original)
        self.assertEqual(epoch.inverse_target(target + b'PRIVATE\0\1', edits, tasks), original + b'PRIVATE\0\1')

    def test_exact_relocation_words(self):
        fixture = Synthetic(); edits, target, tasks = fixture.plan()
        for edit in edits:
            self.assertEqual(edit['new_relocation'], [edit['address'] + i * 2 in {0x2396, 0x25cc, 0x25de}
                                                     for i in range(len(edit['new']) // 4)])
        self.assertEqual(edits[0]['old_relocation'], [False] * 6 + [True, False])
        self.assertTrue(edits[1]['new_relocation'][-1])

    def test_old_code_refusal_at_all_changes(self):
        for address, old, _ in candidate.CHANGES:
            fixture = Synthetic(); fixture.code[address - 0x10e0] ^= 1
            with self.assertRaises(ValueError): fixture.plan()

    def test_unreviewed_branch_refused(self):
        fixture = Synthetic(); fixture.code[0x2590-0x10e0:0x2592-0x10e0] = bytes.fromhex('101a')
        with self.assertRaisesRegex(ValueError, 'incoming'): fixture.plan()

    def test_relocated_incoming_pointer_refused(self):
        fixture = Synthetic(); fixture.code[0x2300-0x10e0:0x2302-0x10e0] = bytes.fromhex('25cc'); fixture.flag(0x2300)
        with self.assertRaisesRegex(ValueError, 'relocated pointer'): fixture.plan()

    def test_month_helper_zero_status_contract(self):
        fixture = Synthetic(); fixture.code[0x2633-0x10e0] ^= 1
        with self.assertRaisesRegex(ValueError, 'return contract'): fixture.plan()

    def test_parent_plan_overlap_refused(self):
        fixture = Synthetic()
        def overlap(image):
            edits, data, tasks = fixture.prior(image); data = bytearray(data)
            data[85 * 256 + 0x24e4 - 0x10e0] ^= 1
            return edits, bytes(data), tasks
        with self.assertRaisesRegex(ValueError, 'Overlapping'): candidate.plan(fixture, original_plan=overlap)

    def test_nodate_clear_and_new_exit_target(self):
        replacement = next(new for address, _, new in candidate.CHANGES if address == 0x2562)
        self.assertEqual(replacement[:4], bytes.fromhex('04c01000'))
        self.assertEqual(0x2568 + 2 * (word(replacement, 4) & 255), 0x25d8)
        self.assertEqual(candidate.CODE[20:], bytes.fromhex('ca86fffc04601066'))

    def test_all_124_years_and_both_byte_alignments(self):
        for year in range(1976, 2100):
            for dest in [20, 21]:
                text, regs = execute_year_tail(year, dest)
                self.assertEqual(text, f' {year}.'.encode())
                self.assertEqual(regs[0], 0)

    def test_installed_year_uses_full_decoded_value(self):
        by_address = {a: new for a, _, new in candidate.CHANGES}
        self.assertEqual(by_address[0x2394], bytes.fromhex('c0a01bae1000'))
        self.assertEqual(by_address[0x23a8], b'\0\4')

    def test_date_columns_end_at_80_without_procedure_flag_overlap(self):
        by_address = {a: new for a, _, new in candidate.CHANGES}
        month, day, year = [word(by_address[a], 0) for a in [0x1d14, 0x1d16, 0x1d18]]
        self.assertEqual((month, day, year), (71, 74, 77))
        self.assertGreater(month, 69)
        self.assertEqual(year + 4 - 1, 80)
        self.assertEqual(day, month + 3)
        self.assertEqual(year, day + 3)

    def test_native_listing_shape_and_observed_four_digit_date(self):
        fixture = ListingFixture()
        item = {'target_name': 'F76T0', 'month': 12, 'day': 13, 'year': 1989}
        result = check_listing(fixture, 'M76T0', [item], datetime.date(1989, 12, 13))
        self.assertEqual(result['verified_alias_dates'], {'F76T0': '12/13/1989'})
        data, _ = listing_bytes(fixture, 'M76T0'); self.assertIn(b'OVERLAYS:', data)

    def test_asymmetric_fdr_field_names_match_ti_document(self):
        fixture = ListingFixture()
        # TI939153-9701 pp4-43/44: >36 update, >3C creation.
        for offset, year, day in [(0x36, 2099, 347), (0x3c, 1976, 1)]:
            fixture.fdr[offset:offset + 2] = year.to_bytes(2, 'big')
            fixture.fdr[offset + 2:offset + 4] = (day * 2).to_bytes(2, 'big')
        result = check_listing(fixture, 'M76T0', [], datetime.date(1989, 12, 13))
        self.assertEqual(result['creation']['year'], 1976)
        self.assertEqual(result['update']['year'], 2099)

    def test_listing_shape_eof_and_extent_refusals(self):
        for offset, value in [(18, 256), (20, 81), (40, 768), (24, 30000)]:
            fixture = ListingFixture(); fixture.fdr[offset:offset + 2] = value.to_bytes(2, 'big')
            with self.assertRaises(ValueError): listing_bytes(fixture, 'M76T0')
        fixture = ListingFixture(); fixture.fdr[70:74] = b'\0\1\0\1'
        with self.assertRaisesRegex(ValueError, 'extent'): listing_bytes(fixture, 'M76T0')

    def test_incorrect_header_or_installed_year_refused(self):
        item = {'target_name': 'F76T0', 'month': 12, 'day': 13, 'year': 1989}
        for old, new in [(b', 1989.', b', 1889.'), (b'12/13/1989', b'12/13/0089'), (b'OVERLAYS:', b'NO END!!:')]:
            fixture = ListingFixture(); data, _ = listing_bytes(fixture, 'M76T0'); fixture.set_data(data.replace(old, new))
            with self.assertRaises(ValueError): check_listing(fixture, 'M76T0', [item], datetime.date(1989, 12, 13))

    def test_missing_or_duplicate_alias_refused(self):
        item = {'target_name': 'F76T0', 'month': 12, 'day': 13, 'year': 1989}
        for mode in ['missing', 'duplicate']:
            fixture = ListingFixture(); data, _ = listing_bytes(fixture, 'M76T0')
            fixture.set_data(data.replace(b'F76T0', b'OTHER') if mode == 'missing' else data + b' F76T0')
            with self.assertRaisesRegex(ValueError, 'alias'): check_listing(fixture, 'M76T0', [item], datetime.date(1989, 12, 13))

    def test_uninitialized_header_observation(self):
        fixture = ListingFixture(); fixture.set_data(b'FILE MAP OF SYS300.S$PROGA TODAY IS 00:00:05 OVERLAYS:')
        result = check_listing(fixture, 'M76UN', [])
        self.assertEqual(result['header'], 'TODAY IS 00:00:05')


if __name__ == '__main__':
    unittest.main()
