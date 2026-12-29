#!/usr/bin/env python3
"""Reusable W3 native DX10 S300D REGEN, 6-LP shared-IRQ14, and PF printout harness.

Supports both the 803-cylinder pre-SVS dry-run image (238,253,328 B) and the
815-cylinder SVS-corrected DS300 image (241,813,776 B). Never modifies the
input disk image (verified by before/after SHA-256).

Workflow executed on a disposable working copy:
  1. Verify DS300 container header (cyl x 19 x 61 x 256) and ROM SHA-256.
  2. Build W3 candidate sim990 (-DSIM990_LP01_CANDIDATE) with LP01..LP06 on IRQ14.
  3. Boot D300 -> XGEN (D300 -> S300D, adding LP02..LP06 at >0220..>02A0 IRQ14)
     -> ALGS -> PGS -> IGS.
  4. Reboot into S300D -> verify IPL banner -> SVS to LP01..LP06 -> concurrent
     ST01->LP02 + ST02->LP05 LTS -> native DX10 PF (PRINT FILE) of D$LIST,
     LINKMAP, PATCHFIL, ALGSLIST, and PGSLIST across LP01/03/04/05/06.
  5. Export all captured LP printouts, extracted DX10 logs, optional regenerated
     .dsk/.dsk.gz, receipt JSON, and SHA256SUMS.txt.

Direction: Frederico Carlos Wilhelms.
Credits: Texas Instruments (DX10 / GEN990 / LPDSR); Dave Pitts (sim990);
local implementation: Google Antigravity (Gemini), Debian Linux x86-64.
"""
from pathlib import Path
import argparse
import datetime as dt
import fcntl
import gzip
import hashlib
import json
import os
import pty
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import termios
import time

PROJECT = Path(__file__).resolve().parents[1]
VENDOR = PROJECT / "software/ti990_os/sim990"
ROM_SHA = "3a9e977cff665e8235f0b0de5bbd99c9837c23030cfcf514e17a6655fea58d13"
DRIVE_REF_URL = "https://drive.google.com/drive/folders/151H5jvnIjEqBZLitJ-SXldAODQo4aeYy?usp=sharing"
SOURCES = (
    "sim990 simops simfops simeops simio simdsk simfpy simtape "
    "sim911 sim945 binloader screen ibmfloat"
).split()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def extract_rom_1024(dest: Path) -> str:
    src = (PROJECT / "include/ti990_bootrom.h").read_text(encoding="utf-8")
    vals = [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})u", src)]
    rom = bytes(vals[:1024])
    digest = hashlib.sha256(rom).hexdigest()
    if len(rom) != 1024 or digest != ROM_SHA:
        raise RuntimeError(f"Embedded bootrom mismatch: len={len(rom)} sha256={digest}")
    dest.write_bytes(rom)
    return digest


def inspect_ds300_header(path: Path) -> dict:
    sz = path.stat().st_size
    with path.open("rb") as f:
        hdr = f.read(16)
        sec0 = f.read(256)
    cyl, hd, spt, bps = struct.unpack(">4I", hdr)
    expected_sz = 16 + cyl * hd * spt * bps
    label = sec0[:8].decode("ascii", errors="replace").strip()
    if hd != 19 or spt != 61 or bps != 256 or sz != expected_sz:
        raise RuntimeError(
            f"Unsupported DS300 container: geom=({cyl},{hd},{spt},{bps}) "
            f"bytes={sz} expected={expected_sz}"
        )
    return {
        "cylinders": cyl,
        "heads": hd,
        "sectors_per_track": spt,
        "bytes_per_sector": bps,
        "bytes": sz,
        "volume_label": label,
    }


def read_dx10_sysgen_text(dsk_path: Path, sys_name: str, filename: str):
    """Read-only DX10 sequential text reader for S$SYSGEN.<sys_name>.<filename>."""
    data = dsk_path.read_bytes()

    def w(buf, off):
        return int.from_bytes(buf[off:off + 2], "big")

    def sec(n):
        return data[16 + n * 256:16 + (n + 1) * 256]

    ctl = sec(0)
    spa = w(ctl, 68)
    adu = 256 * spa

    def list_dir(start_sec):
        cnt = w(sec(start_sec), 0)
        res = {}
        for i in range(1, cnt + 1):
            fdr = sec(start_sec + i)
            nm = fdr[4:12].decode("ascii", errors="replace").strip()
            if nm and not nm.startswith("\x00"):
                res[nm] = fdr
        return res

    root = list_dir(w(ctl, 64) * spa)
    if "S$SYSGEN" not in root:
        return None
    sg = list_dir(w(root["S$SYSGEN"], 24) * spa)
    if sys_name not in sg:
        return None
    sub = list_dir(w(sg[sys_name], 24) * spa)
    if filename not in sub:
        return None
    fdr = sub[filename]
    extents = [(w(fdr, 22), w(fdr, 24))]
    for pos in range(70, 134, 4):
        l, s = w(fdr, pos), w(fdr, pos + 2)
        if l == 0:
            break
        extents.append((l, s))
    raw = bytearray()
    for l, s in extents:
        raw.extend(data[16 + s * adu:16 + (s + l) * adu])
    reclen = w(fdr, 18) or 768
    eof = int.from_bytes(fdr[36:40], "big")
    part = w(fdr, 40)
    raw = bytes(raw[:eof * reclen + part])
    lines = []
    pos = 0
    while pos + 2 <= len(raw):
        if raw[pos] == 0xFF:
            pos = ((pos // reclen) + 1) * reclen
            continue
        if raw[pos] == 0x00 and pos + 1 < len(raw) and raw[pos + 1] == 0x00:
            pos += 2
            continue
        rlen = w(raw, pos)
        if 1 <= rlen <= 200 and pos + 4 + rlen <= len(raw):
            pad = rlen & 1
            tail = pos + 2 + rlen + pad
            if tail + 2 <= len(raw) and w(raw, tail) == rlen:
                rec = raw[pos + 2:pos + 2 + rlen]
                out = []
                for b in rec:
                    if 0x20 <= b < 0x7F:
                        out.append(chr(b))
                    elif 0x01 <= b < 0x20:
                        out.append(" " * b)
                lines.append("".join(out).rstrip())
                pos = tail + 2
                continue
        pos += 1
    return "\n".join(lines)


class Terminal:
    def __init__(self):
        self.rows = [[" "] * 80 for _ in range(24)]
        self.y = self.x = 0
        self.esc = ""
        self.saved = (0, 0)

    def feed(self, data):
        for c in data.decode("latin1"):
            n = ord(c)
            if self.esc:
                self.esc += c
                if self.esc == "\x1b[":
                    continue
                if self.esc.startswith("\x1b["):
                    if not 64 <= n <= 126:
                        continue
                    seq = self.esc[2:-1]
                    try:
                        a = [int(x or 0) for x in seq.lstrip("?").split(";")]
                    except ValueError:
                        a = [0]
                    k = a[0] or 1
                    if c in "Hf":
                        self.y = max(0, min(23, (a[0] or 1) - 1))
                        self.x = max(0, min(79, (a[1] if len(a) > 1 and a[1] else 1) - 1))
                    elif c == "J":
                        if a[0] in (2, 3):
                            self.rows = [[" "] * 80 for _ in range(24)]
                        elif a[0] == 0:
                            self.rows[self.y][self.x:] = [" "] * (80 - self.x)
                            for j in range(self.y + 1, 24):
                                self.rows[j] = [" "] * 80
                    elif c == "K":
                        if a[0] == 2:
                            self.rows[self.y] = [" "] * 80
                        elif a[0] == 0:
                            self.rows[self.y][self.x:] = [" "] * (80 - self.x)
                        elif a[0] == 1:
                            self.rows[self.y][:self.x + 1] = [" "] * (self.x + 1)
                    elif c == "A":
                        self.y = max(0, self.y - k)
                    elif c == "B":
                        self.y = min(23, self.y + k)
                    elif c == "C":
                        self.x = min(79, self.x + k)
                    elif c == "D":
                        self.x = max(0, self.x - k)
                    elif c == "s":
                        self.saved = (self.y, self.x)
                    elif c == "u":
                        self.y, self.x = self.saved
                    self.esc = ""
                    continue
                if len(self.esc) == 2:
                    if c in "()#":
                        continue
                    if c == "7":
                        self.saved = (self.y, self.x)
                    elif c == "8":
                        self.y, self.x = self.saved
                self.esc = ""
                continue
            if c == "\x1b":
                self.esc = c
            elif c == "\r":
                self.x = 0
            elif c == "\n":
                self.y += 1
                if self.y >= 24:
                    self.rows.pop(0)
                    self.rows.append([" "] * 80)
                    self.y = 23
            elif c == "\b":
                self.x = max(0, self.x - 1)
            elif c == "\t":
                self.x = min(79, 8 * (self.x // 8 + 1))
            elif 32 <= n < 127:
                if self.x >= 80:
                    self.x = 0
                    self.y = min(23, self.y + 1)
                self.rows[self.y][self.x] = c
                self.x += 1

    def text(self):
        return "\n".join("".join(r).rstrip() for r in self.rows)


class Session:
    def __init__(self, exe: Path, rom: Path, work: Path, port: int, connect_vdt2: bool = False):
        self.term = Terminal()
        self.term2 = Terminal()
        self.raw = bytearray()
        self.raw2 = bytearray()
        self.vdt = None
        self.vdt2 = None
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
            "a d0 >F800 13 working.dsk\n"
        )
        (work / "session.cfg").write_text(cfg, encoding="utf-8")
        self.master, slave = pty.openpty()

        def child_setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(
            [str(exe), "-m", "10A", "-s", "512K", "-r", str(rom), "-c", "session.cfg"],
            cwd=work, stdin=slave, stdout=slave, stderr=slave, preexec_fn=child_setup
        )
        os.close(slave)
        os.set_blocking(self.master, False)

        deadline = time.monotonic() + 8
        while self.vdt is None and time.monotonic() < deadline:
            self.pump(0.1)
            try:
                self.vdt = socket.create_connection(("127.0.0.1", port), timeout=0.1)
                self.vdt.setblocking(False)
            except OSError:
                self.vdt = None
        if self.vdt is None:
            raise RuntimeError("ST01 connect failed")
        if connect_vdt2:
            deadline = time.monotonic() + 5
            while self.vdt2 is None and time.monotonic() < deadline:
                self.pump(0.1)
                try:
                    self.vdt2 = socket.create_connection(("127.0.0.1", port + 1), timeout=0.1)
                    self.vdt2.setblocking(False)
                except OSError:
                    self.vdt2 = None
            if self.vdt2 is None:
                raise RuntimeError("ST02 connect failed")
        self.pump(0.2)

    def pump(self, seconds: float):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            readers = [self.master]
            if self.vdt:
                readers.append(self.vdt)
            if self.vdt2:
                readers.append(self.vdt2)
            r, _, _ = select.select(readers, [], [], min(0.05, max(0, end - time.monotonic())))
            for rd in r:
                try:
                    d = os.read(rd, 65536) if rd == self.master else rd.recv(65536)
                except OSError:
                    continue
                if not d:
                    continue
                if rd == self.vdt:
                    self.raw.extend(d)
                    self.term.feed(d)
                elif rd == self.vdt2:
                    self.raw2.extend(d)
                    self.term2.feed(d)

    def send(self, data: bytes, target: int = 1, delay: float = 0.15):
        if target == 0:
            os.write(self.master, data)
        elif target == 1:
            self.vdt.sendall(data)
        else:
            self.vdt2.sendall(data)
        self.pump(delay)

    def enter(self, s: str, target: int = 1, delay: float = 0.35):
        for ch in s.encode("ascii"):
            self.send(bytes([ch]), target=target, delay=0.04)
        self.send(b"\r", target=target, delay=delay)

    def field(self, s: str, target: int = 1, delay: float = 0.3):
        self.send(b"\x1b[23~", target=target, delay=0.12)
        self.enter(s, target=target, delay=delay)

    def cmd(self, code: str, title: str, target: int = 1):
        term = self.term if target == 1 else self.term2
        for _ in range(4):
            self.send(b"\x1b[20~", target=target, delay=0.4)
            self.enter(code, target=target, delay=0.5)
            head = "\n".join(term.text().splitlines()[:4])
            if title in head:
                return
        raise RuntimeError(f"Expected {title!r} for {code!r}; got:\n{term.text()}")

    def wait_raw(self, needle: bytes, offset: int = 0, timeout: float = 30, target: int = 1) -> bool:
        buf = self.raw if target == 1 else self.raw2
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if needle in buf[offset:]:
                self.pump(0.3)
                return True
            self.pump(0.1)
        return False

    def wait_disk_file(self, dsk: Path, sys_name: str, fname: str, needle: str, timeout: float = 120):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.pump(0.8)
            try:
                txt = read_dx10_sysgen_text(dsk, sys_name, fname)
                if txt and needle in txt:
                    self.pump(0.5)
                    return txt
            except Exception:
                pass
        return read_dx10_sysgen_text(dsk, sys_name, fname)

    def wait_file_quiescent(self, path: Path, pre_size: int, min_delta: int = 1,
                            start_timeout: float = 20.0, idle_sec: float = 1.5,
                            max_total: float = 90.0) -> int:
        """Wait for a printer output file to grow beyond pre_size and finish writing."""
        t0 = time.monotonic()
        last_sz = pre_size
        last_change = t0
        started = False
        while time.monotonic() - t0 < max_total:
            self.pump(0.15)
            cur = path.stat().st_size if path.exists() else 0
            if cur != last_sz:
                last_sz = cur
                last_change = time.monotonic()
                if cur >= pre_size + min_delta:
                    started = True
            if started and (time.monotonic() - last_change) >= idle_sec:
                return last_sz
            if not started and (time.monotonic() - t0) >= start_timeout:
                return last_sz
        return last_sz

    def close(self):
        if self.proc.poll() is None:
            self.send(b"\x05", target=0, delay=0.15)
            self.send(b"q\n", target=0, delay=0.15)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                self.proc.wait(timeout=5)
        if self.vdt:
            self.vdt.close()
        if self.vdt2:
            self.vdt2.close()
        os.close(self.master)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, required=True, help="Input DS300 .dsk or .dsk.gz (never modified)")
    ap.add_argument("--expect-sha256", default=None, help="Optional expected SHA-256 of --image")
    ap.add_argument("--expect-cylinders", type=int, choices=[803, 815], default=None,
                    help="Optional cylinder gate (803 for dry-run, 815 for SVS-corrected image)")
    ap.add_argument("--volume", default="SYS300", help="Volume name (default: SYS300)")
    ap.add_argument("--input-config", default="D300", help="Base SYSGEN configuration (default: D300)")
    ap.add_argument("--system-name", default="S300D", help="Output system name, 1..5 chars (default: S300D)")
    ap.add_argument("--output-dir", type=Path, required=True, help="NEW evidence directory outside CpuBoard")
    ap.add_argument("--save-regen-dsk", action="store_true",
                    help="Save regenerated working .dsk and .dsk.gz into <output-dir>/regen-media/")
    ap.add_argument("--base-port", type=int, default=24300, help="Base TCP port for VDTs (default: 24300)")
    ap.add_argument("--drive-url", default=DRIVE_REF_URL, help="Reference archive URL recorded in receipt")
    args = ap.parse_args()

    image = args.image.resolve()
    out = args.output_dir.resolve()
    if PROJECT.parent.resolve() in out.parents or out == PROJECT.parent.resolve():
        raise SystemExit("ERROR: --output-dir must be outside the CpuBoard repository")
    if out.exists():
        raise SystemExit(f"ERROR: --output-dir already exists: {out}")
    if not re.fullmatch(r"[A-Z0-9]{1,5}", args.system_name):
        raise SystemExit("ERROR: --system-name must be 1..5 uppercase alphanumeric chars")

    input_sha_before = sha256_file(image)
    if args.expect_sha256 and input_sha_before != args.expect_sha256.lower():
        raise SystemExit(f"ERROR: Input SHA-256 mismatch: {input_sha_before} != {args.expect_sha256}")

    out.mkdir(parents=True)
    (out / "dx10-extracted").mkdir()
    (out / "lp-prints").mkdir()
    (out / "screens").mkdir()

    receipt = {
        "schema": "myti990-w3-s300d-regen/1",
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "input_image": str(image),
        "input_sha256_before": input_sha_before,
        "reference_drive_folder_url": args.drive_url,
        "volume": args.volume,
        "input_config": args.input_config,
        "system_name": args.system_name,
        "lp_assignments": [
            {"device": "LP01", "cru": ">0180", "irq": 14, "probe": ">019E"},
            {"device": "LP02", "cru": ">0220", "irq": 14, "probe": ">023E"},
            {"device": "LP03", "cru": ">0240", "irq": 14, "probe": ">025E"},
            {"device": "LP04", "cru": ">0260", "irq": 14, "probe": ">027E"},
            {"device": "LP05", "cru": ">0280", "irq": 14, "probe": ">029E"},
            {"device": "LP06", "cru": ">02A0", "irq": 14, "probe": ">02BE"},
        ],
        "stages": {},
        "svs_printers": {},
        "pf_prints": {},
    }

    with tempfile.TemporaryDirectory(prefix="w3-s300d-regen-") as tmp_str:
        work = Path(tmp_str)
        dsk = work / "working.dsk"
        if image.suffix.lower() == ".gz":
            with gzip.open(image, "rb") as src_f, dsk.open("wb") as dst_f:
                shutil.copyfileobj(src_f, dst_f, length=1024 * 1024)
        else:
            shutil.copyfile(image, dsk)

        geom = inspect_ds300_header(dsk)
        receipt["input_geometry"] = geom
        if args.expect_cylinders is not None and geom["cylinders"] != args.expect_cylinders:
            raise SystemExit(
                f"ERROR: Cylinder gate mismatch: got {geom['cylinders']}, expected {args.expect_cylinders}"
            )

        rom = work / "ti990-10.rom"
        receipt["rom_sha256"] = extract_rom_1024(rom)

        exe = work / "sim990"
        build_cmd = [
            "gcc", "-DUNIX", "-DLINUX", "-DANSICRT", "-DSIM990_LP01_CANDIDATE",
            "-O2", "-I", str(VENDOR),
            *[str(VENDOR / f"{s}.c") for s in SOURCES],
            "-pthread", "-o", str(exe)
        ]
        b = subprocess.run(build_cmd, capture_output=True, text=True)
        if b.returncode != 0:
            raise RuntimeError(f"sim990 build failed:\n{b.stderr}")
        receipt["sim990_sha256"] = sha256_file(exe)
        receipt["sim990_build_warning_lines"] = len(b.stderr.splitlines())

        # ==================== SESSION 1: REGEN (XGEN -> ALGS -> PGS -> IGS) ====================
        print(f"=== SESSION 1: BOOT {args.input_config} -> XGEN -> ALGS -> PGS -> IGS ({args.system_name}) ===",
              flush=True)
        s1 = Session(exe, rom, work, port=args.base_port)
        try:
            s1.send(b"b d0\n", target=0, delay=0.4)
            assert s1.wait_raw(b"SYSTEM IPL", timeout=15), f"IPL failed:\n{s1.term.text()}"
            s1.send(b"\x1b[21~", delay=0.2)
            s1.send(b"!", delay=0.4)
            receipt["stages"]["base_boot"] = "PASS"

            # XGEN (GEN990)
            s1.cmd("XGEN", "EXECUTE SYSTEM GENERATION UTILITY")
            off = len(s1.raw)
            s1.field("DS01")
            s1.field(args.input_config)
            s1.field(args.system_name)
            assert s1.wait_raw(b"DEVICE TYPE?", offset=off, timeout=15)
            for addr in (">0220", ">0240", ">0260", ">0280", ">02A0"):
                s1.enter("LP", delay=0.3)
                s1.enter("FILE", delay=0.3)
                s1.enter("PARALLEL", delay=0.3)
                s1.enter("NO", delay=0.3)
                s1.enter("60", delay=0.3)
                s1.enter(addr, delay=0.3)
                s1.enter("14", delay=0.35)
            s1.enter("", delay=0.4)
            s1.enter("BUILD", delay=0.4)
            off = len(s1.raw)
            s1.enter("YES", delay=0.5)
            assert s1.wait_raw(b"GEN990 TERMINATED", offset=off, timeout=60)
            (out / "screens/xgen.txt").write_text(s1.term.text() + "\n", encoding="utf-8")
            receipt["stages"]["xgen"] = "PASS"
            print("PASS: XGEN BUILD complete", flush=True)

            # ALGS
            s1.cmd("ALGS", "ASSEMBLE AND LINK GENERATED SYSTEM")
            s1.field("DS01")
            s1.field("DS01")
            s1.field(args.system_name)
            s1.field("")
            s1.field("")
            algs_txt = s1.wait_disk_file(dsk, args.system_name, "ALGSLIST", "ALGS - NORMAL TERMINATION", timeout=120)
            assert algs_txt and "ALGS - NORMAL TERMINATION" in algs_txt, "ALGS failed"
            s1.pump(4.0)  # Let ALGS batch job finish closing before queuing PGS
            receipt["stages"]["algs"] = "PASS"
            print("PASS: ALGS normal termination", flush=True)

            # PGS
            s1.cmd("PGS", "PATCH GENERATED SYSTEM")
            s1.field(args.volume)
            s1.field(args.volume)
            s1.field(args.system_name)
            s1.field("")
            pgs_txt = s1.wait_disk_file(dsk, args.system_name, "PGSLIST", "BOOTABLE", timeout=120)
            assert pgs_txt and "BOOTABLE" in pgs_txt, "PGS did not reach BOOTABLE"
            receipt["stages"]["pgs"] = "PASS"
            print("PASS: PGS completed (SYSTEM BOOTABLE)", flush=True)

            # IGS
            s1.cmd("IGS", "INSTALL GENERATED SYSTEM")
            s1.field(args.volume)
            s1.field(args.system_name)
            s1.pump(3.0)
            igs_txt = s1.term.text()
            (out / "screens/igs.txt").write_text(igs_txt + "\n", encoding="utf-8")
            assert f"PRIMARY SYSTEM = {args.system_name}" in igs_txt, f"IGS unexpected:\n{igs_txt}"
            receipt["stages"]["igs"] = "PASS"
            print(f"PASS: IGS installed PRIMARY={args.system_name}, SECONDARY={args.input_config}", flush=True)
        finally:
            s1.close()

        # Extract DX10 SYSGEN files directly from disposable disk for comparison
        for fn in ("CONFIG", "D$SOURCE", "D$LIST", "ALGSLIST", "LINKMAP", "PATCHFIL", "PGSLIST", "ERRFIL"):
            txt = read_dx10_sysgen_text(dsk, args.system_name, fn)
            if txt is not None:
                (out / "dx10-extracted" / f"{fn}.txt").write_text(txt + "\n", encoding="utf-8")

        # Clear pre-boot printer output files
        for i in range(1, 7):
            p = work / f"lp0{i}.out"
            if p.exists():
                p.unlink()

        # ==================== SESSION 2: BOOT S300D + 6-LP SVS/LTS + PF PRINTS ====================
        print(f"\n=== SESSION 2: REBOOT INTO {args.system_name} + 6-LP IRQ14 + PF PRINT EVIDENCE ===",
              flush=True)
        s2 = Session(exe, rom, work, port=args.base_port + 10, connect_vdt2=True)
        try:
            s2.send(b"b d0\n", target=0, delay=0.4)
            ok_ipl = s2.wait_raw(f'DX10 "{args.system_name}'.encode("ascii"), timeout=20)
            ipl_txt = s2.term.text()
            (out / "screens/s300d-ipl.txt").write_text(ipl_txt + "\n", encoding="utf-8")
            assert ok_ipl, f"Did not boot into {args.system_name}:\n{ipl_txt}"
            receipt["stages"]["regen_boot"] = "PASS"
            print(f"PASS: Booted {args.system_name}", flush=True)

            s2.send(b"\x1b[21~", target=1, delay=0.2)
            s2.send(b"!", target=1, delay=0.4)
            s2.send(b"\x1b[21~", target=2, delay=0.2)
            s2.send(b"!", target=2, delay=0.4)

            # 1) Individual SVS (SHORT=YES) across all six LP01..LP06
            for i in range(1, 7):
                lp = f"LP0{i}"
                lp_path = work / f"lp0{i}.out"
                pre = lp_path.stat().st_size if lp_path.exists() else 0
                s2.cmd("SVS", "SHOW VOLUME STATUS", target=1)
                s2.field(args.volume, target=1)
                s2.field("", target=1)
                s2.field(lp, target=1)
                s2.field("YES", target=1)
                post = s2.wait_file_quiescent(lp_path, pre, min_delta=80, start_timeout=15, idle_sec=0.6)
                chunk = lp_path.read_bytes()[pre:post]
                assert b"VOLUME NAME: " + args.volume.encode() in chunk, f"{lp} SVS missing volume header"
                receipt["svs_printers"][lp] = {
                    "bytes": len(chunk),
                    "sha256": hashlib.sha256(chunk).hexdigest(),
                }
                print(f"  SVS -> {lp}: {len(chunk)} B (PASS)", flush=True)

            # 2) Concurrent ST01->LP02 + ST02->LP05 LTS on shared IRQ14
            pre2 = (work / "lp02.out").stat().st_size
            pre5 = (work / "lp05.out").stat().st_size
            s2.cmd("LTS", "LIST TERMINAL STATUS", target=1)
            s2.field("", target=1)
            s2.cmd("LTS", "LIST TERMINAL STATUS", target=2)
            s2.field("", target=2)
            s2.field("LP02", target=1, delay=0.05)
            s2.field("LP05", target=2, delay=0.05)
            post2 = s2.wait_file_quiescent(work / "lp02.out", pre2, min_delta=100, start_timeout=15, idle_sec=0.8)
            post5 = s2.wait_file_quiescent(work / "lp05.out", pre5, min_delta=100, start_timeout=15, idle_sec=0.8)
            c2 = (work / "lp02.out").read_bytes()[pre2:post2]
            c5 = (work / "lp05.out").read_bytes()[pre5:post5]
            receipt["concurrent_lts"] = {
                "LP02_bytes": len(c2),
                "LP02_sha256": hashlib.sha256(c2).hexdigest(),
                "LP05_bytes": len(c5),
                "LP05_sha256": hashlib.sha256(c5).hexdigest(),
                "bit_identical": c2 == c5,
            }
            assert len(c2) > 100 and len(c5) > 100 and c2 == c5, "Concurrent LTS mismatch"
            print(f"  Concurrent LTS -> LP02 ({len(c2)} B) & LP05 ({len(c5)} B), identical={c2 == c5} (PASS)",
                  flush=True)

            # 3) Native DX10 PF (PRINT FILE) of compilation, linkmap, patchfil, algslist, pgslist onto LPs!
            pf_jobs = [
                ("LP01", 1, "D$LIST",   "pf_LP01_D_LIST.prn"),
                ("LP03", 3, "LINKMAP",  "pf_LP03_LINKMAP.prn"),
                ("LP04", 4, "PATCHFIL", "pf_LP04_PATCHFIL.prn"),
                ("LP05", 5, "ALGSLIST", "pf_LP05_ALGSLIST.prn"),
                ("LP06", 6, "PGSLIST",  "pf_LP06_PGSLIST.prn"),
            ]
            for lp, idx, member, out_name in pf_jobs:
                lp_path = work / f"lp0{idx}.out"
                pre = lp_path.stat().st_size if lp_path.exists() else 0
                src_acnm = f"DS01.S$SYSGEN.{args.system_name}.{member}"
                print(f"  PF {src_acnm} -> {lp} ...", flush=True)
                s2.cmd("PF", "PRINT FILE", target=1)
                # PF fields: FILE PATHNAME(S), ANSI FORMAT?, LISTING DEVICE, DELETE AFTER PRINTING?, LINES/PAGE, PAGE EJECT?
                s2.field(src_acnm, target=1)
                s2.field("NO", target=1)
                s2.field(lp, target=1)
                s2.field("NO", target=1)
                s2.field("", target=1)
                s2.field("NO", target=1)
                post = s2.wait_file_quiescent(lp_path, pre, min_delta=50, start_timeout=25,
                                              idle_sec=2.0, max_total=120)
                chunk = lp_path.read_bytes()[pre:post]
                dst = out / "lp-prints" / out_name
                dst.write_bytes(chunk)
                lines_cnt = chunk.count(b"\n") or chunk.count(b"\r")
                receipt["pf_prints"][member] = {
                    "printer": lp,
                    "dx10_path": src_acnm,
                    "output_file": f"lp-prints/{out_name}",
                    "bytes": len(chunk),
                    "approx_lines": lines_cnt,
                    "sha256": hashlib.sha256(chunk).hexdigest(),
                }
                print(f"    -> captured {len(chunk)} B (~{lines_cnt} lines) to {out_name}", flush=True)
                assert len(chunk) > 0, f"PF {src_acnm} -> {lp} produced 0 bytes!"
                # Clear completed PF screen if needed
                s2.send(b"\x1b[21~", target=1, delay=0.25)

            # Copy complete raw per-LP streams as well
            for i in range(1, 7):
                src = work / f"lp0{i}.out"
                if src.exists():
                    shutil.copyfile(src, out / "lp-prints" / f"lp0{i}_full.out")
            receipt["stages"]["pf_regen_evidence"] = "PASS"
        finally:
            s2.close()

        # Save regenerated disposable .dsk and .dsk.gz if requested
        if args.save_regen_dsk:
            media_out = out / "regen-media"
            media_out.mkdir()
            dsk_name = f"{args.volume}-{args.system_name}-{geom['cylinders']}cyl-regen.dsk"
            dsk_dst = media_out / dsk_name
            shutil.copyfile(dsk, dsk_dst)
            gz_dst = media_out / (dsk_name + ".gz")
            with dsk_dst.open("rb") as fi, gzip.open(gz_dst, "wb", compresslevel=6) as fo:
                shutil.copyfileobj(fi, fo, length=1024 * 1024)
            receipt["saved_regen_media"] = {
                "dsk": f"regen-media/{dsk_name}",
                "dsk_bytes": dsk_dst.stat().st_size,
                "dsk_sha256": sha256_file(dsk_dst),
                "dsk_gz": f"regen-media/{dsk_name}.gz",
                "dsk_gz_bytes": gz_dst.stat().st_size,
                "dsk_gz_sha256": sha256_file(gz_dst),
            }
            print(f"Saved regenerated disk: {dsk_dst} ({dsk_dst.stat().st_size} B) & {gz_dst} ({gz_dst.stat().st_size} B)",
                  flush=True)

    # Verify original input image was never modified
    input_sha_after = sha256_file(image)
    receipt["input_sha256_after"] = input_sha_after
    assert input_sha_after == input_sha_before, "CRITICAL: Input image SHA-256 changed!"
    receipt["status"] = "W3_REGEN_AND_PF_EVIDENCE_PASS"

    (out / "W3-REGEN-RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    # Write SHA256SUMS.txt covering all generated evidence files
    sums = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS.txt":
            rel = p.relative_to(out).as_posix()
            sums.append(f"{sha256_file(p)}  {rel}")
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")

    print("\n=== W3 REGEN + PF EVIDENCE COMPLETE ===")
    print(json.dumps({
        "status": receipt["status"],
        "cylinders": receipt["input_geometry"]["cylinders"],
        "stages": receipt["stages"],
        "pf_prints": {k: {"printer": v["printer"], "bytes": v["bytes"]} for k, v in receipt["pf_prints"].items()},
        "saved_regen_media": receipt.get("saved_regen_media"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
