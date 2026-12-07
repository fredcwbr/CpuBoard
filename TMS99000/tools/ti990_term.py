#!/usr/bin/env python3
"""
TI-990 / TI-911 VDT Terminal Client (replaces picocom)

Features:
  - Native TI-911 function-key & LXDE-safe Ctrl shortcuts
  - Auto-reconnect every 5s if ti990_mux.py restarts or PTY disconnects
  - Persistent bottom status line (row 25) showing mux connection state
  - Ctrl-] exits cleanly at any time

Usage:
    python3 tools/ti990_term.py --port /tmp/ti990_tty1 --raw-keys
"""

import argparse
import errno
import os
import select
import signal
import sys
import termios
import time
import tty

KEYMAP = {
    b"\x1b[A":     b"\x0b",  # Up
    b"\x1b[B":     b"\x0a",  # Down
    b"\x1b[C":     b"\x0c",  # Right
    b"\x1b[D":     b"\x08",  # Left
    b"\x1b[H":     b"\x0e",  # Home
    b"\x1b[1~":    b"\x0e",  # Home (VT220)
    b"\x1bOH":     b"\x0e",  # Home (xterm)
    b"\x1bOP":     b"\x81",  # F1
    b"\x1bOQ":     b"\x82",  # F2
    b"\x1bOR":     b"\x83",  # F3
    b"\x1bOS":     b"\x84",  # F4
    b"\x1b[11~":   b"\x81",  # F1 (vt220)
    b"\x1b[12~":   b"\x82",  # F2
    b"\x1b[13~":   b"\x83",  # F3
    b"\x1b[14~":   b"\x84",  # F4
    b"\x1b[15~":   b"\x85",  # F5
    b"\x1b[17~":   b"\x86",  # F6
    b"\x1b[18~":   b"\x87",  # F7
    b"\x1b[19~":   b"\x88",  # F8
    b"\x1b[20~":   b"\x9b",  # F9  -> CMD
    b"\x1b[21~":   b"\x9c",  # F10 -> GOLD
    b"\x1b[23~":   b"\x8e",  # F11 -> ERASE FIELD (TI-911 0x8E)
    b"\x1b[24~":   b"\x8f",  # F12 -> ERASE INPUT (TI-911 0x8F)
    b"\x1b[20;2~": b"\x9b",  # Shift+F9  -> CMD (LXDE-safe)
    b"\x1b[21;2~": b"\x9c",  # Shift+F10 -> GOLD (LXDE-safe)
    b"\x1b[23;2~": b"\x8e",  # Shift+F11 -> ERASE FIELD (LXDE-safe)
    b"\x1b[24;2~": b"\x8f",  # Shift+F12 -> ERASE INPUT (LXDE-safe)
    b"\x07":       b"\x9c",  # Ctrl-G -> GOLD
    b"\x0b":       b"\x9b",  # Ctrl-K -> CMD
    b"\x05":       b"\x8e",  # Ctrl-E -> ERASE FIELD
    b"\x15":       b"\x8f",  # Ctrl-U -> ERASE INPUT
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


def draw_status(stdout_fd: int, port: str, state: str, row: int = 25) -> None:
    bar = f" TI-911 | {port} | {state} | ^G=GOLD ^K=CMD ^\\=Help ^]=Quit "
    bar = bar[:80].ljust(80)
    # Save cursor, draw reverse-video status line on row 25, restore cursor
    seq = f"\x1b7\x1b[{row};1H\x1b[7m{bar}\x1b[0m\x1b8"
    os.write(stdout_fd, seq.encode("ascii"))


def draw_help_overlay(stdout_fd: int) -> None:
    lines = [
        "+---------------- TI-911 / DX10 3.7.0 QUICK CHEAT SHEET ----------------+",
        "| KEYS (LXDE-safe):                                                     |",
        "|   Ctrl-G / Shift-F10 : GOLD (0x9C)   Ctrl-G + ! : Open SCI Prompt     |",
        "|   Ctrl-K / Shift-F9  : CMD  (0x9B)   Ctrl-E     : ERASE FIELD (0x80)  |",
        "|   Ctrl-U / Shift-F12 : ERASE INPUT   Ctrl-]     : Quit ti990_term     |",
        "|                                                                       |",
        "| DX10 3.7.0 SCI COMMANDS (UPPERCASE):                                  |",
        "|   IS  : Init System (Date/Time)      LD  : List Dir (TPSYS -> ST01)   |",
        "|   ST  : Show Tasks    SS : Show Sys  DT  : Delete Task                |",
        "|   LF/SF: List/Show File              CF/DF: Copy/Delete File          |",
        "|   /DEV  /FILE  /PDEV  /SMAIN  /SOP : Command Group Menus              |",
        "+---------------------- [Press any key to close] -----------------------+",
    ]
    out = bytearray(b"\x1b7")
    for idx, line in enumerate(lines):
        out.extend(f"\x1b[{6 + idx};4H\x1b[7m{line}\x1b[0m".encode("ascii"))
    out.extend(b"\x1b8")
    os.write(stdout_fd, out)


def try_open_pty(port: str):
    try:
        return os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    except OSError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description="TI-911 VDT Terminal Client")
    ap.add_argument("--port", default="/tmp/ti990_tty1", help="Mux PTY path")
    ap.add_argument("--retry", type=float, default=5.0, help="Reconnect interval in seconds (default 5)")
    ap.add_argument("--raw-keys", action="store_true",
                    help="Pass keys raw (use when ti990_mux.py already runs with --ti911)")
    args = ap.parse_args()

    stdin_fd = sys.stdin.fileno()
    stdout_fd = sys.stdout.fileno()
    old_tty = termios.tcgetattr(stdin_fd)

    running = True

    def _stop(_sig, _frm):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    pty_fd = None
    next_retry = 0.0
    showing_help = False

    try:
        tty.setraw(stdin_fd)
        # Clear 24-line VDT area and lock scroll region to rows 1..24 so row 25 stays fixed
        os.write(stdout_fd, b"\x1b[2J\x1b[1;24r\x1b[H")
        draw_status(stdout_fd, args.port, "CONNECTING...")

        while running:
            now = time.monotonic()
            if pty_fd is None and now >= next_retry:
                pty_fd = try_open_pty(args.port)
                if pty_fd is not None:
                    draw_status(stdout_fd, args.port, "MUX CONNECTED")
                else:
                    next_retry = now + args.retry
                    draw_status(stdout_fd, args.port, f"MUX OFFLINE (retry {int(args.retry)}s)")

            watch = [stdin_fd] + ([pty_fd] if pty_fd is not None else [])
            rlist, _, _ = select.select(watch, [], [], 0.25)
            for fd in rlist:
                if pty_fd is not None and fd == pty_fd:
                    try:
                        data = os.read(pty_fd, 4096)
                    except OSError as e:
                        if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                            continue
                        data = b""
                    if not data:
                        try:
                            os.close(pty_fd)
                        except OSError:
                            pass
                        pty_fd = None
                        next_retry = time.monotonic() + args.retry
                        draw_status(stdout_fd, args.port, f"MUX LOST (retry {int(args.retry)}s)")
                        continue
                    os.write(stdout_fd, data)
                    if b"\x1b[2J" in data:
                        draw_status(stdout_fd, args.port, "MUX CONNECTED")
                elif fd == stdin_fd:
                    raw = os.read(stdin_fd, 64)
                    if not raw or b"\x1d" in raw:  # Ctrl-] exits cleanly
                        running = False
                        break
                    if showing_help:
                        showing_help = False
                        # Clear overlay rows 6..17 cleanly
                        os.write(stdout_fd, b"\x1b7" + b"".join(
                            f"\x1b[{6 + i};4H{' ' * 73}".encode("ascii") for i in range(12)
                        ) + b"\x1b8")
                        continue
                    if b"\x1c" in raw:  # Ctrl-\ toggles quick cheat-sheet overlay
                        showing_help = True
                        draw_help_overlay(stdout_fd)
                        continue
                    if pty_fd is not None:
                        out = raw if args.raw_keys else translate_keys(raw)
                        if out:
                            try:
                                os.write(pty_fd, out)
                            except OSError:
                                try:
                                    os.close(pty_fd)
                                except OSError:
                                    pass
                                pty_fd = None
                                next_retry = time.monotonic() + args.retry
                                draw_status(stdout_fd, args.port, f"MUX LOST (retry {int(args.retry)}s)")
    finally:
        # Reset scroll region and restore terminal
        os.write(stdout_fd, b"\x1b[r\x1b[25;1H\x1b[K\r\n[ti990_term disconnected]\r\n")
        termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_tty)
        if pty_fd is not None:
            try:
                os.close(pty_fd)
            except OSError:
                pass


if __name__ == "__main__":
    main()
