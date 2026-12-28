#!/usr/bin/env python3
"""Observation-renderer tests; no emulator, ROM, media or sockets required.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
"""
import unittest
from run_media_boot import Terminal


class TerminalTests(unittest.TestCase):
    def test_delayed_wrap(self):
        t = Terminal(); t.feed(b'A' * 80 + b'B')
        self.assertEqual(''.join(t.rows[0]), 'A' * 80)
        self.assertEqual(t.rows[1][0], 'B')
        self.assertEqual((t.y, t.x), (1, 1))

    def test_crlf(self):
        t = Terminal(); t.feed(b'ABC\r\nDEF')
        self.assertEqual(t.text().splitlines()[:2], ['ABC', 'DEF'])

    def test_absolute_cursor(self):
        t = Terminal(); t.feed(b'\x1b[24;80HZ')
        self.assertEqual(t.rows[23][79], 'Z')
        t.feed(b'\x1b[99;99HY')
        self.assertEqual(t.rows[23][79], 'Y')

    def test_clear_line_and_screen(self):
        t = Terminal(); t.feed(b'ABCDEFG\x1b[1;4H\x1b[K')
        self.assertEqual(t.text().splitlines()[0], 'ABC')
        t.feed(b'\x1b[2J')
        self.assertTrue(all(not line for line in t.text().split('\n')))

    def test_save_restore(self):
        t = Terminal(); t.feed(b'\x1b[4;5H\x1b[s\x1b[8;9H\x1b[uX')
        self.assertEqual(t.rows[3][4], 'X')

    def test_bottom_scroll(self):
        t = Terminal(); t.feed(b'TOP\x1b[24;1HLAST\r\nNEW')
        self.assertNotIn('TOP', t.text())
        self.assertEqual(t.text().splitlines()[-2:], ['LAST', 'NEW'])


if __name__ == '__main__':
    unittest.main()
