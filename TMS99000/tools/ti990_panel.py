#!/usr/bin/env python3
"""
TI-990/10A (TMS99000) Remote Front Panel GUI (Tk/Tcl)
Connects via the PTY exposed by tools/ti990_mux.py (/tmp/ti990_tty0).

Usage:
    python3 tools/ti990_panel.py --port /tmp/ti990_tty0
"""

import argparse
import errno
import os
import re
import select
import sys
import termios
import time
import tkinter as tk
from tkinter import scrolledtext


class TI990FrontPanel:
    def __init__(self, root: tk.Tk, port: str, lp_port: str = "/tmp/ti990_tty2", retry_sec: float = 5.0):
        self.root = root
        self.root.title("TI-990/10A (TMS99000) Front Panel — RP2040")
        self.root.configure(bg="#1c1e22")
        self.port = port
        self.lp_port = lp_port
        self.retry_sec = retry_sec
        self.fd = None
        self.next_retry = 0.0
        self.lp_fd = None
        self.lp_next_retry = 0.0

        self.pc_val = 0
        self.wp_val = 0
        self.st_val = 0
        self.sw_vars = [tk.IntVar(value=0) for _ in range(16)]
        self.sd_mhz_var = tk.StringVar(value="4")
        self.rtc_floor_var = tk.StringVar(value="4000")
        self.cmd_fifo_path = "/tmp/ti990_panel.cmd"
        self.cmd_fd = None

        self._build_ui()
        self._open_port()
        self._open_lp_port()
        self._open_cmd_fifo()
        self.root.after(50, self._poll_serial)

    def _build_ui(self):
        # Header
        tk.Label(
            self.root, text="TEXAS INSTRUMENTS  990/10A  (TMS99000 / RP2040)",
            fg="#e6b800", bg="#1c1e22", font=("Monospace", 13, "bold")
        ).pack(pady=(8, 4))

        # Top area: LED Banks (left) + MMU Mapper Table (right)
        top_frame = tk.Frame(self.root, bg="#1c1e22")
        top_frame.pack(padx=10, pady=4, fill="x")

        led_frame = tk.Frame(top_frame, bg="#1c1e22")
        led_frame.pack(side="left", anchor="n")

        self.pc_leds = self._make_led_row(led_frame, "PC ", 0)
        self.wp_leds = self._make_led_row(led_frame, "WP ", 1)
        self.st_leds = self._make_led_row(led_frame, "ST ", 2)

        mmu_frame = tk.LabelFrame(
            top_frame, text="MMU Mapper",
            fg="#cccccc", bg="#1c1e22", font=("Monospace", 9, "bold"),
            padx=6, pady=2
        )
        mmu_frame.pack(side="right", padx=(12, 0), anchor="n", fill="y")

        self.mmu_status_lbl = tk.Label(
            mmu_frame, text="EN:OFF  MF:0  ROM:ON ",
            fg="#8899aa", bg="#111316", font=("Monospace", 9, "bold"),
            padx=4, pady=2
        )
        self.mmu_status_lbl.pack(fill="x", pady=(0, 2))

        tk.Label(
            mmu_frame, text="SEG  LIMIT   BIAS  ",
            fg="#888888", bg="#1c1e22", font=("Monospace", 8, "bold"),
            anchor="w"
        ).pack(fill="x")

        self.mmu_rows = []
        for m in range(2):
            for s in range(3):
                lbl = tk.Label(
                    mmu_frame, text=f"M{m}.{s}  0000  000000",
                    fg="#8899aa", bg="#111316", font=("Monospace", 9),
                    anchor="w", padx=4
                )
                lbl.pack(fill="x")
                self.mmu_rows.append(lbl)

        self.reg_lbl = tk.Label(
            self.root, text="PC=0000   WP=0000   ST=0000",
            fg="#66ff99", bg="#111316", font=("Monospace", 11, "bold"), pady=4
        )
        self.reg_lbl.pack(fill="x", padx=10, pady=4)

        # 16 Data/Address Switches
        sw_frame = tk.LabelFrame(
            self.root, text="Front Panel Switches (Bit 0 = MSB .. Bit 15 = LSB)",
            fg="#cccccc", bg="#1c1e22", font=("Monospace", 9)
        )
        sw_frame.pack(padx=10, pady=4, fill="x")
        for i in range(16):
            cb = tk.Checkbutton(
                sw_frame, text=f"{i:X}", variable=self.sw_vars[i],
                command=self._update_sw_label,
                fg="#ffffff", bg="#1c1e22", selectcolor="#880000",
                activebackground="#2a2d34", font=("Monospace", 9)
            )
            cb.grid(row=0, column=i, padx=2, pady=2)

        self.sw_lbl = tk.Label(
            sw_frame, text="SW = 0000", fg="#ffaa44", bg="#1c1e22",
            font=("Monospace", 10, "bold")
        )
        self.sw_lbl.grid(row=1, column=0, columnspan=16, pady=(0, 4))

        # Control Buttons
        btn_frame = tk.Frame(self.root, bg="#1c1e22")
        btn_frame.pack(padx=10, pady=6)

        buttons = [
            ("LOAD ROM", lambda: self._send("boot rom\r"), "#b35900"),
            ("BOOT DS10", lambda: self._send("boot 0\r"), "#006699"),
            ("RUN", lambda: self._send("g\r"), "#1f7a1f"),
            ("HALT (^C)", lambda: self._send_raw(b"\x03"), "#a31a1a"),
            ("STEP", lambda: self._send("s\r"), "#444b57"),
            ("RESET", lambda: self._send("reset\r"), "#663399"),
            ("LS DISKS", lambda: self._send("ls\r"), "#335577"),
            ("REGS", lambda: self._send("r\r"), "#335555"),
            ("MMU", lambda: self._send("mmu\r"), "#335566"),
            ("DEMO", lambda: self._send("demo\r"), "#446633"),
            ("CLEAR LOG", lambda: self.console.delete("1.0", tk.END), "#554433"),
            ("CLEAR LP01", lambda: self.lp_console.delete("1.0", tk.END), "#335544"),
        ]
        for idx, (label, cmd, color) in enumerate(buttons):
            tk.Button(
                btn_frame, text=label, command=cmd, width=10,
                bg=color, fg="#ffffff", activebackground="#555555",
                font=("Monospace", 9, "bold")
            ).grid(row=idx // 6, column=idx % 6, padx=4, pady=3)

        # Runtime Tuning Bar (SD SPI MHz & RTC Pacing Floor)
        tune_frame = tk.Frame(self.root, bg="#1c1e22")
        tune_frame.pack(padx=10, pady=(2, 4), fill="x")

        tk.Label(
            tune_frame, text="SD SPI (MHz):", fg="#cccccc", bg="#1c1e22",
            font=("Monospace", 9, "bold")
        ).pack(side="left", padx=(0, 4))
        sd_menu = tk.OptionMenu(tune_frame, self.sd_mhz_var, "4", "8", "12")
        sd_menu.config(bg="#2a2d34", fg="#66ff99", highlightthickness=0, font=("Monospace", 9, "bold"), width=3)
        sd_menu.pack(side="left", padx=(0, 4))
        tk.Button(
            tune_frame, text="Set SD",
            command=lambda: self._send(f"sd {self.sd_mhz_var.get()}\r"),
            bg="#335577", fg="#ffffff", font=("Monospace", 9, "bold")
        ).pack(side="left", padx=(0, 14))

        tk.Label(
            tune_frame, text="RTC Floor (instrs):", fg="#cccccc", bg="#1c1e22",
            font=("Monospace", 9, "bold")
        ).pack(side="left", padx=(0, 4))
        rtc_menu = tk.OptionMenu(
            tune_frame, self.rtc_floor_var,
            "0", "2000", "4000", "6000", "8000", "10000", "12000"
        )
        rtc_menu.config(bg="#2a2d34", fg="#ffcc66", highlightthickness=0, font=("Monospace", 9, "bold"), width=5)
        rtc_menu.pack(side="left", padx=(0, 4))
        tk.Button(
            tune_frame, text="Set RTC",
            command=lambda: self._send(f"rtc {self.rtc_floor_var.get()}\r"),
            bg="#665522", fg="#ffffff", font=("Monospace", 9, "bold")
        ).pack(side="left", padx=(0, 14))

        tk.Button(
            tune_frame, text="Apply & Boot DS10",
            command=self._apply_and_boot,
            bg="#007766", fg="#ffffff", font=("Monospace", 9, "bold")
        ).pack(side="left")

        # Stacked Panes: Monitor Console (top) + 135-col LP01 Line Printer (bottom)
        con_lf = tk.LabelFrame(
            self.root, text="Monitor Console (Ch 0)",
            fg="#cccccc", bg="#1c1e22", font=("Monospace", 9, "bold")
        )
        con_lf.pack(padx=10, pady=(4, 2), fill="both", expand=True)
        self.console = scrolledtext.ScrolledText(
            con_lf, height=10, width=100, bg="#0c0e10", fg="#d8e2dc",
            insertbackground="#ffffff", font=("Monospace", 9)
        )
        self.console.pack(fill="both", expand=True, padx=2, pady=2)

        lp_lf = tk.LabelFrame(
            self.root, text="LP01 Line Printer (Ch 2 — 135 cols)",
            fg="#99ddaa", bg="#1c1e22", font=("Monospace", 9, "bold")
        )
        lp_lf.pack(padx=10, pady=(2, 4), fill="both", expand=True)
        self.lp_console = scrolledtext.ScrolledText(
            lp_lf, height=12, width=135, bg="#0e1510", fg="#b8e6b8",
            insertbackground="#b8e6b8", font=("Monospace", 8), wrap="none"
        )
        self.lp_console.pack(fill="both", expand=True, padx=2, pady=2)

        # Bottom Mux Status Bar
        self.status_lbl = tk.Label(
            self.root, text=f"MUX: CONNECTING ({self.port})...",
            fg="#ffcc44", bg="#111316", anchor="w", padx=8, pady=3,
            font=("Monospace", 9, "bold")
        )
        self.status_lbl.pack(fill="x", side="bottom")

    def _make_led_row(self, parent, name: str, row: int):
        tk.Label(
            parent, text=name, fg="#aaaaaa", bg="#1c1e22",
            font=("Monospace", 10, "bold")
        ).grid(row=row, column=0, padx=(2, 6))
        leds = []
        for bit in range(16):
            c = tk.Canvas(parent, width=18, height=18, bg="#1c1e22", highlightthickness=0)
            c.grid(row=row, column=bit + 1, padx=2, pady=2)
            oval = c.create_oval(3, 3, 15, 15, fill="#330000", outline="#666666")
            leds.append((c, oval))
        return leds

    def _set_led_bank(self, leds, val: int):
        for bit in range(16):
            on = (val & (0x8000 >> bit)) != 0
            c, oval = leds[bit]
            c.itemconfig(oval, fill="#ff2222" if on else "#330000")

    def _update_sw_label(self):
        v = 0
        for i in range(16):
            if self.sw_vars[i].get():
                v |= (0x8000 >> i)
        self.sw_lbl.config(text=f"SW = {v:04X}")
        self._send(f"sw {v:04X}\r")

    def _set_status(self, text: str, color: str):
        self.status_lbl.config(text=text, fg=color)

    def _close_port(self, reason: str):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        self.next_retry = time.monotonic() + self.retry_sec
        self._set_status(
            f"MUX: {reason} ({self.port}) — retrying in {int(self.retry_sec)}s...",
            "#ff6666",
        )

    def _open_port(self):
        try:
            self.fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
            attrs = termios.tcgetattr(self.fd)
            attrs[3] &= ~(termios.ECHO | termios.ICANON)
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
            self._set_status(f"MUX: CONNECTED ({self.port})", "#66ff99")
            self._log(f"[Connected to {self.port}]\n")
        except OSError:
            self.fd = None
            self.next_retry = time.monotonic() + self.retry_sec
            self._set_status(
                f"MUX: OFFLINE ({self.port}) — retrying in {int(self.retry_sec)}s...",
                "#ffcc44",
            )

    def _send_raw(self, data: bytes):
        if self.fd is not None:
            try:
                os.write(self.fd, data)
            except OSError as e:
                self._log(f"[Write error: {e}]\n")
                self._close_port("DISCONNECTED")

    def _send(self, text: str):
        self._send_raw(text.encode("ascii"))

    def _log(self, text: str):
        self.console.insert(tk.END, text)
        self.console.see(tk.END)
        sys.stdout.write(text)
        sys.stdout.flush()

    def _open_cmd_fifo(self):
        try:
            if os.path.exists(self.cmd_fifo_path):
                os.unlink(self.cmd_fifo_path)
            os.mkfifo(self.cmd_fifo_path)
            self.cmd_fd = os.open(self.cmd_fifo_path, os.O_RDWR | os.O_NONBLOCK)
            self._log(f"[Automation FIFO ready: {self.cmd_fifo_path}]\n")
        except OSError as e:
            self._log(f"[FIFO setup warning: {e}]\n")

    def _poll_cmd_fifo(self):
        if self.cmd_fd is None:
            return
        r, _, _ = select.select([self.cmd_fd], [], [], 0)
        if not r:
            return
        try:
            raw = os.read(self.cmd_fd, 512).decode("utf-8", errors="replace")
            for line in raw.splitlines():
                cmd = line.strip()
                if not cmd:
                    continue
                if cmd.lower() in ("halt", "^c", "break"):
                    self._send_raw(b"\x03")
                else:
                    self._send(cmd + "\r")
        except BlockingIOError:
            pass

    def _apply_and_boot(self):
        self._send_raw(b"\x03")
        self.root.after(150, lambda: self._send(f"sd {self.sd_mhz_var.get()}\r"))
        self.root.after(250, lambda: self._send(f"rtc {self.rtc_floor_var.get()}\r"))
        self.root.after(350, lambda: self._send("boot 0\r"))

    def _open_lp_port(self):
        if not self.lp_port:
            return
        try:
            fd = os.open(self.lp_port, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
            attrs = termios.tcgetattr(fd)
            attrs[0] = 0
            attrs[1] = 0
            attrs[3] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            self.lp_fd = fd
        except OSError:
            self.lp_fd = None
            self.lp_next_retry = time.monotonic() + self.retry_sec

    def _poll_lp(self):
        if self.lp_fd is None:
            if self.lp_port and time.monotonic() >= self.lp_next_retry:
                self._open_lp_port()
            return
        try:
            r, _, _ = select.select([self.lp_fd], [], [], 0)
        except OSError:
            try:
                os.close(self.lp_fd)
            except OSError:
                pass
            self.lp_fd = None
            self.lp_next_retry = time.monotonic() + self.retry_sec
            return
        if r:
            try:
                data = os.read(self.lp_fd, 1024)
            except OSError as e:
                if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    return
                data = b""
            if data == b"":
                try:
                    os.close(self.lp_fd)
                except OSError:
                    pass
                self.lp_fd = None
                self.lp_next_retry = time.monotonic() + self.retry_sec
            elif data:
                txt = data.decode("utf-8", errors="replace").replace("\r", "").replace("\f", "\n--- PAGE BREAK ---\n")
                self.lp_console.insert(tk.END, txt)
                self.lp_console.see(tk.END)

    def _poll_serial(self):
        self._poll_cmd_fifo()
        self._poll_lp()
        if self.fd is None:
            if time.monotonic() >= self.next_retry:
                self._open_port()
            self.root.after(50, self._poll_serial)
            return
        try:
            r, _, _ = select.select([self.fd], [], [], 0)
        except OSError:
            self._close_port("DISCONNECTED")
            self.root.after(50, self._poll_serial)
            return
        if r:
            try:
                data = os.read(self.fd, 1024)
            except OSError as e:
                if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    data = None
                else:
                    data = b""
            if data == b"":
                self._close_port("DISCONNECTED")
            elif data:
                txt = data.decode("utf-8", errors="replace").replace("\r", "")
                # Extract live LED + MMU telemetry frames (\x1ePPPPWWWWSSSS[:FLAGS:M0:M1]\x1f) without spamming log
                for tm in re.finditer(r"\x1e([0-9A-F]{4})([0-9A-F]{4})([0-9A-F]{4})(?::([0-9A-F]):([0-9A-F,]+):([0-9A-F,]+))?\x1f", txt):
                    self.pc_val = int(tm.group(1), 16)
                    self.wp_val = int(tm.group(2), 16)
                    self.st_val = int(tm.group(3), 16)
                    self._set_led_bank(self.pc_leds, self.pc_val)
                    self._set_led_bank(self.wp_leds, self.wp_val)
                    self._set_led_bank(self.st_leds, self.st_val)
                    self.reg_lbl.config(
                        text=f"PC={self.pc_val:04X}   WP={self.wp_val:04X}   ST={self.st_val:04X}"
                    )
                    if tm.group(4) is not None:
                        flags = int(tm.group(4), 16)
                        en = bool(flags & 1)
                        mf = (flags >> 1) & 1
                        rom = bool(flags & 4)
                        self.mmu_status_lbl.config(
                            text=f"EN:{'ON ' if en else 'OFF'} MF:{mf} ROM:{'ON ' if rom else 'OFF'}",
                            fg="#66ff99" if en else "#8899aa",
                        )
                        for m_idx, grp in enumerate((tm.group(5), tm.group(6))):
                            parts = grp.split(",")
                            if len(parts) == 6:
                                active = en and (mf == m_idx)
                                fg = "#66ff99" if active else "#8899aa"
                                for s_idx in range(3):
                                    self.mmu_rows[m_idx * 3 + s_idx].config(
                                        text=f"M{m_idx}.{s_idx}  {parts[s_idx]}  {parts[3 + s_idx]}",
                                        fg=fg,
                                    )
                clean = re.sub(r"\x1e[^\x1f]*\x1f?", "", txt)
                if clean:
                    self._log(clean)
                    m = re.search(r"PC=([0-9A-F]{4})\s+WP=([0-9A-F]{4})\s+ST=([0-9A-F]{4})", clean)
                    if m:
                        self.pc_val = int(m.group(1), 16)
                        self.wp_val = int(m.group(2), 16)
                        self.st_val = int(m.group(3), 16)
                        self._set_led_bank(self.pc_leds, self.pc_val)
                        self._set_led_bank(self.wp_leds, self.wp_val)
                        self._set_led_bank(self.st_leds, self.st_val)
                        self.reg_lbl.config(
                            text=f"PC={self.pc_val:04X}   WP={self.wp_val:04X}   ST={self.st_val:04X}"
                        )
        self.root.after(50, self._poll_serial)


def main():
    ap = argparse.ArgumentParser(description="TI-990/10A Remote Front Panel GUI (Tk/Tcl)")
    ap.add_argument("--port", default="/tmp/ti990_tty0", help="PTY path from ti990_mux.py")
    ap.add_argument("--lp-port", default="/tmp/ti990_tty2", help="LP01 Line Printer PTY path (default /tmp/ti990_tty2)")
    ap.add_argument("--retry", type=float, default=5.0, help="Reconnect interval in seconds (default 5)")
    args = ap.parse_args()
    root = tk.Tk()
    TI990FrontPanel(root, args.port, lp_port=args.lp_port, retry_sec=args.retry)
    root.mainloop()


if __name__ == "__main__":
    main()
