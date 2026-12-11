"""Inspector regression tests; no serial access or physical GUI required."""
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
spec=importlib.util.spec_from_file_location('inspector_fixed_mux',ROOT/'tools'/'ti990_mux.py')
mux=importlib.util.module_from_spec(spec); spec.loader.exec_module(mux)


class InspectorTests(unittest.TestCase):
    def test_gui_observes_raw_ansi_without_changing_pty_bytes(self):
        fb=mux.TI911FrameBuffer(); raw=b'\x1b[2J\x1b[HHELLO'
        output=mux.prepare_rx_payload(1,raw,{1:fb},ti911=False,inspect=True)
        self.assertEqual(output,raw)
        self.assertTrue(fb.snapshot()[0][0].startswith('HELLO'))

    def test_headless_passthrough_does_not_feed_unused_framebuffer(self):
        fb=mux.TI911FrameBuffer(); raw=b'HELLO'
        self.assertEqual(mux.prepare_rx_payload(1,raw,{1:fb}),raw)
        self.assertEqual(fb.snapshot()[0][0],' '*80)

    def test_translation_output_preserved(self):
        fb=mux.TI911FrameBuffer(); reference=mux.TI911FrameBuffer()
        raw=b'\x0c\x0eHELLO\r\nWORLD'
        reference.feed(raw)
        self.assertEqual(mux.prepare_rx_payload(1,raw,{1:fb},ti911=True,inspect=True),reference.diff_vt102())

    def test_panel_passthrough_unchanged(self):
        raw=b'\x1ePANEL TELEMETRY\x1f\x00'
        self.assertEqual(mux.prepare_rx_payload(0,raw,{1:mux.TI911FrameBuffer()},inspect=True),raw)

    def test_split_ansi_state_persists_with_gui_translation_off(self):
        fb=mux.TI911FrameBuffer(); raw=b'\x1b[2J\x1b[2;4HDX10'
        result=b''.join(mux.prepare_rx_payload(1,bytes((b,)),{1:fb},inspect=True) for b in raw)
        self.assertEqual(result,raw)
        self.assertEqual(fb.snapshot()[0][1][3:7],'DX10')

    def test_all_bytes_preserved_in_raw_gui_path(self):
        raw=bytes(range(256))*2
        self.assertEqual(mux.prepare_rx_payload(1,raw,{1:mux.TI911FrameBuffer()},inspect=True),raw)

if __name__=='__main__':unittest.main(verbosity=2)
