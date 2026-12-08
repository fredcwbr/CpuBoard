#!/usr/bin/env python3
"""
TI-990 / TMS99000 VT102 PTY Multiplexer & Demultiplexer
Exposes 4 Linux PTYs (/tmp/ti990_tty0 .. /tmp/ti990_tty3) multiplexed over
a single RP2040 USB serial port (/dev/ttyACM0) using the 0x1D escape protocol.

Usage:
    python3 tools/ti990_mux.py --port /dev/ttyACM0 --channels 4

Then in separate tmux panes:
    picocom /tmp/ti990_tty0
    picocom /tmp/ti990_tty1
"""

import argparse
import os
import pty
import select
import signal
import sys
import termios
import threading
import time

MUX_ESC = 0x1D


class TI911FrameBuffer:
    """80x24 Virtual TI-911 VDT Framebuffer with VT102 differential PTY dispatch."""

    def __init__(self, rows: int = 24, cols: int = 80) -> None:
        self.rows = rows
        self.cols = cols
        self.lock = threading.Lock()
        self.cells = [[" "] * cols for _ in range(rows)]
        self.last_sent = [[" "] * cols for _ in range(rows)]
        self.row = 0
        self.col = 0
        self._esc_state = 0  # 0=normal, 1=ESC, 2=CSI
        self._csi_buf = ""
        self._dirty_all = True

    def clear(self) -> None:
        for r in range(self.rows):
            self.cells[r] = [" "] * self.cols
        self.row = 0
        self.col = 0
        self._dirty_all = True

    def feed(self, data: bytes) -> None:
        with self.lock:
            for b in data:
                if self._esc_state == 1:
                    if b == ord("["):
                        self._esc_state = 2
                        self._csi_buf = ""
                    else:
                        self._esc_state = 0
                    continue
                if self._esc_state == 2:
                    ch = chr(b)
                    if ch.isdigit() or ch == ";":
                        self._csi_buf += ch
                        continue
                    self._esc_state = 0
                    if ch in ("H", "f"):
                        parts = self._csi_buf.split(";") if self._csi_buf else []
                        r = int(parts[0]) - 1 if len(parts) >= 1 and parts[0].isdigit() else 0
                        c = int(parts[1]) - 1 if len(parts) >= 2 and parts[1].isdigit() else 0
                        self.row = max(0, min(self.rows - 1, r))
                        self.col = max(0, min(self.cols - 1, c))
                    elif ch == "J" and self._csi_buf in ("2", ""):
                        self.clear()
                    elif ch == "A":
                        self.row = max(0, self.row - 1)
                    continue

                if b == 0x1B:
                    self._esc_state = 1
                elif b == 0x0C:  # TI-911 Clear Screen
                    self.clear()
                elif b == 0x0E:  # TI-911 Home
                    self.row = 0
                    self.col = 0
                elif b == 0x0B:  # TI-911 Up
                    self.row = max(0, self.row - 1)
                elif b == 0x0D:
                    self.col = 0
                elif b == 0x0A:
                    self.row = min(self.rows - 1, self.row + 1)
                elif b == 0x08:
                    self.col = max(0, self.col - 1)
                elif 0x20 <= b <= 0x7E:
                    self.cells[self.row][self.col] = chr(b)
                    self.col += 1
                    if self.col >= self.cols:
                        self.col = 0
                        self.row = (self.row + 1) % self.rows

    def diff_vt102(self, force_full: bool = False) -> bytes:
        with self.lock:
            out = bytearray()
            full = force_full or self._dirty_all
            if full:
                out.extend(b"\x1b[2J\x1b[H")
                self._dirty_all = False
            for r in range(self.rows):
                c = 0
                while c < self.cols:
                    if not full and self.cells[r][c] == self.last_sent[r][c]:
                        c += 1
                        continue
                    start = c
                    run = []
                    while c < self.cols and (full or self.cells[r][c] != self.last_sent[r][c]):
                        ch = self.cells[r][c]
                        run.append(ch)
                        self.last_sent[r][c] = ch
                        c += 1
                    if full and all(x == " " for x in run):
                        continue
                    out.extend(f"\x1b[{r + 1};{start + 1}H".encode("ascii"))
                    out.extend("".join(run).encode("ascii"))
            out.extend(f"\x1b[{self.row + 1};{self.col + 1}H".encode("ascii"))
            return bytes(out)

    def snapshot(self):
        with self.lock:
            return ["".join(r) for r in self.cells], self.row, self.col


def start_fb_gui(fbs: dict, masters: list) -> None:
    """Optional Tk GUI panel showing live 80x24 virtual TI-911 framebuffers."""
    def _run():
        try:
            import tkinter as tk
        except Exception as e:
            print(f"[GUI] tkinter unavailable: {e}", flush=True)
            return
        root = tk.Tk()
        root.title("TI-990 Virtual TI-911 Framebuffer Inspector")
        root.configure(bg="#111111")

        top = tk.Frame(root, bg="#111111")
        top.pack(fill="x", padx=6, pady=4)
        sel_ch = tk.IntVar(value=1 if 1 in fbs else 0)
        for ch in sorted(fbs.keys()):
            tk.Radiobutton(
                top, text=f"T{ch}", variable=sel_ch, value=ch,
                bg="#111111", fg="#33FF66", selectcolor="#222222",
                activebackground="#222222", activeforeground="#33FF66",
            ).pack(side="left", padx=4)

        status_lbl = tk.Label(top, text="Cursor: (1, 1)", bg="#111111", fg="#AAAAAA", font=("Monospace", 10))
        status_lbl.pack(side="left", padx=12)

        def _force_redraw():
            ch = sel_ch.get()
            if ch in fbs:
                try:
                    os.write(masters[ch], fbs[ch].diff_vt102(force_full=True))
                except OSError:
                    pass

        tk.Button(top, text="Redraw PTY", command=_force_redraw, bg="#222222", fg="#EEEEEE").pack(side="right")

        txt = tk.Text(
            root, width=80, height=24, bg="#081208", fg="#33FF66",
            insertbackground="#33FF66", font=("Monospace", 11), state="disabled",
            bd=2, relief="sunken",
        )
        txt.pack(padx=6, pady=(0, 6))

        def _refresh():
            ch = sel_ch.get()
            if ch in fbs:
                lines, r, c = fbs[ch].snapshot()
                status_lbl.config(text=f"T{ch} Cursor: (row {r + 1}, col {c + 1})")
                txt.config(state="normal")
                txt.delete("1.0", "end")
                txt.insert("1.0", "\n".join(lines))
                txt.config(state="disabled")
            root.after(120, _refresh)

        _refresh()
        root.mainloop()

    t = threading.Thread(target=_run, daemon=True)
    t.start()

# VT102 escape sequences -> TI-911 VDT codes
VT102_TO_TI911 = {
    b"\x1b[A":   b"\x0b",  # Up
    b"\x1b[B":   b"\x0a",  # Down
    b"\x1b[C":   b"\x0c",  # Right
    b"\x1b[D":   b"\x08",  # Left
    b"\x1b[H":   b"\x0e",  # Home
    b"\x1b[1~":  b"\x0e",  # Home (VT220)
    b"\x1bOP":   b"\x81",  # F1
    b"\x1bOQ":   b"\x82",  # F2
    b"\x1bOR":   b"\x83",  # F3
    b"\x1bOS":   b"\x84",  # F4
    b"\x1b[15~": b"\x85",  # F5
    b"\x1b[17~": b"\x86",  # F6
    b"\x1b[18~": b"\x87",  # F7
    b"\x1b[19~": b"\x88",  # F8
    b"\x1b[20~":   b"\x9b",  # F9  -> TI-911 CMD (per sim990/sim911.c)
    b"\x1b[21~":   b"\x9c",  # F10 -> TI-911 GOLD
    b"\x1b[23~":   b"\x8e",  # F11 -> TI-911 ERASE FIELD (0x8E)
    b"\x1b[24~":   b"\x8f",  # F12 -> TI-911 ERASE INPUT (0x8F)
    b"\x1b[20;2~": b"\x9b",  # Shift+F9  -> CMD (LXDE-safe)
    b"\x1b[21;2~": b"\x9c",  # Shift+F10 -> GOLD (LXDE-safe)
    b"\x1b[23;2~": b"\x8e",  # Shift+F11 -> ERASE FIELD (LXDE-safe)
    b"\x1b[24;2~": b"\x8f",  # Shift+F12 -> ERASE INPUT (LXDE-safe)
    b"\x07":       b"\x9c",  # Ctrl-G -> TI-911 GOLD
    b"\x0b":       b"\x9b",  # Ctrl-K -> TI-911 CMD
    b"\x05":       b"\x8e",  # Ctrl-E -> TI-911 ERASE FIELD
    b"\x15":       b"\x8f",  # Ctrl-U -> TI-911 ERASE INPUT
}


def translate_vt102_to_ti911(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        matched = False
        if data[i] in (0x1B, 0x07, 0x0B, 0x05, 0x15):
            for seq, repl in VT102_TO_TI911.items():
                if data.startswith(seq, i):
                    out.extend(repl)
                    i += len(seq)
                    matched = True
                    break
        if not matched:
            b = data[i]
            out.append(0x08 if b == 0x7F else b)  # DEL -> BS
            i += 1
    return bytes(out)


def translate_ti911_to_vt102(data: bytes) -> bytes:
    out = bytearray()
    for b in data:
        if b == 0x0C:      # TI-911 Clear Screen -> VT102 ED + Home
            out.extend(b"\x1b[2J\x1b[H")
        elif b == 0x0E:    # TI-911 Home -> VT102 Home
            out.extend(b"\x1b[H")
        elif b == 0x0B:    # TI-911 Cursor Up -> VT102 CUU
            out.extend(b"\x1b[A")
        else:
            out.append(b)
    return bytes(out)


def _fmt_bytes(data: bytes, max_len: int = 32) -> str:
    clip = data[:max_len]
    hx = " ".join(f"{b:02X}" for b in clip)
    asc = "".join(chr(b) if 32 <= b < 127 else "." for b in clip)
    more = f" (+{len(data) - max_len}B)" if len(data) > max_len else ""
    return f"[{hx}] '{asc}'{more}"


def _ts() -> str:
    now = time.time()
    lt = time.localtime(now)
    return f"{lt.tm_hour:02d}:{lt.tm_min:02d}:{lt.tm_sec:02d}.{int((now % 1.0) * 1000):03d}"


def _log_rx(ch: int, data: bytes) -> None:
    # Suppress pure LED telemetry frames (\x1e...\x1f) on Ch 0
    if ch == 0 and data.startswith(b"\x1e") and data.endswith(b"\x1f"):
        return
    print(f"{_ts()} T{ch}<<< {_fmt_bytes(data)}", flush=True)


def set_raw(fd: int) -> None:
    attrs = termios.tcgetattr(fd)
    attrs[0] &= ~(termios.IGNBRK | termios.BRKINT | termios.PARMRK |
                  termios.ISTRIP | termios.INLCR | termios.IGNCR |
                  termios.ICRNL | termios.IXON)
    attrs[1] &= ~termios.OPOST
    attrs[2] = (attrs[2] & ~(termios.CSIZE | termios.PARENB)) | termios.CS8
    attrs[3] &= ~(termios.ECHO | termios.ECHONL | termios.ICANON |
                  termios.ISIG | termios.IEXTEN)
    attrs[6][termios.VMIN] = 1
    attrs[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, attrs)


def main() -> None:
    ap = argparse.ArgumentParser(description="TI-990 / TMS99000 VT102 PTY Mux/Demux")
    ap.add_argument("--port", default="/dev/ttyACM0", help="RP2040 serial port")
    ap.add_argument("--channels", type=int, default=10, choices=range(1, 11), help="Number of PTYs (1..10)")
    ap.add_argument("--prefix", default="/tmp/ti990_tty", help="Symlink prefix")
    ap.add_argument("--ti911", action="store_true", help="Enable VT102 <-> TI-911 VDT translation & virtual framebuffers")
    ap.add_argument("--gui", action="store_true", help="Open live Tk Virtual Framebuffer debug panel")
    args = ap.parse_args()

    ser_fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    set_raw(ser_fd)

    masters = []
    slaves = []
    links = []
    for ch in range(args.channels):
        m_fd, s_fd = pty.openpty()
        set_raw(m_fd)
        os.set_blocking(m_fd, False)
        sname = os.ttyname(s_fd)
        link = f"{args.prefix}{ch}"
        if os.path.lexists(link):
            os.unlink(link)
        os.symlink(sname, link)
        masters.append(m_fd)
        slaves.append(s_fd)
        links.append(link)
        print(f"Channel {ch} (CRU 0x{0x80 + ch*0x40:04X}): {link} -> {sname}")

    fbs = {ch: TI911FrameBuffer(24, 80) for ch in range(1, args.channels)}
    if args.gui and fbs:
        start_fb_gui(fbs, masters)

    print(f"Multiplexing {args.channels} VT102 PTYs over {args.port} "
          f"(TI-911 translation: {'ON' if args.ti911 else 'OFF'}, "
          f"VFB: {len(fbs)}x 80x24). Press Ctrl-C to stop.")

    running = True

    def stop_handler(_sig, _frm):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop_handler)
    signal.signal(signal.SIGTERM, stop_handler)

    rx_ch = 0
    rx_esc = False
    tx_ch = -1  # Force explicit 0x1D <ch> prefix on first byte after restart

    try:
        while running:
            rlist, _, _ = select.select([ser_fd] + masters, [], [], 0.2)
            for fd in rlist:
                if fd == ser_fd:
                    chunks = []
                    total_len = 0
                    while total_len < 4096:
                        try:
                            chunk = os.read(ser_fd, 4096 - total_len)
                        except BlockingIOError:
                            break
                        if not chunk:
                            break
                        chunks.append(chunk)
                        total_len += len(chunk)
                        # Brief 2ms check to coalesce multi-packet USB bursts without adding lag
                        if not select.select([ser_fd], [], [], 0.002)[0]:
                            break
                    data = b"".join(chunks)
                    if not data:
                        continue
                    out = bytearray()
                    for b in data:
                        if rx_esc:
                            rx_esc = False
                            if b == MUX_ESC:
                                out.append(MUX_ESC)
                            elif ord("0") <= b < ord("0") + args.channels:
                                if out:
                                    raw_out = bytes(out)
                                    _log_rx(rx_ch, raw_out)
                                    if args.ti911 and rx_ch in fbs:
                                        fbs[rx_ch].feed(raw_out)
                                        payload = fbs[rx_ch].diff_vt102()
                                    else:
                                        payload = translate_ti911_to_vt102(raw_out) if args.ti911 else raw_out
                                    if payload:
                                        os.write(masters[rx_ch], payload)
                                    out.clear()
                                rx_ch = b - ord("0")
                        elif b == MUX_ESC:
                            rx_esc = True
                        else:
                            out.append(b)
                    if out:
                        raw_out = bytes(out)
                        _log_rx(rx_ch, raw_out)
                        if args.ti911 and rx_ch in fbs:
                            fbs[rx_ch].feed(raw_out)
                            payload = fbs[rx_ch].diff_vt102()
                        else:
                            payload = translate_ti911_to_vt102(raw_out) if args.ti911 else raw_out
                        if payload:
                            os.write(masters[rx_ch], payload)
                else:
                    ch = masters.index(fd)
                    try:
                        raw = os.read(fd, 512)
                    except BlockingIOError:
                        continue
                    if not raw:
                        continue
                    data = translate_vt102_to_ti911(raw) if args.ti911 else raw
                    print(f"{_ts()} T{ch}>>> {_fmt_bytes(raw)} => {_fmt_bytes(data)}", flush=True)
                    pkt = bytearray()
                    if tx_ch != ch:
                        pkt.extend([MUX_ESC, ord("0") + ch])
                        tx_ch = ch
                    for b in data:
                        if b == MUX_ESC:
                            pkt.append(MUX_ESC)
                        pkt.append(b)
                    os.write(ser_fd, pkt)
    finally:
        for link in links:
            if os.path.lexists(link):
                os.unlink(link)
        for fd in masters + slaves:
            os.close(fd)
        os.close(ser_fd)
        print("\nStopped and cleaned up PTY symlinks.")


if __name__ == "__main__":
    main()
