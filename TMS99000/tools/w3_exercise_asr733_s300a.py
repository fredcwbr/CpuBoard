#!/usr/bin/env python3
"""Complete live exercise of disposable DX10 S300A with TWO Virtual_ASR733 instances
and /home/fredcw/C/ASR733/ipsumlorem.txt across ST05/CS01/CS02 (>02C0 IRQ6) and
ST06/CS03/CS04 (>02E0 IRQ6) + LP01/LP03 (>0180/>0240 IRQ14).
"""
import datetime as dt
import fcntl
import hashlib
import json
import os
import pty
import re
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import termios
import textwrap
import time
from pathlib import Path

sys.path.insert(0, "/home/fredcw/C/ASR733")
sys.path.insert(0, "/home/fredcw/co-scientist/TMS9900/tools")

from asr733_emu import ASR733Engine, DeviceMode, TapeFormat, TransportConfig
from asr733_emu.cassette import LineDelimiter, TapeCassette
import w3_replay_s300d_regen as reg

SRC_S300A = Path("/home/fredcw/co-scientist/emuRP2040/handback-w3-asr733-20261229/regen-media/SYS300-S300A-803cyl-asr733-dryrun.dsk")
IPSUM = Path("/home/fredcw/C/ASR733/ipsumlorem.txt")
SIM990 = Path("/tmp/sim990_w3_asr733")
OUT = Path("/home/fredcw/co-scientist/emuRP2040/handback-w3-asr733-20261229/virtual-asr733-evidence")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def normalize_words(text: str) -> str:
    """Normalize case and whitespace to compare text fidelity across TI 733 line-wrapping / uppercase."""
    # Strip DX10 LP page headers like 'CS01  00:00:04 ... PAGE 0001' if present
    cleaned_lines = []
    for ln in text.replace("\x0c", "\n").splitlines():
        if re.match(r"^\s*CS0[1-4]\s+\d\d:\d\d:\d\d\s+.*PAGE\s+\d+", ln):
            continue
        cleaned_lines.append(ln)
    return " ".join(" ".join(cleaned_lines).upper().split())


def format_ti733_tape_lines(src_text: str, width: int = 76) -> bytes:
    """Wrap source text into <=width-char CRLF lines (well within TI 733 ASR 86-byte block size)
    and append a TI 733 ASR DC3 (0x13) EOF block so DX10 DSR733 CASHAN terminates cleanly.
    """
    out = bytearray()
    for raw_line in src_text.splitlines():
        if not raw_line.strip():
            out.extend(b" \r\n")
            continue
        for seg in textwrap.wrap(raw_line, width=width, break_long_words=False, break_on_hyphens=False):
            out.extend(seg.encode("ascii") + b"\r\n")
    # TI DX10 DSR733 recognizes DC3 (0x13) in playback as tape EOF (matching what DSR733 writes at close)
    out.extend(b"\x13\r\n")
    return bytes(out)


class DX10ASR733Engine(ASR733Engine):
    """Virtual_ASR733 subclass adding TI DX10 DSR733 0x00 NUL timing-fill tolerance:
    - Real TI 733 ASR hardware ignores 0x00 NUL fill characters inserted by 1200-baud
      DX10 DSR733 between DLE and its command byte (and after every character for 30 cps pacing).
    - Also strips NULs in LF text mode so thermal printouts and recorded ASCII blocks stay clean.
    """

    def _handle_rdc_byte(self, b: int) -> bool:
        if not self.rdc_enabled:
            return False
        b7 = b & 0x7F
        if b7 == 0x00 and self.tape_format is not TapeFormat.CONT:
            return True
        if self._rdc_dle_pending:
            self._log(f"DX10 RDC: DLE '{chr(b7)}' (0x{b:02X})")
        elif b7 in (0x11, 0x12, 0x13, 0x14):
            self._log(f"DX10 ADC: DC{b7 - 0x10} (0x{b:02X})")
        return super()._handle_rdc_byte(b7)

    def _emit_playback_byte(self, byte_val: int) -> bool:
        """Emit playback byte including DC3 EOF byte to host line before stopping playback."""
        return super()._emit_playback_byte(byte_val)


def make_asr(name: str, pty_path: str):
    eng = DX10ASR733Engine()
    printed = bytearray()
    logs = []
    eng.on_print = lambda b: printed.extend(b)
    eng.on_log = lambda m: logs.append(m)
    eng.set_baud_rate(0)
    eng.set_online_switch(True)
    for dev in ("keyboard", "printer", "playback", "record"):
        eng.set_device_mode(dev, DeviceMode.LINE)
    eng.set_line_delimiter(LineDelimiter.CRLF)
    eng.set_tape_format(TapeFormat.LF)
    info = eng.connect(TransportConfig(kind="pty", path=pty_path))
    print(f"[{name}] {info}", flush=True)
    return eng, printed, logs


def wait_cassette_quiescent(eng: ASR733Engine, unit_id: int, min_bytes: int = 100,
                            start_timeout: float = 20.0, idle_sec: float = 1.5,
                            max_total: float = 120.0, pump_fn=None) -> bytes:
    t0 = time.monotonic()
    last_n = -1
    last_chg = t0
    started = False
    while time.monotonic() - t0 < max_total:
        if pump_fn:
            pump_fn(0.1)
        else:
            time.sleep(0.1)
        cass = eng.cassettes[unit_id].cassette
        cur = cass.total_bytes() if cass else 0
        if cur >= min_bytes:
            started = True
        if cur != last_n:
            last_n = cur
            last_chg = time.monotonic()
        if started and (time.monotonic() - last_chg) >= idle_sec:
            break
        if not started and (time.monotonic() - t0) >= start_timeout:
            break
    cass = eng.cassettes[unit_id].cassette
    return cass.to_bytes() if cass else b""


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    ipsum_raw_text = IPSUM.read_text(encoding="utf-8")
    ipsum_expected_words = normalize_words(ipsum_raw_text)
    ipsum_tape_bytes = format_ti733_tape_lines(ipsum_raw_text, width=76)
    ipsum_tape_path = OUT / "CS01_ipsumlorem_ti733_input.txt"
    ipsum_tape_path.write_bytes(ipsum_tape_bytes)

    receipt = {
        "schema": "myti990-w3-s300a-virtual-asr733-exercise/1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PENDING",
        "disk_image": str(SRC_S300A),
        "disk_sha256_before": reg.sha256_file(SRC_S300A),
        "sample_source_file": str(IPSUM),
        "sample_source_bytes": IPSUM.stat().st_size,
        "sample_source_sha256": reg.sha256_file(IPSUM),
        "ti733_framed_tape_bytes": len(ipsum_tape_bytes),
        "ti733_framed_tape_sha256": sha256_bytes(ipsum_tape_bytes),
        "tests": {},
    }

    asr1, p1, log1 = make_asr("ASR1/ST05", "/tmp/asr733_1")
    asr2, p2, log2 = make_asr("ASR2/ST06", "/tmp/asr733_2")

    with tempfile.TemporaryDirectory(prefix="asr733-full-") as tmp:
        work = Path(tmp)
        dsk = work / "working.dsk"
        shutil.copyfile(SRC_S300A, dsk)
        rom = work / "ti990-10.rom"
        reg.extract_rom_1024(rom)

        port = 24670
        cfg = "".join(f"a v{i}/u >{0x100 + i * 0x20:X} 10 {port + i}\n" for i in range(4))
        cfg += (
            "a t0 >F980 11 NULL\n"
            "a m0 >F880 9 NULL\n"
            "a p1 >180 14 lp01.out\n"
            "a p2 >220 14 lp02.out\n"
            "a p3 >240 14 lp03.out\n"
            "a p4 >260 14 lp04.out\n"
            "a p5 >280 14 lp05.out\n"
            "a p6 >2A0 14 lp06.out\n"
            "a a1 >2C0 6 /tmp/asr733_1\n"
            "a a2 >2E0 6 /tmp/asr733_2\n"
            "a d0 >F800 13 working.dsk\n"
        )
        (work / "session.cfg").write_text(cfg, encoding="utf-8")
        master, slave = pty.openpty()

        def child_setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        proc = subprocess.Popen(
            [str(SIM990), "-m", "10A", "-s", "512K", "-r", str(rom), "-c", "session.cfg"],
            cwd=work, stdin=slave, stdout=slave, stderr=subprocess.DEVNULL, preexec_fn=child_setup
        )
        os.close(slave)
        os.set_blocking(master, False)

        vdt = None
        term = reg.Terminal()
        raw = bytearray()

        def pump(sec):
            end = time.monotonic() + sec
            while time.monotonic() < end:
                rds = [master] + ([vdt] if vdt else [])
                r, _, _ = select.select(rds, [], [], min(0.05, max(0, end - time.monotonic())))
                for rd in r:
                    try:
                        d = os.read(rd, 65536) if rd == master else rd.recv(65536)
                    except OSError:
                        continue
                    if d and rd == vdt:
                        raw.extend(d)
                        term.feed(d)

        deadline = time.monotonic() + 8
        while vdt is None and time.monotonic() < deadline:
            pump(0.1)
            try:
                vdt = socket.create_connection(("127.0.0.1", port), timeout=0.1)
                vdt.setblocking(False)
            except OSError:
                vdt = None
        assert vdt is not None

        def send_vdt(b, delay=0.15):
            vdt.sendall(b)
            pump(delay)

        def enter_vdt(s, delay=0.35):
            for ch in s.encode("ascii"):
                send_vdt(bytes([ch]), delay=0.04)
            send_vdt(b"\r", delay=delay)

        def field_vdt(s, delay=0.3):
            send_vdt(b"\x1b[23~", delay=0.12)
            enter_vdt(s, delay=delay)

        def cmd_vdt(code, title):
            for _ in range(4):
                send_vdt(b"\x1b[20~", delay=0.4)
                enter_vdt(code, delay=0.5)
                head = "\n".join(term.text().splitlines()[:4])
                if title in head:
                    return
            raise RuntimeError(f"Expected {title!r} for {code!r}, got:\n{term.text()}")

        def wait_file_quiescent(path: Path, pre: int, min_delta: int = 100,
                                start_timeout: float = 25.0, idle_sec: float = 1.5,
                                max_total: float = 120.0) -> bytes:
            t0 = time.monotonic()
            last_sz = pre
            last_chg = t0
            started = False
            while time.monotonic() - t0 < max_total:
                pump(0.1)
                sz = path.stat().st_size if path.exists() else 0
                if sz >= pre + min_delta:
                    started = True
                if sz != last_sz:
                    last_sz = sz
                    last_chg = time.monotonic()
                if started and (time.monotonic() - last_chg) >= idle_sec:
                    break
                if not started and (time.monotonic() - t0) >= start_timeout:
                    break
            return path.read_bytes()[pre:last_sz] if path.exists() else b""

        try:
            # Boot S300A
            os.write(master, b"b d0\n")
            pump(0.5)
            end = time.monotonic() + 15
            while b'DX10 "S300A' not in raw and time.monotonic() < end:
                pump(0.1)
            assert b'DX10 "S300A' in raw, "S300A IPL failed"
            print("PASS: Booted S300A with two live Virtual_ASR733 PTYs", flush=True)
            send_vdt(b"\x1b[21~", delay=0.2)
            send_vdt(b"!", delay=0.4)

            # ==================== TEST 1: Dual Thermal Printer Output (ST05 & ST06) ====================
            print("\n=== TEST 1: LTS -> ST05 (ASR1) and LTS -> ST06 (ASR2) ===", flush=True)
            p1_pre, p2_pre = len(p1), len(p2)
            cmd_vdt("LTS", "LIST TERMINAL STATUS")
            field_vdt("", delay=0.3)
            field_vdt("ST05", delay=0.5)
            t0 = time.monotonic()
            while (len(p1) - p1_pre) < 1500 and time.monotonic() - t0 < 15:
                pump(0.1)
            pump(1.0)
            st05_out = bytes(p1[p1_pre:])
            assert len(p2) == p2_pre, "Cross-talk on ASR2 during ST05 print!"
            send_vdt(b"\x1b[21~", delay=0.25)

            p1_mid = len(p1)
            cmd_vdt("LTS", "LIST TERMINAL STATUS")
            field_vdt("", delay=0.3)
            field_vdt("ST06", delay=0.5)
            t0 = time.monotonic()
            while (len(p2) - p2_pre) < 1500 and time.monotonic() - t0 < 15:
                pump(0.1)
            pump(1.0)
            st06_out = bytes(p2[p2_pre:])
            assert len(p1) == p1_mid, "Cross-talk on ASR1 during ST06 print!"
            send_vdt(b"\x1b[21~", delay=0.25)

            (OUT / "ST05_LTS_thermal_printer.txt").write_bytes(st05_out)
            (OUT / "ST06_LTS_thermal_printer.txt").write_bytes(st06_out)
            assert b"ST05" in st05_out and b"ST06" in st05_out
            assert b"ST05" in st06_out and b"ST06" in st06_out
            receipt["tests"]["dual_thermal_printer_st05_st06"] = {
                "status": "PASS",
                "st05_bytes": len(st05_out),
                "st05_sha256": sha256_bytes(st05_out),
                "st06_bytes": len(st06_out),
                "st06_sha256": sha256_bytes(st06_out),
                "zero_crosstalk": True,
            }
            print(f"PASS: ST05 printed {len(st05_out)} B, ST06 printed {len(st06_out)} B (0 crosstalk)", flush=True)

            # ==================== TEST 2: Dual Cassette Record (CS02 & CS04) ====================
            print("\n=== TEST 2: LTS -> CS02 (ASR1 C2) and LTS -> CS04 (ASR2 C2) ===", flush=True)
            asr1.new_blank_cassette(2, "CS02_LTS")
            asr2.new_blank_cassette(2, "CS04_LTS")

            cmd_vdt("LTS", "LIST TERMINAL STATUS")
            field_vdt("", delay=0.3)
            field_vdt("CS02", delay=0.5)
            cs02_lts = wait_cassette_quiescent(asr1, 2, min_bytes=1000, pump_fn=pump)
            send_vdt(b"\x1b[21~", delay=0.25)

            cmd_vdt("LTS", "LIST TERMINAL STATUS")
            field_vdt("", delay=0.3)
            field_vdt("CS04", delay=0.5)
            cs04_lts = wait_cassette_quiescent(asr2, 2, min_bytes=1000, pump_fn=pump)
            send_vdt(b"\x1b[21~", delay=0.25)

            (OUT / "CS02_LTS_recorded.txt").write_bytes(cs02_lts)
            (OUT / "CS04_LTS_recorded.txt").write_bytes(cs04_lts)
            assert b"ST05" in cs02_lts and b"ST06" in cs02_lts
            assert b"ST05" in cs04_lts and b"ST06" in cs04_lts
            receipt["tests"]["dual_cassette_record_cs02_cs04"] = {
                "status": "PASS",
                "cs02_blocks": len(asr1.cassettes[2].cassette.blocks),
                "cs02_bytes": len(cs02_lts),
                "cs02_sha256": sha256_bytes(cs02_lts),
                "cs04_blocks": len(asr2.cassettes[2].cassette.blocks),
                "cs04_bytes": len(cs04_lts),
                "cs04_sha256": sha256_bytes(cs04_lts),
            }
            print(f"PASS: CS02 recorded {len(asr1.cassettes[2].cassette.blocks)} blocks ({len(cs02_lts)} B), "
                  f"CS04 recorded {len(asr2.cassettes[2].cassette.blocks)} blocks ({len(cs04_lts)} B)", flush=True)

            # ==================== TEST 3: Playback ipsumlorem.txt CS01 -> LP01 ====================
            print("\n=== TEST 3: CC CS01 (ipsumlorem.txt) -> LP01 (IRQ6 -> IRQ14) ===", flush=True)
            asr1.load_file_to_cassette(1, str(ipsum_tape_path), write_enabled=False)
            c1_blocks = len(asr1.cassettes[1].cassette.blocks)
            print(f"Loaded ipsumlorem TI-733 tape onto ASR1 C1 (CS01): {c1_blocks} blocks", flush=True)

            lp1_path = work / "lp01.out"
            pre1 = lp1_path.stat().st_size if lp1_path.exists() else 0
            cmd_vdt("CC", "COPY/CONCATENATE")
            field_vdt("CS01", delay=0.3)
            field_vdt("LP01", delay=0.3)
            field_vdt("NO", delay=0.3)
            field_vdt("86", delay=0.5)
            lp1_ipsum = wait_file_quiescent(lp1_path, pre1, min_delta=5000, start_timeout=30,
                                            idle_sec=2.0, max_total=120)
            (OUT / "LP01_from_CS01_ipsumlorem.prn").write_bytes(lp1_ipsum)
            lp1_words = normalize_words(lp1_ipsum.decode("latin1", errors="replace"))
            exact_lp1 = (lp1_words == ipsum_expected_words)
            print(f"LP01 received {len(lp1_ipsum)} B; ASR1 C1 at block {asr1.cassettes[1].block_index}/{c1_blocks}; "
                  f"exact_word_match={exact_lp1}", flush=True)
            if not exact_lp1:
                print(f"  expected len={len(ipsum_expected_words)} got len={len(lp1_words)}", flush=True)
                print(f"  expected tail: {ipsum_expected_words[-120:]!r}", flush=True)
                print(f"  got tail:      {lp1_words[-120:]!r}", flush=True)
            assert exact_lp1, "LP01 printout from CS01 did not match ipsumlorem.txt!"
            receipt["tests"]["playback_cs01_ipsumlorem_to_lp01"] = {
                "status": "PASS",
                "cs01_blocks_read": asr1.cassettes[1].block_index,
                "cs01_blocks_total": c1_blocks,
                "lp01_bytes": len(lp1_ipsum),
                "lp01_sha256": sha256_bytes(lp1_ipsum),
                "exact_word_match": exact_lp1,
            }
            send_vdt(b"\x1b[21~", delay=0.25)

            # ==================== TEST 4: Simultaneous Dual-ASR733 Tape-to-Tape Copy (CS01 -> CS04) ====================
            print("\n=== TEST 4: CC CS01 (ASR1 >02C0 IRQ6) -> CS04 (ASR2 >02E0 IRQ6) ===", flush=True)
            asr1.load_file_to_cassette(1, str(ipsum_tape_path), write_enabled=False)
            asr2.new_blank_cassette(2, "CS04_IPSUM_COPY")

            cmd_vdt("CC", "COPY/CONCATENATE")
            field_vdt("CS01", delay=0.3)
            field_vdt("CS04", delay=0.3)
            field_vdt("NO", delay=0.3)
            field_vdt("86", delay=0.5)
            cs04_ipsum = wait_cassette_quiescent(asr2, 2, min_bytes=5000, start_timeout=30,
                                                 idle_sec=2.5, max_total=120, pump_fn=pump)
            (OUT / "CS04_recorded_from_CS01_ipsumlorem.txt").write_bytes(cs04_ipsum)
            cs04_words = normalize_words(cs04_ipsum.decode("latin1", errors="replace"))
            exact_cs04 = (cs04_words == ipsum_expected_words)
            print(f"CS04 recorded {len(asr2.cassettes[2].cassette.blocks)} blocks ({len(cs04_ipsum)} B); "
                  f"exact_word_match={exact_cs04}", flush=True)
            assert exact_cs04, "CS04 tape copy from CS01 did not match ipsumlorem.txt!"
            receipt["tests"]["dual_asr_tape_to_tape_cs01_to_cs04"] = {
                "status": "PASS",
                "asr1_cs01_blocks_read": asr1.cassettes[1].block_index,
                "asr2_cs04_blocks_written": len(asr2.cassettes[2].cassette.blocks),
                "asr2_cs04_bytes": len(cs04_ipsum),
                "asr2_cs04_sha256": sha256_bytes(cs04_ipsum),
                "exact_word_match": exact_cs04,
            }
            send_vdt(b"\x1b[21~", delay=0.25)

            # ==================== TEST 5: Round-Trip Read Back ASR2 Recorded Cassette (CS03 -> LP03) ====================
            print("\n=== TEST 5: Load CS04 recorded tape into ASR2 C1 (CS03) -> CC CS03 -> LP03 ===", flush=True)
            # Insert the exact cassette recorded on CS04 into ASR2 Cassette 1 (CS03) for playback!
            cs04_saved = OUT / "CS04_recorded_from_CS01_ipsumlorem.txt"
            asr2.load_file_to_cassette(1, str(cs04_saved), write_enabled=False)
            c3_blocks = len(asr2.cassettes[1].cassette.blocks)

            lp3_path = work / "lp03.out"
            pre3 = lp3_path.stat().st_size if lp3_path.exists() else 0
            cmd_vdt("CC", "COPY/CONCATENATE")
            field_vdt("CS03", delay=0.3)
            field_vdt("LP03", delay=0.3)
            field_vdt("NO", delay=0.3)
            field_vdt("86", delay=0.5)
            lp3_ipsum = wait_file_quiescent(lp3_path, pre3, min_delta=5000, start_timeout=30,
                                            idle_sec=2.0, max_total=120)
            (OUT / "LP03_roundtrip_from_CS03_ipsumlorem.prn").write_bytes(lp3_ipsum)
            lp3_words = normalize_words(lp3_ipsum.decode("latin1", errors="replace"))
            exact_lp3 = (lp3_words == ipsum_expected_words)
            print(f"LP03 received {len(lp3_ipsum)} B from ASR2 CS03 ({asr2.cassettes[1].block_index}/{c3_blocks} blocks); "
                  f"exact_word_match={exact_lp3}", flush=True)
            assert exact_lp3, "LP03 round-trip printout from CS03 did not match ipsumlorem.txt!"
            receipt["tests"]["roundtrip_asr2_cs03_to_lp03"] = {
                "status": "PASS",
                "asr2_cs03_blocks_read": asr2.cassettes[1].block_index,
                "asr2_cs03_blocks_total": c3_blocks,
                "lp03_bytes": len(lp3_ipsum),
                "lp03_sha256": sha256_bytes(lp3_ipsum),
                "exact_word_match": exact_lp3,
            }

            (OUT / "ASR1_rdc_adc_log.txt").write_text("\n".join(log1) + "\n", encoding="utf-8")
            (OUT / "ASR2_rdc_adc_log.txt").write_text("\n".join(log2) + "\n", encoding="utf-8")
            receipt["asr1_log_entries"] = len(log1)
            receipt["asr2_log_entries"] = len(log2)
            receipt["status"] = "W3_S300A_VIRTUAL_ASR733_EXERCISE_PASS"
        finally:
            try:
                vdt.close()
            except Exception:
                pass
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            os.close(master)
            asr1.shutdown()
            asr2.shutdown()

    assert reg.sha256_file(SRC_S300A) == receipt["disk_sha256_before"], "S300A disk mutated!"
    receipt["disk_sha256_after"] = receipt["disk_sha256_before"]
    (OUT / "VIRTUAL-ASR733-EXERCISE-RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    sums = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS.txt":
            sums.append(f"{reg.sha256_file(p)}  {p.relative_to(OUT).as_posix()}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print("\nALL 5 LIVE VIRTUAL_ASR733 + S300A TESTS PASSED!", flush=True)


if __name__ == "__main__":
    main()
