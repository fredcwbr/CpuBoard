"""Offline CPU-assisted & xas99 tests for Option A (lp01-framed-eoj/1) D300C extension.
Exercises the real D300C dispatch table AND real ring-buffer enqueue loop (>603C..>606E),
including 140-byte ring-buffer full-pause/drain/resume with DLE (>10) on every boundary.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import patch
import option_a
from harness import CPU

XAS99 = Path(os.environ.get('XAS99', str(Path(__file__).resolve().parents[3] / 'xdt99/xas99.py')))


class D300CRingRunner:
    """Runs real D300C dispatch + ring-buffer enqueue loop (>603C..>606E) in TMS99000 CPU."""
    def __init__(self, enable=1, cb=0x09F6):
        self.cb = cb
        self.pkt = option_a.build_d300c_option_a(enable=enable, cb=cb)
        f = patch.load_fixtures()['modules']['D300C']
        self.img = option_a.apply_d300c_option_a(bytes.fromhex(f['hex']), self.pkt)
        self.c = CPU()
        self.c.put(option_a.D300C_ORIGIN, self.img)
        self.c.wp(0x2000)
        # Initialize LP01 DCB extension at `cb` (mirrors real D300 >09F6):
        #   +04: ring count = 0
        #   +06: read ptr   = cb + 0x0E
        #   +08: write ptr  = cb + 0x0E
        #   +0A: ring size  = 0x008C (140 bytes)
        #   +0C: done flag  = 0
        self.ring_base = cb + 0x0E
        self.ring_size = 0x008C
        self.c.ww(cb + 0x04, 0)
        self.c.ww(cb + 0x06, self.ring_base)
        self.c.ww(cb + 0x08, self.ring_base)
        self.c.ww(cb + 0x0A, self.ring_size)
        self.c.ww(cb + 0x0C, 0)

    def _drain_ring(self, cb):
        """Simulate CRU draining the ring buffer completely."""
        cnt = self.c.rw(cb + 0x04)
        rptr = self.c.rw(cb + 0x06)
        rbase = cb + 0x0E
        rsize = self.c.rw(cb + 0x0A)
        rend = rbase + rsize
        out = bytearray()
        for _ in range(cnt):
            if rptr >= rend:
                rptr -= rsize
            out.append(self.c.m[rptr])
            rptr += 1
        if rptr >= rend:
            rptr -= rsize
        self.c.ww(cb + 0x04, 0)
        self.c.ww(cb + 0x06, rptr)
        return bytes(out)

    def run_op(self, op, data=b'', cb=None):
        cb = self.cb if cb is None else cb
        c = self.c
        if cb != self.cb:
            # initialize alternate CB ring buffer
            c.ww(cb + 0x04, 0)
            c.ww(cb + 0x06, cb + 0x0E)
            c.ww(cb + 0x08, cb + 0x0E)
            c.ww(cb + 0x0A, 0x008C)
            c.ww(cb + 0x0C, 0)
        c.ww(cb + 0x0C, 0)
        # Put caller PRB at >3000 and caller data buffer at >3200
        prb = 0x3000
        buf = 0x3200
        if data:
            c.put(buf, data)
        c.ww(prb + 4, buf)
        c.ww(prb + 8, len(data))

        c.setreg(1, prb)
        c.setreg(4, cb)
        c.setreg(5, 0)
        c.setreg(6, 0x6294)  # idle coroutine PC of D300C (>5F54 + >0340)
        c.setreg(7, option_a.D300C_ORIGIN + 0x6A)
        c.pc = c.rw(option_a.D300C_ORIGIN + 0x1E + 2 * op)

        emitted = bytearray()
        for _ in range(200000):
            if c.pc == 0x6070:
                # Reached >6070 (after ring-buffer enqueue saved R9 into @>0008(R4))
                # Drain whatever is in the ring buffer!
                emitted.extend(self._drain_ring(cb))
                if c.reg(5) == 0 and c.rw(cb + 0x0C) == 0xFFFF:
                    return bytes(emitted)
                # Otherwise simulate interrupt-driven continuation at >603C!
                c.pc = 0x603C
                continue
            if c.pc == 0x6014:
                # Zero-length write exits to >6014 (VCONC >5CD4)
                return bytes(emitted)
            c.step()
        raise RuntimeError(f'D300C op {op} did not finish; pc=>{c.pc:04X} r5={c.reg(5)}')


def decode_option_a(raw: bytes):
    """Reference decoder for lp01-framed-eoj/1."""
    events = []
    data_buf = bytearray()
    i = 0
    n = len(raw)
    in_close = False
    close_buf = bytearray()
    while i < n:
        b = raw[i]
        i += 1
        if b == 0x10:
            if i >= n:
                raise ValueError('truncated DLE')
            tag = raw[i]
            i += 1
            if tag == 0x10:
                (close_buf if in_close else data_buf).append(0x10)
            elif tag == 0x4F:  # OPEN
                if data_buf:
                    events.append(('DATA', bytes(data_buf))); data_buf.clear()
                # Next 2 bytes are preserved OPEN CR CR
                events.append(('OPEN', raw[i:i+2]))
                i += 2
            elif tag == 0x45:  # EOJ
                if data_buf:
                    events.append(('DATA', bytes(data_buf))); data_buf.clear()
                events.append(('EOJ', b''))
            elif tag == 0x43:  # CLOSE start
                if data_buf:
                    events.append(('DATA', bytes(data_buf))); data_buf.clear()
                in_close = True
                close_buf.clear()
            elif tag == 0x5A:  # CLOSE end
                if not in_close:
                    raise ValueError('DLE Z outside CLOSE')
                events.append(('CLOSE', bytes(close_buf)))
                close_buf.clear()
                in_close = False
            else:
                raise ValueError(f'unknown DLE tag >{tag:02X}')
        else:
            (close_buf if in_close else data_buf).append(b)
    if data_buf:
        events.append(('DATA', bytes(data_buf)))
    return events


class TestOptionAD300C(unittest.TestCase):
    def test_xas99_cross_assembly_and_relocation(self):
        if not XAS99.exists():
            self.skipTest(f'xas99.py not found at {XAS99}; install xdt99 (https://github.com/endlos99/xdt99) or set XAS99')
        with tempfile.TemporaryDirectory(prefix='option-a-xas-') as tmp:
            tmp = Path(tmp)
            src = tmp / 'd300c_opt_a.asm'
            obj = tmp / 'd300c_opt_a.obj'
            src.write_text(option_a.build_d300c_option_a(base=0)['source'])
            subprocess.run([sys.executable, str(XAS99), '-R', '--quiet-opts', '-o', str(obj), str(src)], check=True, capture_output=True)
            for base in (0x633E, 0x8000, 0xC000):
                out = tmp / f'opt_a_{base:04x}.bin'
                subprocess.run([sys.executable, str(XAS99), '-b', '-a', f'>{base:04X}', '-l', str(obj), '-o', str(out)], check=True, capture_output=True)
                expected = bytes.fromhex(option_a.build_d300c_option_a(base=base)['extension_hex'])
                self.assertEqual(out.read_bytes(), expected)
            # Also cross-assemble build_worker_option_a at >0C1E
            wsrc = tmp / 'worker_opt_a.asm'
            wobj = tmp / 'worker_opt_a.obj'
            wout = tmp / 'worker_opt_a.bin'
            wsrc.write_text(option_a.build_worker_option_a(base=0)['source'])
            subprocess.run([sys.executable, str(XAS99), '-R', '--quiet-opts', '-o', str(wobj), str(wsrc)], check=True, capture_output=True)
            subprocess.run([sys.executable, str(XAS99), '-b', '-a', '>0C1E', '-l', str(wobj), '-o', str(wout)], check=True, capture_output=True)
            self.assertEqual(wout.read_bytes(), bytes.fromhex(option_a.build_worker_option_a(base=0x0C1E)['extension_hex']))

    def test_lifecycle_and_escaping_full_ring_buffer(self):
        r = D300CRingRunner(enable=1, cb=0x09F6)
        raw = bytearray()
        raw.extend(r.run_op(0))  # OPEN >00
        # Payload with literal 6xFF, CR CR, literal DLE 'E', literal DLE 'C', and >140 bytes crossing ring wrap!
        p1 = b'\r\nHEADER\r\r\x0cNEXT PAGE\n' + b'\x0c'*6 + b'\n' + b'\x10E\x10C\x10O\x10Z\x10\x10'
        # Place DLE right on ring-buffer boundary (index 138, 139, 140)
        p2 = b'A' * 138 + b'\x10\x10\x10' + b'B' * 50 + b'\x10'
        raw.extend(r.run_op(0x0B, p1))
        raw.extend(r.run_op(0x0B, p2))
        raw.extend(r.run_op(0x0D))  # Write EOF >0D
        raw.extend(r.run_op(0x01))  # CLOSE >01

        events = decode_option_a(bytes(raw))
        self.assertEqual(events, [
            ('OPEN', b'\r\r'),
            ('DATA', p1 + p2),
            ('EOJ', b''),
            ('CLOSE', b'\r\r'),
        ])

    def test_legacy_ops_and_disabled_and_other_cb(self):
        # Enabled on CB >09F6: Rewind >0E and Close-with-EOF >02 remain legacy CR FF!
        r = D300CRingRunner(enable=1, cb=0x09F6)
        self.assertEqual(r.run_op(0x0E), b'\r\x0c')
        self.assertEqual(r.run_op(0x02), b'\r\x0c')
        # Wrong CB (>0B00): everything remains legacy, no DLE escaping!
        self.assertEqual(r.run_op(0x00, cb=0x0B00), b'\r\r')
        self.assertEqual(r.run_op(0x0B, b'\x10E', cb=0x0B00), b'\x10E')
        self.assertEqual(r.run_op(0x0D, cb=0x0B00), b'\r\x0c')
        self.assertEqual(r.run_op(0x01, cb=0x0B00), b'\r\r')
        # Disabled (ENABLE=0): everything remains legacy!
        r0 = D300CRingRunner(enable=0, cb=0x09F6)
        self.assertEqual(r0.run_op(0x00), b'\r\r')
        self.assertEqual(r0.run_op(0x0B, b'\x10E'), b'\x10E')
        self.assertEqual(r0.run_op(0x0D), b'\r\x0c')
        self.assertEqual(r0.run_op(0x01), b'\r\r')


class WorkerOptionARunner:
    """Executes real TMS9900 build_worker_option_a machine code on harness.CPU.

    Stubbed layers (explicitly noted):
    - DX10 supervisor I/O call dispatcher (*R10): stubbed in Python to record
      output Write EOF (>0D) calls and simulate input-close / EOJ failures.
    - OQ$COPY surrounding loop (>095A, >0680, >09E0, >0A34, >0AD8): treated as
      return stop points; full DX10 kernel/filesystem is not emulated here.
    """
    WP = 0x2000
    R9_CTL = 0x2200
    R1_PRB = 0x2300
    R2_OPRB = 0x2400
    R10_STUB = 0x2500

    def __init__(self, enable=1, luno=0xFFFE):
        self.pkt = option_a.build_worker_option_a(base=0x0C1E, enable=enable, luno=luno)
        self.sym = self.pkt['symbols']
        self.cpu = CPU()
        self.cpu.put(0x0C1E, bytes.fromhex(self.pkt['extension_hex']))
        self.cpu.wp(self.WP)
        # Flag masks at >0624 (input EOF/err bit) and >0626 (output EOJ err bit)
        self.cpu.ww(0x0624, 0x2000)
        self.cpu.ww(0x0626, 0x0400)
        self.eoj_ops = []

    def _run_from(self, entry_pc, r0=0, out_luno=7, r9_flags=0, iclose_fail=False, eoj_fail=False):
        self.cpu.wp(self.WP)
        self.cpu.pc = entry_pc
        self.cpu.setreg(0, r0)
        self.cpu.setreg(1, self.R1_PRB)
        self.cpu.setreg(2, self.R2_OPRB)
        self.cpu.setreg(9, self.R9_CTL)
        self.cpu.setreg(10, self.R10_STUB)
        self.cpu.ww(self.R9_CTL + 4, r9_flags)
        self.cpu.m[self.R2_OPRB + 2] = 0x00
        self.cpu.m[self.R2_OPRB + 3] = out_luno & 0xFF
        stops = {0x095A, 0x0680, 0x09E0, 0x0A34, 0x0AD8}
        for _ in range(200):
            if self.cpu.pc in stops:
                return self.cpu.pc
            if self.cpu.pc == self.R10_STUB:
                ret_table = self.cpu.reg(11)
                target_id = self.cpu.rw(ret_table)
                err_target = self.cpu.rw(ret_table + 2)
                if target_id == 0x0A0E:  # ICLOSE
                    self.cpu.pc = err_target if iclose_fail else (ret_table + 4)
                elif target_id == 0x0C0A:  # Write EOF >0D
                    self.eoj_ops.append((self.cpu.m[self.R2_OPRB + 2], self.cpu.m[self.R2_OPRB + 3]))
                    self.cpu.pc = err_target if eoj_fail else (ret_table + 4)
                else:
                    raise AssertionError(f'unexpected *R10 target >{target_id:04X}')
                continue
            self.cpu.step()
        raise AssertionError(f'worker did not reach stop PC; pc=>{self.cpu.pc:04X}')


class TestOptionAWorker(unittest.TestCase):
    def test_bs_seq_eof_0030_emits_single_eoj_and_blocks_duplicate(self):
        w = WorkerOptionARunner(enable=1, luno=0xFFFE)
        self.assertEqual(w._run_from(w.sym['START']), 0x095A)
        self.assertEqual(w._run_from(w.sym['RDERR'], r0=0x0030), 0x0680)
        self.assertEqual(w.cpu.rw(w.sym['SEEN']), 0xFFFF)
        self.assertEqual(w.cpu.rw(w.sym['INERR']), 0x0000)
        self.assertEqual(w._run_from(w.sym['FINAL'], out_luno=0x09), 0x09E0)
        self.assertEqual(w.eoj_ops, [(0x0D, 0x09)])
        # Repeated FINAL must not emit a duplicate >0D
        self.assertEqual(w._run_from(w.sym['FINAL'], out_luno=0x09), 0x09E0)
        self.assertEqual(w.eoj_ops, [(0x0D, 0x09)])

    def test_non_0030_read_error_suppresses_eoj(self):
        w = WorkerOptionARunner(enable=1, luno=0xFFFE)
        w._run_from(w.sym['START'])
        self.assertEqual(w._run_from(w.sym['RDERR'], r0=0x0021), 0x0680)
        self.assertEqual(w.cpu.rw(w.sym['INERR']), 0xFFFF)
        self.assertEqual(w._run_from(w.sym['FINAL'], out_luno=0x09), 0x09E0)
        self.assertEqual(w.eoj_ops, [])

    def test_input_close_error_suppresses_eoj(self):
        w = WorkerOptionARunner(enable=1, luno=0xFFFE)
        w._run_from(w.sym['START'])
        w._run_from(w.sym['RDERR'], r0=0x0030)
        self.assertEqual(w._run_from(w.sym['ICLOSE'], iclose_fail=True), 0x0680)
        self.assertEqual(w.cpu.rw(w.sym['INERR']), 0xFFFF)
        self.assertEqual(w._run_from(w.sym['FINAL'], out_luno=0x09), 0x09E0)
        self.assertEqual(w.eoj_ops, [])

    def test_dynamic_luno_exact_mismatch_disabled_and_r9_errors(self):
        # Exact LUNO match vs mismatch
        w_exact = WorkerOptionARunner(enable=1, luno=0x0005)
        w_exact._run_from(w_exact.sym['START'])
        w_exact._run_from(w_exact.sym['RDERR'], r0=0x0030)
        w_exact._run_from(w_exact.sym['FINAL'], out_luno=0x06)
        self.assertEqual(w_exact.eoj_ops, [])
        w_exact._run_from(w_exact.sym['FINAL'], out_luno=0x05)
        self.assertEqual(w_exact.eoj_ops, [(0x0D, 0x05)])
        # Disabled (ENABLE=0)
        w_dis = WorkerOptionARunner(enable=0, luno=0xFFFE)
        w_dis._run_from(w_dis.sym['START'])
        w_dis._run_from(w_dis.sym['RDERR'], r0=0x0030)
        w_dis._run_from(w_dis.sym['FINAL'], out_luno=0x05)
        self.assertEqual(w_dis.eoj_ops, [])
        # R9 error mask >1700 suppresses EOJ
        w_r9 = WorkerOptionARunner(enable=1, luno=0xFFFE)
        w_r9._run_from(w_r9.sym['START'])
        w_r9._run_from(w_r9.sym['RDERR'], r0=0x0030)
        w_r9._run_from(w_r9.sym['FINAL'], out_luno=0x05, r9_flags=0x0100)
        self.assertEqual(w_r9.eoj_ops, [])

    def test_repeated_activation_resets_state_between_jobs(self):
        w = WorkerOptionARunner(enable=1, luno=0xFFFE)
        # Job 1: OK
        w._run_from(w.sym['START'])
        w._run_from(w.sym['RDERR'], r0=0x0030)
        w._run_from(w.sym['FINAL'], out_luno=0x0A)
        # Job 2: OK on a different dynamic LUNO
        w._run_from(w.sym['START'])
        self.assertEqual(w.cpu.rw(w.sym['SEEN']), 0)
        self.assertEqual(w.cpu.rw(w.sym['TRIED']), 0)
        self.assertEqual(w.cpu.rw(w.sym['INERR']), 0)
        w._run_from(w.sym['RDERR'], r0=0x0030)
        w._run_from(w.sym['FINAL'], out_luno=0x0B)
        # Job 3: Read error -> suppressed
        w._run_from(w.sym['START'])
        w._run_from(w.sym['RDERR'], r0=0x0015)
        w._run_from(w.sym['FINAL'], out_luno=0x0C)
        self.assertEqual(w.eoj_ops, [(0x0D, 0x0A), (0x0D, 0x0B)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
