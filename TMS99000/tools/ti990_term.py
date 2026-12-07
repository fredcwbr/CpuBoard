#!/usr/bin/env python3
"""
TI-990 / TI-911 VDT Terminal Client (replaces picocom)

Connects directly to a mux PTY (default /tmp/ti990_tty1) in raw mode with
clean VT102 pass-through and full TI-911 function-key support:
  F1..F8  -> TI-911 F1..F8 (0x81..0x88)
  F9      -> TI-911 CMD         (0x9B)   [also Ctrl-K]
  F10     -> TI-911 GOLD        (0x9C)   [also Ctrl-G]
  F11     -> TI-911 ERASE FIELD (0x80)
  F12     -> TI-911 ERASE INPUT (0x81)
  Arrows  -> TI-911 Up/Down/Left/Right (0x0B/0x0A/0x08/0x0C)
  Home    -> TI-911 Home (0x0E)
  Ctrl-]  -> Exit terminal cleanly

Usage:
    python3 tools/ti990_term.py --port /tmp/ti990_tty1
"""

import argparse
import os
import select
import signal
import sys
import termios
import tty

KEYMAP = {
    b"\x1b[A":   b"\x0b",  # Up
    b"\x1b[B":   b"\x0a",  # Down
    b"\x1b[C":   b"\x0c",  # Right
    b"\x1b[D":   b"\x08",  # Left
    b"\x1b[H":   b"\x0e",  # Home
    b"\x1b[1~":  b"\x0e",  # Home (VT220)
    b"\x1bOH":   b"\x0e",  # Home (xterm)
    b"\x1bOP":   b"\x81",  # F1
    b"\x1bOQ":   b"\x82",  # F2
    b"\x1bOR":   b"\x83",  # F3
    b"\x1bOS":   b"\x84",  # F4
    b"\x1b[11~": b"\x81",  # F1 (vt220)
    b"\x1b[12~": b"\x82",  # F2
    b"\x1b[13~": b"\x83",  # F3
    b"\x1b[14~": b"\x84",  # F4
    b"\x1b[15~": b"\x85",  # F5
    b"\x1b[17~": b"\x86",  # F6
    b"\x1b[18~": b"\x87",  # F7
    b"\x1b[19~": b"\x88",  # F8
    b"\x1b[20~":   b"\x9b",  # F9  -> CMD
    b"\x1b[21~":   b"\x9c",  # F10 -> GOLD
    b"\x1b[23~":   b"\x80",  # F11 -> ERASE FIELD
    b"\x1b[24~":   b"\x81",  # F12 -> ERASE INPUT
    b"\x1b[20;2~": b"\x9b",  # Shift+F9  -> CMD (LXDE-safe)
    b"\x1b[21;2~": b"\x9c",  # Shift+F10 -> GOLD (LXDE-safe)
    b"\x1b[23;2~": b"\x80",  # Shift+F11 -> ERASE FIELD (LXDE-safe)
    b"\x1b[24;2~": b"\x81",  # Shift+F12 -> ERASE INPUT (LXDE-safe)
    b"\x07":       b"\x9c",  # Ctrl-G -> GOLD
    b"\x0b":       b"\x9b",  # Ctrl-K -> CMD
    b"\x05":       b"\x80",  # Ctrl-E -> ERASE FIELD
    b"\x15":       b"\x81",  # Ctrl-U -> ERASE INPUT
}


def translate_keys(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        matched = False
        if data[i] in (0x1B, 0x07, 0x0B, 0x05, 0x15):
            for seq, repl in KEYMAP.items():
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


def main() -> None:
    ap = argparse.ArgumentParser(description="TI-911 VDT Terminal Client")
    ap.add_argument("--port", default="/tmp/ti990_tty1", help="Mux PTY path")
    ap.add_argument("--raw-keys", action="store_true",
                    help="Pass keys raw (use when ti990_mux.py already runs with --ti911)")
    args = ap.parse_args()

    pty_fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    stdin_fd = sys.stdin.fileno()
    stdout_fd = sys.stdout.fileno()
    old_tty = termios.tcgetattr(stdin_fd)

    running = True

    def _stop(_sig, _frm):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    try:
        tty.setraw(stdin_fd)
        # Clear screen and show clean status header until DX10 draws
        os.write(stdout_fd, b"\x1b[2J\x1b[H")
        msg = (f"[ti990_term connected to {args.port} | "
               f"F9/Ctrl-K=CMD  F10/Ctrl-G=GOLD  F11=ERASE-FLD  F12=ERASE-INP  Ctrl-]=Quit]\r\n")
        os.write(stdout_fd, msg.encode("ascii"))

        while running:
            rlist, _, _ = select.select([stdin_fd, pty_fd], [], [], 0.2)
            for fd in rlist:
                if fd == pty_fd:
                    try:
                        data = os.read(pty_fd, 4096)
                    except BlockingIOError:
                        continue
                    if not data:
                        running = False
                        break
                    os.write(stdout_fd, data)
                elif fd == stdin_fd:
                    raw = os.read(stdin_fd, 64)
                    if not raw:
                        running = False
                        break
                    if b"\x1d" in raw:  # Ctrl-] exits cleanly
                        running = False
                        break
                    out = raw if args.raw_keys else translate_keys(raw)
                    if out:
                        os.write(pty_fd, out)
    finally:
        termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_tty)
        os.close(pty_fd)
        os.write(stdout_fd, b"\r\n[ti990_term disconnected]\r\n")


if __name__ == "__main__":
    main()
