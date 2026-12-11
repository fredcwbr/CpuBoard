#!/usr/bin/env python3
"""Generate native Lepton EDA .sch sheets for CPUBOARD Rev 1.

Each sheet uses verified project-local symbols from ./symbols/ and standard
Lepton EDA symbols. Net names match hdl/quartus/cpuboard_cpld.qsf exactly.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCH_DIR = os.path.join(ROOT, "schematics")
os.makedirs(SCH_DIR, exist_ok=True)


class Sheet:
    def __init__(self, title):
        self.lines = ["v 20220529 2"]
        self.add_text(1000, 15200, f"CPUBOARD Rev 1 — {title}", size=16)

    def add_text(self, x, y, text, size=10, color=9):
        self.lines.append(f"T {x} {y} {color} {size} 1 0 0 0 1")
        self.lines.append(text)

    def add_component(self, x, y, sym, refdes=None, value=None, extra_attrs=None, ref_dy=-250, val_dy=-450):
        self.lines.append(f"C {x} {y} 1 0 0 {sym}")
        if refdes or value or extra_attrs:
            self.lines.append("{")
            if refdes:
                self.lines.append(f"T {x + 300} {y + ref_dy} 8 10 1 1 0 0 1")
                self.lines.append(f"refdes={refdes}")
            if value:
                self.lines.append(f"T {x + 300} {y + val_dy} 8 10 1 1 0 0 1")
                self.lines.append(f"value={value}")
            if extra_attrs:
                for idx, (k, v) in enumerate(extra_attrs.items()):
                    self.lines.append(f"T {x + 300} {y - 700 - idx * 200} 8 8 0 1 0 0 1")
                    self.lines.append(f"{k}={v}")
            self.lines.append("}")

    def add_net(self, x1, y1, x2, y2, netname=None):
        self.lines.append(f"N {x1} {y1} {x2} {y2} 4")
        if netname:
            self.lines.append("{")
            lx = min(x1, x2) + 50
            ly = max(y1, y2) + 30
            self.lines.append(f"T {lx} {ly} 5 8 1 1 0 0 1")
            self.lines.append(f"netname={netname}")
            self.lines.append("}")

    def add_pin_stub(self, px, py, side, netname, length=600):
        if netname is None:
            # Mark intentionally unconnected pin with Lepton NC symbol
            if side == "left":
                self.add_component(px - 400, py - 100, "nc-left-1.sym")
            else:
                self.add_component(px, py - 100, "nc-right-1.sym")
            return
        if side == "left":
            self.add_net(px - length, py, px, py, netname)
        else:
            self.add_net(px, py, px + length, py, netname)

    def add_2pin_wired(self, x, y, sym, refdes, value, pin_dy, net_l, net_r, footprint="acy(200)"):
        self.add_component(x, y, sym, refdes, value, {"footprint": footprint}, ref_dy=450, val_dy=-250)
        self.add_net(x - 1000, y + pin_dy, x, y + pin_dy, net_l)
        self.add_net(x + 900, y + pin_dy, x + 1900, y + pin_dy, net_r)

    def write(self, filename):
        path = os.path.join(SCH_DIR, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        print(f"Wrote {path}")


# ----------------------------------------------------------------------------
# Sheet 1: Power Entry (+5V Barrel Jack), +3V3 Regulation, and Reset
# ----------------------------------------------------------------------------
s1 = Sheet("Sheet 1: Power Entry (+5V Barrel Jack) & +3V3 Regulation")
s1.add_text(1000, 14600, "Input: +5V Barrel Jack -> F1 (1A) -> D1 (SS34) -> +5V Rail -> U5 (AMS1117-3.3) -> +3V3 Rail", size=10)
s1.add_text(1000, 14200, "Note: +2V5 rail for future shared-bus PHY is deferred to Rev 2 / expansion bridge.", size=10)

# Barrel jack J1 (RA722PC): height=1000, right x=3800
s1.add_component(2000, 10000, "power-jack-ra722pc.sym", "J1", "BARREL_5V")
s1.add_pin_stub(3800, 10800, "right", "VIN_5V_RAW", 1100)
s1.add_pin_stub(3800, 10600, "right", "GND", 1100)
s1.add_pin_stub(3800, 10400, "right", "GND", 1100)

# Fuse F1, Schottky D1, Regulator U5
s1.add_2pin_wired(6600, 10800, "fuse-1.sym", "F1", "1A_POLY", 0, "VIN_5V_RAW", "VIN_5V_FUSED", "acy(200)")
s1.add_2pin_wired(10200, 10600, "diode-1.sym", "D1", "SS34", 200, "VIN_5V_FUSED", "+5V", "acy(200)")

# AMS1117-3.3 (height=(2+2)*200=800, width=1200 -> left x=13800, right x=15600)
s1.add_component(13800, 10200, "ams1117-33.sym", "U5", "AMS1117-3.3")
s1.add_pin_stub(13800, 10800, "left", "+5V", 800)
s1.add_pin_stub(13800, 10600, "left", "GND", 800)
s1.add_pin_stub(15600, 10800, "right", "+3V3", 800)

# Bulk & decoupling capacitors + Reset pull-up RC
s1.add_2pin_wired(3000, 7800, "capacitor-2.sym", "C1", "100uF_16V", 200, "+5V", "GND", "rcy(200)")
s1.add_2pin_wired(6800, 7800, "capacitor-1.sym", "C2", "100nF", 200, "+5V", "GND", "rcy(200)")
s1.add_2pin_wired(10600, 7800, "capacitor-2.sym", "C3", "100uF_10V", 200, "+3V3", "GND", "rcy(200)")
s1.add_2pin_wired(14400, 7800, "capacitor-1.sym", "C4", "100nF", 200, "+3V3", "GND", "rcy(200)")
s1.add_2pin_wired(3000, 5600, "resistor-1.sym", "R1", "10k", 100, "+3V3", "CPLD_RST_N", "acy(200)")
s1.add_2pin_wired(6800, 5600, "capacitor-1.sym", "C5", "100nF", 200, "CPLD_RST_N", "GND", "rcy(200)")
s1.write("01-power-and-reset.sch")


# ----------------------------------------------------------------------------
# Sheet 2: YD-RP2040 Core Board & Candidate A Processor Link
# ----------------------------------------------------------------------------
s2 = Sheet("Sheet 2: YD-RP2040 Core Board (Z80 Emulator) & Candidate A Link")
s2.add_text(1000, 14600, "50 MHz CLK_50M generated via RP2040 CLOCK_GPOUT0 (GP21) using integer divider (clk_sys=100/150 MHz).", size=10)

bx, by = 5000, 4000
s2.add_component(bx, by, "yd-rp2040.sym", "MOD1", "YD-RP2040")
y_top = by + 4400 - 200

rp_left_nets = [
    "PL_D0", "PL_D1", "GND", "PL_D2", "PL_D3", "PL_D4", "PL_D5", "GND",
    "PL_D6", "PL_D7", "PL_CMD0", "PL_CMD1", "GND", "PL_RD_N", "PL_WR_N", "PL_RDY",
    "CPLD_RST_N", "GND", "MEM_512K_DET", None,
]
rp_right_nets = [
    None, "+5V", "GND", None, None, None, None, "GND",
    None, None, None, "UART1_DCD", "GND", "CLK_50M", "UART0_DCD", "UART1_RX",
    "UART1_TX", "GND", "UART0_RX", "UART0_TX",
]
for idx, net in enumerate(rp_left_nets):
    s2.add_pin_stub(bx, y_top - idx * 200, "left", net, 1000)
for idx, net in enumerate(rp_right_nets):
    s2.add_pin_stub(bx + 2800, y_top - idx * 200, "right", net, 1000)

s2.write("02-rp2040-core.sch")


# ----------------------------------------------------------------------------
# Sheet 3: Direct MAX II EPM240T100C5N CPLD, JTAG & Shared-Bus Expansion
# ----------------------------------------------------------------------------
s3 = Sheet("Sheet 3: Direct EPM240T100C5N CPLD, JTAG & Shared-Bus Expansion (Option A)")
s3.add_text(1000, 14600, "Direct TQFP-100 on CPUBOARD (no prefab dev board). All 79 assigned I/Os match hdl/quartus/cpuboard_cpld.qsf.", size=10)

ex, ey = 4000, 2000
s3.add_component(ex, ey, "epm240t100.sym", "U1", "EPM240T100C5N")
ey_top = ey + 10400 - 200

epm_nets = {
    # Shared-Bus Expansion (23 pins: 5..1, 100..95, 92..81; pins 43/44 DEV_OE/DEV_CLRn skipped)
    1: "EXP_AD4", 2: "EXP_AD3", 3: "EXP_AD2", 4: "EXP_AD1", 5: "EXP_AD0",
    # SRAM Data HIGH (SD8..SD15: alternating DIP-32 left/right rows)
    6: "SD12", 7: "SD11", 8: "SD13", 9: "+3V3", 10: "GND", 11: "GND", 12: "SD10", 13: "+3V3",
    14: "SD14", 15: "SD9", 16: "SD15", 17: "SD8",
    # SRAM Data LOW (SD0..SD7: alternating DIP-32 left/right rows)
    18: "SD4", 19: "SD3", 20: "SD5", 21: "SD2", 22: "JTAG_TMS", 23: "JTAG_TDI", 24: "JTAG_TCK", 25: "JTAG_TDO",
    26: "SD6", 27: "SD1", 28: "SD7", 29: "SD0",
    # SRAM Address (18 pins: 53..47, 42..33, 30; skipping 46/45 pwr and 44/43 DEV_CLRn/DEV_OE)
    30: "SA0", 31: "+3V3", 32: "GND", 33: "SA1",
    34: "SA2", 35: "SA10", 36: "SA3", 37: "SA4", 38: "SA11", 39: "SA5",
    40: "SA9", 41: "SA6", 42: "SA8", 43: None, 44: None, 45: "+3V3", 46: "GND",
    47: "SA7", 48: "SA13", 49: "SA12", 50: "SA14", 51: "SA15", 52: "SA16", 53: "SRAM_A17",
    # SRAM Control (6 pins: 54..58, 61)
    54: "SRAM_BUF_OE_N", 55: "SRAM_DIR", 56: "SRAM_WE_H_N", 57: "SRAM_WE_L_N", 58: "SRAM_OE_N",
    59: "+3V3", 60: "GND", 61: "SRAM_CE_N",
    # RP2040 Side (pins 78 top -> 62 bottom, siding with MOD1 pins 1..19)
    62: "CLK_50M", 63: "+3V3", 64: "CPLD_RST_N", 65: "GND",
    66: "PL_RDY", 67: "PL_WR_N", 68: "PL_RD_N", 69: "PL_CMD1", 70: "PL_CMD0",
    71: "PL_D7", 72: "PL_D6", 73: "PL_D5", 74: "PL_D4", 75: "PL_D3", 76: "PL_D2", 77: "PL_D1", 78: "PL_D0",
    79: "GND", 80: "+3V3",
    81: "EXP_CTRL6", 82: "EXP_CTRL5", 83: "EXP_CTRL4", 84: "EXP_CTRL3", 85: "EXP_CTRL2",
    86: "EXP_CTRL1", 87: "EXP_CTRL0", 88: "EXP_AD15", 89: "EXP_AD14",
    90: "EXP_AD13", 91: "EXP_AD12", 92: "EXP_AD11", 93: "GND", 94: "+3V3",
    95: "EXP_AD10", 96: "EXP_AD9", 97: "EXP_AD8", 98: "EXP_AD7", 99: "EXP_AD6", 100: "EXP_AD5",
}
for p in range(1, 51):
    s3.add_pin_stub(ex, ey_top - (p - 1) * 200, "left", epm_nets[p], 1400)
for p in range(51, 101):
    s3.add_pin_stub(ex + 3200, ey_top - (p - 51) * 200, "right", epm_nets[p], 1200)

# 10-pin Altera JTAG Header J2 (height=1400, width=1400 -> right x=jx+2000)
jx, jy = 11500, 10000
s3.add_component(jx, jy, "jtag-10p.sym", "J2", "ALTERA_JTAG_10P")
jy_top = jy + 1400 - 200
for idx, net in enumerate(["JTAG_TCK", "JTAG_TDO", "JTAG_TMS", None, "JTAG_TDI"]):
    s3.add_pin_stub(jx, jy_top - idx * 200, "left", net, 700)
for idx, net in enumerate(["GND", "+3V3", None, None, "GND"]):
    s3.add_pin_stub(jx + 2000, jy_top - idx * 200, "right", net, 700)

# 26-pin Shared-Bus Expansion Header J3 (height=(13+2)*200=3000, width=1800 -> right x=kx+2400)
kx, ky = 11500, 4500
s3.add_component(kx, ky, "exp-bus-26p.sym", "J3", "EXP_BUS_26P")
ky_top = ky + 3000 - 200
for idx in range(13):
    s3.add_pin_stub(kx, ky_top - idx * 200, "left", f"EXP_AD{idx}", 700)
exp_r_nets = ["EXP_AD13", "EXP_AD14", "EXP_AD15"] + [f"EXP_CTRL{i}" for i in range(7)] + [None, None, "GND"]
for idx, net in enumerate(exp_r_nets):
    s3.add_pin_stub(kx + 2400, ky_top - idx * 200, "right", net, 700)
s3.write("03-epm240-cpld.sch")


# ----------------------------------------------------------------------------
# Sheet 4: 2x TC551001PL-10 SRAM (256 KiB), Unified JP1 & 2x SN74LVC4245A
# ----------------------------------------------------------------------------
s4 = Sheet("Sheet 4: 2x TC551001PL-10 SRAM, Unified Mode Jumper JP1 & SN74LVC4245A")
s4.add_text(1000, 14600, "JP1 1-2: 32p SRAM (Pin32=+5V, Pin30 pulled HIGH via R3 2k2, MEM_512K_DET ~3.18V via R4 4k7 / R2 8k2). JP1 2-3: 28p SRAM (Pin30=+5V, DET=0V).", size=10)

def place_sram(sheet, sx, sy, refdes, we_net, d5v_prefix):
    sheet.add_component(sx, sy, "tc551001pl.sym", refdes, "TC551001PL-10")
    sy_top = sy + 3800 - 200
    for i in range(17):
        sheet.add_pin_stub(sx, sy_top - i * 200, "left", f"SA{i}", 800)
    right_nets = [
        "SRAM_VDD", "GND", "SRAM_A17", "SRAM_CE_N", "SRAM_P30", "SRAM_OE_N", we_net,
        f"{d5v_prefix}0", f"{d5v_prefix}1", f"{d5v_prefix}2", f"{d5v_prefix}3",
        f"{d5v_prefix}4", f"{d5v_prefix}5", f"{d5v_prefix}6", f"{d5v_prefix}7",
    ]
    for idx, net in enumerate(right_nets):
        sheet.add_pin_stub(sx + 2400, sy_top - idx * 200, "right", net, 900)

def place_xceiver(sheet, tx, ty, refdes, a_prefix, b_start):
    sheet.add_component(tx, ty, "sn74lvc4245a.sym", refdes, "SN74LVC4245A")
    ty_top = ty + 2800 - 200
    left_nets = [
        "+5V", "SRAM_DIR", "SRAM_BUF_OE_N",
        f"{a_prefix}0", f"{a_prefix}1", f"{a_prefix}2", f"{a_prefix}3",
        f"{a_prefix}4", f"{a_prefix}5", f"{a_prefix}6", f"{a_prefix}7", "GND",
    ]
    right_nets = [
        "+3V3", "+3V3",
        f"SD{b_start+0}", f"SD{b_start+1}", f"SD{b_start+2}", f"SD{b_start+3}",
        f"SD{b_start+4}", f"SD{b_start+5}", f"SD{b_start+6}", f"SD{b_start+7}",
        "GND", "GND",
    ]
    for idx, net in enumerate(left_nets):
        sheet.add_pin_stub(tx, ty_top - idx * 200, "left", net, 1400)
    for idx, net in enumerate(right_nets):
        sheet.add_pin_stub(tx + 2600, ty_top - idx * 200, "right", net, 900)

place_sram(s4, 2500, 9500, "U2", "SRAM_WE_L_N", "SRAM_D5V_L")
place_sram(s4, 2500, 4000, "U3", "SRAM_WE_H_N", "SRAM_D5V_H")
place_xceiver(s4, 11800, 10000, "U4", "SRAM_D5V_L", 0)
place_xceiver(s4, 11800, 4500, "U6", "SRAM_D5V_H", 8)

# Unified 3-pin Mode Jumper JP1 (1=SRAM_VDD, 2=+5V, 3=SRAM_P30)
s4.add_component(7800, 9200, "jumper3.sym", "JP1", "MEM_MODE_SEL")
s4.add_pin_stub(7800, 10000, "left", "SRAM_VDD", 1200)
s4.add_pin_stub(7800, 9800, "left", "+5V", 1200)
s4.add_pin_stub(7800, 9600, "left", "SRAM_P30", 1200)

# R3 (2k2) pull-up between JP1 pin 2 (+5V) and pin 3 (SRAM_P30)
s4.add_2pin_wired(7800, 7400, "resistor-1.sym", "R3", "2k2", 100, "+5V", "SRAM_P30", "acy(200)")

# Voltage divider on SRAM_VDD (Pin 32) -> MEM_512K_DET (RP2040 GP14):
# R4 (4k7) top + R2 (8k2) bottom -> 5V * 8.2 / 12.9 = 3.18V when JP1=1-2; 0V when JP1=2-3
s4.add_2pin_wired(7800, 5600, "resistor-1.sym", "R4", "4k7", 100, "SRAM_VDD", "MEM_512K_DET", "acy(200)")
s4.add_2pin_wired(7800, 3800, "resistor-1.sym", "R2", "8k2", 100, "MEM_512K_DET", "GND", "acy(200)")
s4.write("04-sram-and-levelshift.sch")


# ----------------------------------------------------------------------------
# Sheet 5: Dual RS-232 UART Ports (MAX3232, 3.3V-Native for RP2040)
# ----------------------------------------------------------------------------
s5 = Sheet("Sheet 5: Dual RS-232 Serial Ports (MAX3232, 3.3V-Native)")
s5.add_text(1000, 14600, "Uses MAX3232 (3.3V native, pin-compatible with MAX232) so R1OUT/R2OUT are 3.3V safe for RP2040.", size=10)
s5.add_text(1000, 14200, "UART0 = GP16(TX)/GP17(RX) hardware UART0; UART1 = GP18(TX)/GP19(RX) PIO UART1.", size=10)

ux, uy = 5000, 8000
s5.add_component(ux, uy, "max3232.sym", "U7", "MAX3232")
# height=(8+2)*200=2000, width=1800 -> right x = ux+2400
uy_top = uy + 2000 - 200
max_left = ["+3V3", "GND", "UART0_TX", "UART0_RX", "UART1_TX", "UART1_RX", "C1_P", "C1_N"]
max_right = ["V_POS", "V_NEG", "RS232_TX0", "RS232_RX0", "RS232_TX1", "RS232_RX1", "C2_P", "C2_N"]
for idx, net in enumerate(max_left):
    s5.add_pin_stub(ux, uy_top - idx * 200, "left", net, 1200)
for idx, net in enumerate(max_right):
    s5.add_pin_stub(ux + 2400, uy_top - idx * 200, "right", net, 1200)

# Two 10-pin IDC RS-232 Headers (J4 = UART0, J5 = UART1; DB9 pins 1-9, pin 10 NC)
# Loopback handshaking: DCD(1)+DTR(4)+DSR(6) tied together; RTS(7)+CTS(8) tied together
# height=(5+2)*200=1400, width=1400 -> right x = jx+2000
s5.add_component(11200, 9600, "rs232-10p.sym", "J4", "RS232_UART0")
for idx, net in enumerate(["RS232_DCD0", "RS232_RX0", "RS232_TX0", "RS232_DCD0", "GND"]):
    s5.add_pin_stub(11200, 10800 - idx * 200, "left", net, 1200)
for idx, net in enumerate(["RS232_DCD0", "RS232_RTS_CTS0", "RS232_RTS_CTS0", None, None]):
    s5.add_pin_stub(13200, 10800 - idx * 200, "right", net, 1200)

s5.add_component(11200, 7200, "rs232-10p.sym", "J5", "RS232_UART1")
for idx, net in enumerate(["RS232_DCD1", "RS232_RX1", "RS232_TX1", "RS232_DCD1", "GND"]):
    s5.add_pin_stub(11200, 8400 - idx * 200, "left", net, 1200)
for idx, net in enumerate(["RS232_DCD1", "RS232_RTS_CTS1", "RS232_RTS_CTS1", None, None]):
    s5.add_pin_stub(13200, 8400 - idx * 200, "right", net, 1200)

# DCD Sense Zener Clamps (+/-12V RS-232 -> +3.3V / -0.6V safe for RP2040 GP20/GP22)
s5.add_2pin_wired(3000, 1600, "resistor-1.sym", "R5", "22k", 100, "RS232_DCD0", "UART0_DCD", "acy(200)")
s5.add_2pin_wired(6600, 1500, "diode-1.sym", "D3", "BZT52C3V3", 200, "GND", "UART0_DCD", "acy(200)")
s5.add_2pin_wired(10200, 1600, "resistor-1.sym", "R6", "22k", 100, "RS232_DCD1", "UART1_DCD", "acy(200)")
s5.add_2pin_wired(13800, 1500, "diode-1.sym", "D4", "BZT52C3V3", 200, "GND", "UART1_DCD", "acy(200)")

# Charge-pump (4x 330nF) & decoupling (1uF) capacitors
s5.add_2pin_wired(3000, 5200, "capacitor-1.sym", "C6", "330nF", 200, "C1_P", "C1_N", "rcy(200)")
s5.add_2pin_wired(6600, 5200, "capacitor-1.sym", "C7", "330nF", 200, "C2_P", "C2_N", "rcy(200)")
s5.add_2pin_wired(10200, 5200, "capacitor-1.sym", "C8", "330nF", 200, "V_POS", "GND", "rcy(200)")
s5.add_2pin_wired(3000, 3400, "capacitor-1.sym", "C9", "330nF", 200, "V_NEG", "GND", "rcy(200)")
s5.add_2pin_wired(6600, 3400, "capacitor-1.sym", "C10", "1uF", 200, "+3V3", "GND", "rcy(200)")
s5.write("05-rs232-uart.sch")

