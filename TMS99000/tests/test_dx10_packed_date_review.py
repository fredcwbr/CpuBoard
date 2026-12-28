#!/usr/bin/env python3
"""Synthetic fixtures/arithmetic only; no historical payloads or image writes."""
import calendar
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import dx10_packed_date_review as m


def put(data, pos, value):
    data[pos:pos + 2] = value.to_bytes(2, 'big')


def fixture():
    data = bytearray(88 * 256)
    data[212:230] = m.LAYOUT
    for index, (kind, dr, nr, bitmap, _) in enumerate(m.TABLES):
        data[bitmap] = 0xc0  # reserved ID0 and active ID1
        pos = dr * 256 + 16
        put(data, pos, 8)
        put(data, pos + 2, 0x0100)
        put(data, pos + 4, 85 + index)
        put(data, pos + 8, 0x1000)
        data[nr * 256 + 8:nr * 256 + 16] = kind.upper().encode()[:8].ljust(8, b' ')
        data[(85 + index) * 256:(85 + index) * 256 + 8] = bytes.fromhex('0225f8940a950380')
    return data


class DateTests(unittest.TestCase):
    def test_unknown_preserved_both_ways(self):
        for source in m.FORMATS:
            for target in m.FORMATS:
                self.assertEqual(m.plan_date_conversion(0, source, target), 0)

    def test_all_revised_supported_dates(self):
        count = 0
        for year in range(1976, 2100):
            self.assertEqual(((year - 1976) & 3) == 0, calendar.isleap(year))
            for day in range(1, 366 + calendar.isleap(year)):
                packed = m.encode_date(year, day, 'revised-1976')
                self.assertEqual(m.decode_date(packed, 'revised-1976'), (year, day))
                count += 1
        self.assertEqual(count, 45291)

    def test_all_supported_historical_migrations(self):
        for year in range(1976, 2028):
            for day in range(1, 366 + calendar.isleap(year)):
                original = m.encode_date(year, day, 'original-1900')
                revised = m.plan_date_conversion(original, 'original-1900', 'revised-1976')
                self.assertEqual(m.decode_date(revised, 'revised-1976'), (year, day))
                self.assertEqual(m.plan_date_conversion(revised, 'revised-1976', 'original-1900'), original)

    def test_cannot_detect_epoch_from_word(self):
        original = m.encode_date(1989, 347, 'original-1900')
        self.assertEqual(m.decode_date(original, 'revised-1976'), (2065, 347))
        converted = m.plan_date_conversion(original, 'original-1900', 'revised-1976')
        self.assertEqual(m.decode_date(converted, 'revised-1976'), (1989, 347))

    def test_explicit_format_required_even_for_unknown(self):
        for fmt in [None, 'auto', '1970', '']:
            with self.assertRaises(ValueError): m.decode_date(0, fmt)
            with self.assertRaises(ValueError): m.encode_date(None, None, fmt)

    def test_2100_and_physical_tail_rejected(self):
        for y in range(2100, 2104):
            with self.assertRaises(ValueError): m.encode_date(y, 1, 'revised-1976')
            with self.assertRaises(ValueError): m.decode_date(((y - 1976) << 9) | 1, 'revised-1976')

    def test_legacy_cannot_hold_modern_tail(self):
        for year in [2028, 2099]:
            with self.assertRaises(ValueError): m.encode_date(year, 1, 'original-1900')
            revised = m.encode_date(year, 1, 'revised-1976')
            with self.assertRaises(ValueError): m.plan_date_conversion(revised, 'revised-1976', 'original-1900')

    def test_pre1976_cannot_be_silently_migrated(self):
        for year in [1900, 1950, 1975]:
            original = m.encode_date(year, 1, 'original-1900')
            with self.assertRaises(ValueError): m.plan_date_conversion(original, 'original-1900', 'revised-1976')

    def test_invalid_calendar(self):
        for year, day in [(1976, 0), (1976, 367), (1977, 366), (2099, 366), (1975, 1)]:
            with self.assertRaises(ValueError): m.encode_date(year, day, 'revised-1976')
        for packed in [512, 511, (1 << 9) | 366]:
            with self.assertRaises(ValueError): m.decode_date(packed, 'revised-1976')

    def test_types_and_word_bounds(self):
        for value in [-1, 65536, True, '1', 1.0, None]:
            with self.assertRaises(ValueError): m.decode_date(value, 'original-1900')
        for year, day in [(True, 1), (1976.0, 1), (1976, True), (None, 1), (1976, None)]:
            with self.assertRaises(ValueError): m.encode_date(year, day, 'revised-1976')


class FloorPolicyTests(unittest.TestCase):
    def test_unknown_is_stamped_not_preserved(self):
        self.assertEqual(m.apply_date_floor(None, None), (1976, 1))
        for fmt in m.FORMATS:
            self.assertEqual(m.plan_floor_migration(0, fmt), 0x0001)

    def test_all_original_calendar_dates(self):
        count = 0
        for year in range(1900, 2028):
            for day in range(1, 366 + calendar.isleap(year)):
                old = m.encode_date(year, day, 'original-1900')
                new = m.plan_floor_migration(old, 'original-1900')
                expected = (1976, 1) if year < 1976 else (year, day)
                self.assertEqual(m.decode_date(new, 'revised-1976'), expected)
                count += 1
        self.assertEqual(count, 46751)

    def test_all_revised_dates_are_policy_stable(self):
        count = 0
        for year in range(1976, 2100):
            for day in range(1, 366 + calendar.isleap(year)):
                packed = m.encode_date(year, day, 'revised-1976')
                self.assertEqual(m.plan_floor_migration(packed, 'revised-1976'), packed)
                count += 1
        self.assertEqual(count, 45291)

    def test_boundary_and_requested_years(self):
        for source, expected in [((1975, 365), (1976, 1)), ((1976, 1), (1976, 1)),
                                 ((1976, 2), (1976, 2)), ((1989, 347), (1989, 347)),
                                 ((1999, 347), (1999, 347)), ((2000, 60), (2000, 60)),
                                 ((2026, 1), (2026, 1)), ((2099, 365), (2099, 365))]:
            self.assertEqual(m.apply_date_floor(*source), expected)
        old = m.encode_date(1989, 347, 'original-1900')
        self.assertEqual(m.plan_floor_migration(old, 'original-1900'), 0x1b5b)

    def test_invalid_and_unsupported_dates_not_clamped(self):
        for value in [(1975, 366), (1976, 0), (1976, 367), (2100, 1), (0, 0), (True, 1)]:
            with self.assertRaises(ValueError): m.apply_date_floor(*value)
        for value in [512, 511, ((2100 - 1976) << 9) | 1]:
            with self.assertRaises(ValueError): m.plan_floor_migration(value, 'revised-1976')

    def test_source_format_still_explicit(self):
        for fmt in [None, 'auto', '']:
            with self.assertRaises(ValueError): m.plan_floor_migration(0, fmt)
        for packed in [-1, 65536, True, '0']:
            with self.assertRaises(ValueError): m.plan_floor_migration(packed, 'original-1900')

    def test_full_year_policy_and_incomplete_unknown(self):
        # Calendar policy can describe earlier full-year file dates too;
        # this is NOT an implementation of native FDR timestamp conversion.
        for year in [1, 1600, 1899]:
            self.assertEqual(m.apply_date_floor(year, 1), (1976, 1))
        for value in [(None, 1), (1976, None), (1976.0, 1), (1976, True)]:
            with self.assertRaises(ValueError): m.apply_date_floor(*value)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture()

    def test_three_types_and_no_mutation(self):
        before = bytes(self.data)
        result = m.inventory(self.data, m.digest(self.data))
        self.assertEqual(result['active_counts'], {'task': 1, 'procedure': 1, 'overlay': 1})
        self.assertEqual(result['date_word_counts'], {'0000': 3})
        self.assertEqual(len(result['epoch_arithmetic_candidates']), 3)
        self.assertEqual(result['unused_flag_nonzero_count'], 0)
        self.assertEqual(self.data, before)

    def test_hash_refusal(self):
        with self.assertRaisesRegex(ValueError, 'SHA256'): m.inventory(self.data, '0' * 64)

    def test_truncation(self):
        for data in [self.data[:-1], self.data[:84 * 256]]:
            with self.assertRaises(ValueError): m.inventory(data)

    def test_layout_refusal(self):
        self.data[212] = 0
        with self.assertRaisesRegex(ValueError, 'layout'): m.inventory(self.data)

    def test_bitmap_mismatch(self):
        self.data[0x54] = 0x80
        with self.assertRaisesRegex(ValueError, 'disagreement'): m.inventory(self.data)

    def test_zero_bitmap_reserved(self):
        self.data[0x54] = 0x40
        with self.assertRaisesRegex(ValueError, 'ID-zero'): m.inventory(self.data)

    def test_zero_descriptor_reserved(self):
        put(self.data, 9 * 256, 2)
        with self.assertRaisesRegex(ValueError, 'ID-zero'): m.inventory(self.data)

    def test_name_refusal(self):
        self.data[264] = 0
        with self.assertRaisesRegex(ValueError, 'name'): m.inventory(self.data)

    def test_extent_refusal(self):
        for first, length in [(84, 8), (88, 8), (85, 0), (87, 300)]:
            data = bytearray(self.data)
            put(data, 9 * 256 + 16, length)
            put(data, 9 * 256 + 20, first)
            with self.assertRaisesRegex(ValueError, 'outside'): m.inventory(data)

    def test_overlap_refusal(self):
        put(self.data, 33 * 256 + 20, 85)
        with self.assertRaisesRegex(ValueError, 'Overlapping'): m.inventory(self.data)

    def test_reserved_is_reported_not_allocated(self):
        put(self.data, 9 * 256 + 18, 0x0101)
        self.data[230] = 1
        report = m.inventory(self.data)
        self.assertEqual(report['unused_flag_nonzero_count'], 1)
        self.assertEqual(report['record_zero_reserved_nonzero_offsets'], [230])


class RunnerGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bad = self.root / 'wrong.gz'
        self.bad.write_bytes(b'not original media')
        self.output = self.root / 'report.json'
        self.runner = Path(__file__).with_name('run_dx10_copy_date_probe.py')

    def run_guard(self, extra=None, output=None):
        return subprocess.run([sys.executable, '-B', str(self.runner), '--image', str(self.bad),
                               '--rom', str(self.root / 'absent.rom'), '--evidence',
                               str(output or self.output), *(extra or [])], capture_output=True, text=True)

    def test_native_bad_hash_before_missing_rom_or_host(self):
        result = self.run_guard()
        self.assertEqual(result.returncode, 2)
        self.assertIn('Pinned image/ROM guard failed', result.stderr)
        self.assertFalse(self.output.exists())

    def test_native_no_evidence_overwrite(self):
        self.output.write_text('KEEP')
        result = self.run_guard()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.output.read_text(), 'KEEP')

    def test_native_port_refusal(self):
        for port in ['1023', '65533']:
            result = self.run_guard(['--base-port', port])
            self.assertEqual(result.returncode, 2)
            self.assertIn('Invalid port', result.stderr)
            self.assertFalse(self.output.exists())

    def test_native_source_project_evidence_refusal(self):
        import run_media_boot as boot
        output = boot.PROJECT / 'test-MUST-NOT-BE-CREATED.json'
        self.assertFalse(output.exists())
        result = self.run_guard(output=output)
        self.assertEqual(result.returncode, 2)
        self.assertIn('outside source project', result.stderr)
        self.assertFalse(output.exists())

    def test_inventory_bad_input_and_overwrite_refusal(self):
        command = [sys.executable, '-B', str(Path(m.__file__)), '--input', str(self.bad),
                   '--evidence', str(self.output)]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('SHA256 mismatch', result.stderr)
        self.assertFalse(self.output.exists())
        self.output.write_text('KEEP')
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('already exists', result.stderr)
        self.assertEqual(self.output.read_text(), 'KEEP')


if __name__ == '__main__':
    unittest.main()
