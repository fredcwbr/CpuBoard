#!/usr/bin/env python3
"""Synthetic inspector guard tests; no historical software required."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import dx10_image as m


def put(data, pos, value, width=2):
    data[pos:pos + width] = value.to_bytes(width, 'big')


class InspectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'fixture.dsk'
        self.data = bytearray(16 + 150 * 256)
        self.data[:16] = m.HEADER
        self.data[16:24] = b'SYS300  '
        put(self.data, 16 + 64, 1)
        put(self.data, 16 + 68, 15)
        put(self.data, 16 + 15 * 256, 1)
        f = 16 + 16 * 256
        self.f = f
        self.data[f + 4:f + 12] = b'S$PROGA '
        put(self.data, f + 18, 256)
        put(self.data, f + 22, 3)
        put(self.data, f + 24, 2)
        put(self.data, f + 36, 30, 4)
        self.data[f + 66:f + 68] = bytes([1, 15])
        self.descriptor = 16 + (30 + 10) * 256 + 9 * 16
        put(self.data, self.descriptor, 4)
        put(self.data, self.descriptor + 4, 25)
        put(self.data, self.descriptor + 8, 0x1200)
        self.data[16 + 55 * 256:16 + 55 * 256 + 4] = b'ABCD'

    def load(self, **kwargs):
        self.path.write_bytes(self.data)
        sha = hashlib.sha256(self.data).hexdigest()
        with patch.object(m, 'SIZE', len(self.data)):
            return m.Image(self.path, kwargs.get('sha', sha), kwargs.get('label', 'SYS300'))

    def test_task_and_origin(self):
        data, meta = self.load().task(25)
        self.assertEqual(data, b'ABCD')
        self.assertEqual(meta['link_origin'], 0x1200)
        self.assertEqual(meta['length'], 4)

    def test_hash_refusal(self):
        with self.assertRaisesRegex(ValueError, 'SHA256'): self.load(sha='0' * 64)

    def test_label_refusal(self):
        with self.assertRaisesRegex(ValueError, 'label'): self.load(label='SYSBACK')

    def test_header_refusal(self):
        self.data[0] ^= 1
        with self.assertRaisesRegex(ValueError, 'container'): self.load()

    def test_geometry_refusal(self):
        put(self.data, 16 + 68, 16)
        with self.assertRaisesRegex(ValueError, 'geometry'): self.load()

    def test_sector_bounds(self):
        image = self.load()
        for index in [-1, 150]:
            with self.assertRaises(ValueError): image.sector(index)

    def test_member_absent(self):
        with self.assertRaisesRegex(ValueError, 'Missing'): self.load().root_file('ABSENT')

    def test_unsupported_records(self):
        self.data[self.f + 67] = 14
        with self.assertRaisesRegex(ValueError, 'record allocation'): self.load().records()

    def test_extent_bounds(self):
        put(self.data, self.f + 24, 100)
        with self.assertRaisesRegex(ValueError, 'Extent'): self.load().records()

    def test_extent_overlap(self):
        put(self.data, self.f + 70, 1)
        put(self.data, self.f + 72, 3)
        with self.assertRaisesRegex(ValueError, 'Overlapping'): self.load().records()

    def test_extent_hole(self):
        put(self.data, self.f + 74, 1)
        put(self.data, self.f + 76, 7)
        with self.assertRaisesRegex(ValueError, 'Non-contiguous'): self.load().records()

    def test_eof_bounds(self):
        put(self.data, self.f + 36, 100, 4)
        with self.assertRaisesRegex(ValueError, 'Record count'): self.load().records()

    def test_partial_bounds(self):
        put(self.data, self.f + 40, 257)
        with self.assertRaisesRegex(ValueError, 'partial'): self.load().records()

    def test_bad_task_id(self):
        image = self.load()
        for task in [-1, 256, 'IDT']:
            with self.assertRaises(ValueError): image.task(task)

    def test_task_bounds(self):
        put(self.data, self.descriptor + 4, 30)
        with self.assertRaisesRegex(ValueError, 'Task extent'): self.load().task(25)

    def test_task_hash(self):
        with self.assertRaisesRegex(ValueError, 'Task SHA256'): self.load().task(25, '0' * 64)

    def test_words(self):
        self.assertEqual(m.bounded_words(b'ABCD', 0, 2), ['4142', '4344'])

    def test_word_bounds(self):
        for offset, count in [(-2, 1), (1, 1), (0, 0), (0, 33), (4, 1)]:
            with self.assertRaises(ValueError): m.bounded_words(b'ABCD', offset, count)


if __name__ == '__main__':
    unittest.main()
