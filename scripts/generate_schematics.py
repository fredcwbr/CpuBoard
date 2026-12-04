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
        # Title block text at top-left
        self.add_text(1000, 15200, f"CPUBOARD Rev 1 — {title}", size=16)

    def add_text(self, x, y, text, size=10, color=9):
        self.lines.append(f"T {x} {y} {color} {size} 1 0 0 0 1")
        self.lines.append(text)

    def add_component(self, x, y, sym, refdes, value=None, extra_attrs=None):
        self.lines.append(f"C {x} {y} 1 0 0 {sym}")
        self.lines.append("{")
        self.lines.append(f"T {x + 300} {y + 300} 8 10 1 1 0 0 1")
        self.lines.append(f"refdes={refdes}")
        if value:
            self.lines.append(f"T {x + 300} {y + 100} 8 10 1 1 0 0 1")
            self.lines.append(f"value={value}")
        if extra_attrs:
            for idx, (k, v) in enumerate(extra_attrs.items()):
                self.lines.append(f"T {x + 300} {y - 100 - idx * 200} 8 8 0 1 0 0 1")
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
        if side == "left":
            self.add_net(px - length, py, px, py, netname)
        else:
            self.add_net(px, py, px + length, py, netname)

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

# Barrel jack (RA722PC), Fuse, Schottky, 3.3V reg, bulk caps
s1.add_component(2000, 10000, "power-jack-ra722pc.sym", "J1", "BARREL_5V")
# Right pins of power-jack-ra722pc.sym: height=(3+2)*200=1000, width=1200 -> right x=2000+1800=3800
s1.add_pin_stub(3800, 10800, "right", "VIN_5V_RAW", 600)
s1.add_pin_stub(3800, 10600, "right", "GND", 600)
s1.add_pin_stub(3800, 10400, "right", "GND", 600)
s1.add_component(4000, 10200, "fuse-1.sym", "F1", "1A_POLY", {"footprint": "1206"})
s1.add_component(6000, 10200, "diode-1.sym", "D1", "SS34", {"footprint": "SMA"})
s1.add_component(8500, 10000, "capacitor-2.sym", "C1", "100uF_16V", {"footprint": "ELEC_6MM"})
s1.add_component(10500, 10000, "capacitor-1.sym", "C2", "100nF", {"footprint": "0805"})
s1.add_component(12500, 10000, "capacitor-2.sym", "C3", "100uF_10V", {"footprint": "ELEC_6MM"})
s1.add_component(14500, 10000, "capacitor-1.sym", "C4", "100nF", {"footprint": "0805"})
s1.add_component(12500, 7500, "resistor-1.sym", "R1", "10k", {"footprint": "0805"})
s1.add_component(14500, 7500, "capacitor-1.sym", "C5", "100nF", {"footprint": "0805"})

# Power rail stubs for clean netlist connectivity
s1.add_net(2000, 10100, 3000, 10100, "VIN_5V_RAW")
s1.add_net(2000, 10000, 3000, 10000, "GND")
s1.add_net(7200, 10300, 11500, 10300, "+5V")
s1.add_net(12000, 10300, 15500, 10300, "+3V3")
s1.add_net(12500, 7600, 14500, 7600, "CPLD_RST_N")
s1.write("01-power-and-reset.sch")


# ----------------------------------------------------------------------------
# Sheet 2: YD-RP2040 Core Board & Candidate A Processor Link
# ----------------------------------------------------------------------------
s2 = Sheet("Sheet 2: YD-RP2040 Core Board (Z80 Emulator) & Candidate A Link")
s2.add_text(1000, 14600, "50 MHz CLK_50M generated via RP2040 CLOCK_GPOUT0 (GP21) using integer divider (clk_sys=100/150 MHz).", size=10)

bx, by = 5000, 4000
s2.add_component(bx, by, "yd-rp2040.sym", "MOD1", "YD-RP2040")
# Height = (20+2)*200 = 4400; left pins at x=bx, right pins at x=bx+2800
y_top = by + 4400 - 200

rp_left_nets = [
    "PL_D0", "PL_D1", "GND", "PL_D2", "PL_D3", "PL_D4", "PL_D5", "GND",
    "PL_D6", "PL_D7", "PL_CMD0", "PL_CMD1", "GND", "PL_RD_N", "PL_WR_N", "PL_RDY",
    "CPLD_RST_N", "GND", "NC_GP14", "NC_GP15",
]
rp_right_nets = [
    "USB_VBUS", "RP_VSYS", "GND", "NC_3V3_EN", "RP_3V3_OUT", "NC_VREF", "NC_GP28", "GND",
    "NC_GP27", "NC_GP26", "RP_RUN", "NC_GP22", "GND", "CLK_50M", "NC_GP20", "NC_GP19",
    "NC_GP18", "GND", "NC_GP17", "NC_GP16",
]
for idx, net in enumerate(rp_left_nets):
    s2.add_pin_stub(bx, y_top - idx * 200, "left", net, 1000)
for idx, net in enumerate(rp_right_nets):
    s2.add_pin_stub(bx + 2800, y_top - idx * 200, "right", net, 1000)

# Schottky diode isolating +5V rail -> RP_VSYS
s2.add_component(10000, 8200, "diode-1.sym", "D2", "1N5819", {"footprint": "SOD123"})
s2.add_net(9500, 8300, 10000, 8300, "+5V")
s2.add_net(10900, 8300, 11500, 8300, "RP_VSYS")
s2.write("02-rp2040-core.sch")


# ----------------------------------------------------------------------------
# Sheet 3: Direct MAX II EPM240T100C5N CPLD, JTAG & Shared-Bus Expansion
# ----------------------------------------------------------------------------
s3 = Sheet("Sheet 3: Direct EPM240T100C5N CPLD, JTAG & Shared-Bus Expansion (Option A)")
s3.add_text(1000, 14600, "Direct TQFP-100 on CPUBOARD (no prefab dev board). All 79 assigned I/Os match hdl/quartus/cpuboard_cpld.qsf.", size=10)

ex, ey = 5000, 2000
s3.add_component(ex, ey, "epm240t100.sym", "U1", "EPM240T100C5N")
# Height = (50+2)*200 = 10400; left pins at x=ex, right pins at x=ex+3200
ey_top = ey + 10400 - 200

epm_nets = {
    1: "PL_D0", 2: "PL_D1", 3: "PL_D2", 4: "PL_D3", 5: "PL_D4", 6: "PL_D5", 7: "PL_D6", 8: "PL_D7",
    9: "+3V3", 10: "GND", 11: "GND", 12: "CLK_50M", 13: "+3V3", 14: "CPLD_RST_N",
    15: "PL_CMD0", 16: "PL_CMD1", 17: "PL_RD_N", 18: "PL_WR_N", 19: "PL_RDY",
    20: "SRAM_CE_N", 21: "SRAM_OE_N", 22: "JTAG_TMS", 23: "JTAG_TDI", 24: "JTAG_TCK", 25: "JTAG_TDO",
    26: "SRAM_WE_L_N", 27: "SRAM_WE_H_N", 28: "SRAM_DIR", 29: "SRAM_BUF_OE_N", 30: "SA0",
    31: "+3V3", 32: "GND",
    33: "SA1", 34: "SA2", 35: "SA3", 36: "SA4", 37: "SA5", 38: "SA6", 39: "SA7", 40: "SA8",
    41: "SA9", 42: "SA10", 43: "SA11", 44: "SA12", 45: "+3V3", 46: "GND",
    47: "SA13", 48: "SA14", 49: "SA15", 50: "SA16",
    51: "SD0", 52: "SD1", 53: "SD2", 54: "SD3", 55: "SD4", 56: "SD5", 57: "SD6", 58: "SD7",
    59: "+3V3", 60: "GND", 61: "SD8", 62: "SD9", 63: "+3V3", 64: "SD10", 65: "GND",
    66: "SD11", 67: "SD12", 68: "SD13", 69: "SD14", 70: "SD15",
    71: "EXP_AD0", 72: "EXP_AD1", 73: "EXP_AD2", 74: "EXP_AD3", 75: "EXP_AD4", 76: "EXP_AD5", 77: "EXP_AD6", 78: "EXP_AD7",
    79: "GND", 80: "+3V3",
    81: "EXP_AD8", 82: "EXP_AD9", 83: "EXP_AD10", 84: "EXP_AD11", 85: "EXP_AD12", 86: "EXP_AD13", 87: "EXP_AD14", 88: "EXP_AD15",
    89: "EXP_CTRL0", 90: "EXP_CTRL1", 91: "EXP_CTRL2", 92: "EXP_CTRL3", 93: "GND", 94: "+3V3",
    95: "EXP_CTRL4", 96: "EXP_CTRL5", 97: "EXP_CTRL6", 98: "EXP_CTRL7", 99: "EXP_CTRL8", 100: "CPLD_SPARE_100",
}

for p in range(1, 51):
    s3.add_pin_stub(ex, ey_top - (p - 1) * 200, "left", epm_nets[p], 1200)
for p in range(51, 101):
    s3.add_pin_stub(ex + 3200, ey_top - (p - 51) * 200, "right", epm_nets[p], 1200)

# 10-pin Altera JTAG Header + 8x 100nF decoupling caps
s3.add_component(11500, 10000, "header10-2.sym", "J2", "ALTERA_JTAG_10P", {"footprint": "HDR_2X5_2.54MM"})
s3.add_text(11500, 12500, "J2: Standard 10-pin Altera JTAG (TCK/TDO/TMS/TDI/+3V3/GND)", size=9)
s3.add_text(11500, 7500, "J3: 26-pin Shared-Bus Expansion Header (DEFERRED Rev 1)", size=9)
s3.add_component(11500, 5000, "header26-2.sym", "J3", "EXP_BUS_26P", {"footprint": "HDR_2X13_2.54MM"})
s3.write("03-epm240-cpld.sch")


# ----------------------------------------------------------------------------
# Sheet 4: 2x TC551001PL-10 SRAM (256 KiB) & 2x SN74LVC4245A Level Shifters
# ----------------------------------------------------------------------------
s4 = Sheet("Sheet 4: 2x TC551001PL-10 (128Kx16) SRAM & 2x SN74LVC4245A Transceivers")
s4.add_text(1000, 14600, "U2=LOW (Even bytes, LA[0]=0), U3=HIGH (Odd bytes, LA[0]=1). U4/U6 translate 5V SRAM <-> 3.3V CPLD.", size=10)

def place_sram(sheet, sx, sy, refdes, we_net, d5v_prefix):
    sheet.add_component(sx, sy, "tc551001pl.sym", refdes, "TC551001PL-10")
    # Height = (17+2)*200 = 3800; left=17 addr, right=15 pins, width=1800 -> right x = sx+2400
    sy_top = sy + 3800 - 200
    for i in range(17):
        sheet.add_pin_stub(sx, sy_top - i * 200, "left", f"SA{i}", 800)
    right_nets = [
        "+5V", "GND", f"NC_{refdes}_1", "SRAM_CE_N", "+5V", "SRAM_OE_N", we_net,
        f"{d5v_prefix}0", f"{d5v_prefix}1", f"{d5v_prefix}2", f"{d5v_prefix}3",
        f"{d5v_prefix}4", f"{d5v_prefix}5", f"{d5v_prefix}6", f"{d5v_prefix}7",
    ]
    for idx, net in enumerate(right_nets):
        sheet.add_pin_stub(sx + 2400, sy_top - idx * 200, "right", net, 900)

def place_xceiver(sheet, tx, ty, refdes, a_prefix, b_start):
    sheet.add_component(tx, ty, "sn74lvc4245a.sym", refdes, "SN74LVC4245A")
    # Height = (12+2)*200 = 2800; width=2000 -> right x = tx+2600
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
        sheet.add_pin_stub(tx, ty_top - idx * 200, "left", net, 800)
    for idx, net in enumerate(right_nets):
        sheet.add_pin_stub(tx + 2600, ty_top - idx * 200, "right", net, 800)

place_sram(s4, 2500, 9500, "U2", "SRAM_WE_L_N", "SRAM_D5V_L")
place_sram(s4, 2500, 4000, "U3", "SRAM_WE_H_N", "SRAM_D5V_H")
place_xceiver(s4, 9500, 10000, "U4", "SRAM_D5V_L", 0)
place_xceiver(s4, 9500, 4500, "U6", "SRAM_D5V_H", 8)
s4.write("04-sram-and-levelshift.sch")
