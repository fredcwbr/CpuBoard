#!/usr/bin/env python3
"""Generate manufacturer-verified Lepton EDA .sym files for CPUBOARD Rev 1."""

import os

SYM_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "symbols")
os.makedirs(SYM_DIR, exist_ok=True)


def write_sym(filename, device, refdes, footprint, description, doc, left_pins, right_pins, width=2400):
    """Write a clean Lepton EDA .sym file on a 100-mil grid."""
    n_rows = max(len(left_pins), len(right_pins))
    height = (n_rows + 2) * 200
    x0 = 300
    x1 = x0 + width
    y0 = 0
    y1 = height

    lines = ["v 20220529 2"]
    # Component box
    lines.append(f"B {x0} {y0} {width} {height} 3 0 0 0 -1 -1 0 -1 -1 -1 -1 -1")

    # Attributes
    attrs = [
        (f"device={device}", x0, y1 + 100, 1),
        (f"refdes={refdes}?", x0, y1 + 300, 1),
        (f"footprint={footprint}", x0, y0 - 200, 0),
        (f"description={description}", x0, y0 - 400, 0),
        (f"documentation={doc}", x0, y0 - 600, 0),
    ]
    for text, ax, ay, vis in attrs:
        lines.append(f"T {ax} {ay} 8 10 {vis} 1 0 0 1")
        lines.append(text)

    seq = 1
    # Left pins (pin end at x=0, body at x=x0)
    for idx, (pinnum, label, ptype) in enumerate(left_pins):
        py = y1 - 200 - idx * 200
        lines.append(f"P 0 {py} {x0} {py} 1 0 0")
        lines.append("{")
        lines.append(f"T {x0 - 50} {py + 50} 5 8 1 1 0 6 1")
        lines.append(f"pinnumber={pinnum}")
        lines.append(f"T {x0 - 50} {py - 50} 5 8 0 1 0 8 1")
        lines.append(f"pinseq={seq}")
        lines.append(f"T {x0 + 50} {py} 9 8 1 1 0 1 1")
        lines.append(f"pinlabel={label}")
        lines.append(f"T {x0 + 50} {py - 100} 5 8 0 1 0 1 1")
        lines.append(f"pintype={ptype}")
        lines.append("}")
        seq += 1

    # Right pins (pin end at x=x1+300, body at x=x1)
    for idx, (pinnum, label, ptype) in enumerate(right_pins):
        py = y1 - 200 - idx * 200
        lines.append(f"P {x1 + 300} {py} {x1} {py} 1 0 0")
        lines.append("{")
        lines.append(f"T {x1 + 50} {py + 50} 5 8 1 1 0 0 1")
        lines.append(f"pinnumber={pinnum}")
        lines.append(f"T {x1 + 50} {py - 50} 5 8 0 1 0 2 1")
        lines.append(f"pinseq={seq}")
        lines.append(f"T {x1 - 50} {py} 9 8 1 1 0 7 1")
        lines.append(f"pinlabel={label}")
        lines.append(f"T {x1 - 50} {py - 100} 5 8 0 1 0 7 1")
        lines.append(f"pintype={ptype}")
        lines.append("}")
        seq += 1

    path = os.path.join(SYM_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {path} ({seq - 1} pins)")


# 1. Toshiba TC551001PL-10 (JEDEC DIP-32, 128K x 8, 5V, 100 ns)
tc551001_left = [
    (12, "A0", "in"), (11, "A1", "in"), (10, "A2", "in"), (9, "A3", "in"),
    (8, "A4", "in"), (7, "A5", "in"), (6, "A6", "in"), (5, "A7", "in"),
    (27, "A8", "in"), (26, "A9", "in"), (23, "A10", "in"), (25, "A11", "in"),
    (4, "A12", "in"), (28, "A13", "in"), (3, "A14", "in"), (31, "A15", "in"),
    (2, "A16", "in"),
]
tc551001_right = [
    (32, "VDD", "pwr"), (16, "GND", "pwr"), (1, "NC_A17", "in"),
    (22, "_CE1", "in"), (30, "CE2", "in"), (24, "_OE", "in"), (29, "_WE", "in"),
    (13, "IO1", "io"), (14, "IO2", "io"), (15, "IO3", "io"), (17, "IO4", "io"),
    (18, "IO5", "io"), (19, "IO6", "io"), (20, "IO7", "io"), (21, "IO8", "io"),
]
write_sym(
    "tc551001pl.sym",
    "TC551001PL-10",
    "U",
    "DIP32_300_600.fp",
    "Toshiba 128Kx8 100ns 5V CMOS SRAM (Overlapped 300/600-mil DIP-32)",
    "Toshiba TC551001PL/BPL Datasheet",
    tc551001_left,
    tc551001_right,
    width=1800,
)

# 2. TI SN74LVC4245A (24-pin 3.3V<->5V Octal Dual-Supply Transceiver)
lvc4245_left = [
    (1, "VCCA_5V", "pwr"), (2, "DIR", "in"), (22, "_OE", "in"),
    (3, "A1", "io"), (4, "A2", "io"), (5, "A3", "io"), (6, "A4", "io"),
    (7, "A5", "io"), (8, "A6", "io"), (9, "A7", "io"), (10, "A8", "io"),
    (11, "GND1", "pwr"),
]
lvc4245_right = [
    (23, "VCCB1_3V3", "pwr"), (24, "VCCB2_3V3", "pwr"),
    (21, "B1", "io"), (20, "B2", "io"), (19, "B3", "io"), (18, "B4", "io"),
    (17, "B5", "io"), (16, "B6", "io"), (15, "B7", "io"), (14, "B8", "io"),
    (12, "GND2", "pwr"), (13, "GND3", "pwr"),
]
write_sym(
    "sn74lvc4245a.sym",
    "SN74LVC4245A",
    "U",
    "so(24)",
    "TI 8-Bit Dual-Supply Bus Transceiver (A=5V, B=3.3V)",
    "TI SCAS375 SN74LVC4245A Datasheet",
    lvc4245_left,
    lvc4245_right,
    width=2000,
)

# 3. YD-RP2040 Core Board (40-pin Pico-compatible header)
rp2040_left = [
    (1, "GP0", "io"), (2, "GP1", "io"), (3, "GND1", "pwr"), (4, "GP2", "io"),
    (5, "GP3", "io"), (6, "GP4", "io"), (7, "GP5", "io"), (8, "GND2", "pwr"),
    (9, "GP6", "io"), (10, "GP7", "io"), (11, "GP8", "io"), (12, "GP9", "io"),
    (13, "GND3", "pwr"), (14, "GP10", "io"), (15, "GP11", "io"), (16, "GP12", "io"),
    (17, "GP13", "io"), (18, "GND4", "pwr"), (19, "GP14", "io"), (20, "GP15", "io"),
]
rp2040_right = [
    (40, "VBUS", "pwr"), (39, "VSYS", "pwr"), (38, "GND8", "pwr"), (37, "3V3_EN", "in"),
    (36, "3V3_OUT", "pwr"), (35, "ADC_VREF", "pwr"), (34, "GP28", "io"), (33, "AGND", "pwr"),
    (32, "GP27", "io"), (31, "GP26", "io"), (30, "RUN", "in"), (29, "GP22", "io"),
    (28, "GND7", "pwr"), (27, "GP21_CLKOUT", "io"), (26, "GP20", "io"), (25, "GP19", "io"),
    (24, "GP18", "io"), (23, "GND6", "pwr"), (22, "GP17", "io"), (21, "GP16", "io"),
]
write_sym(
    "yd-rp2040.sym",
    "YD-RP2040",
    "MOD",
    "dip(40, 600)",
    "YD-RP2040 Core Board (Pico-compatible 40-pin header)",
    "VCC-GND YD-RP2040 / Raspberry Pi Pico Pinout",
    rp2040_left,
    rp2040_right,
    width=2200,
)

# 4. Intel/Altera MAX II EPM240T100C5N (TQFP-100, all 100 pins)
epm_special = {
    9: ("VCCIO1_9", "pwr"), 10: ("GNDIO_10", "pwr"), 11: ("GNDINT_11", "pwr"),
    12: ("GCLK0_12", "clk"), 13: ("VCCINT_13", "pwr"), 14: ("GCLK1_14", "clk"),
    22: ("TMS", "in"), 23: ("TDI", "in"), 24: ("TCK", "clk"), 25: ("TDO", "out"),
    31: ("VCCIO1_31", "pwr"), 32: ("GNDIO_32", "pwr"),
    45: ("VCCIO1_45", "pwr"), 46: ("GNDIO_46", "pwr"),
    59: ("VCCIO2_59", "pwr"), 60: ("GNDIO_60", "pwr"),
    62: ("GCLK2_62", "clk"), 63: ("VCCINT_63", "pwr"), 64: ("GCLK3_64", "clk"),
    65: ("GNDINT_65", "pwr"),
    79: ("GNDIO_79", "pwr"), 80: ("VCCIO2_80", "pwr"),
    93: ("GNDIO_93", "pwr"), 94: ("VCCIO2_94", "pwr"),
}
epm_left = []
epm_right = []
for p in range(1, 51):
    lbl, pt = epm_special.get(p, (f"IO_{p}", "io"))
    epm_left.append((p, lbl, pt))
for p in range(51, 101):
    lbl, pt = epm_special.get(p, (f"IO_{p}", "io"))
    epm_right.append((p, lbl, pt))

write_sym(
    "epm240t100.sym",
    "EPM240T100C5N",
    "U",
    "qfp(100, 14x14, 0.5)",
    "Intel/Altera MAX II CPLD 240 LE TQFP-100",
    "Intel/Altera MAX II Device Handbook & EPM240T100 Pin-Out",
    epm_left,
    epm_right,
    width=2600,
)

# 5. Barrel Power Jack (RA722PC, matching footprints/Power_Jack.fp pads 2, 3, 4)
write_sym(
    "power-jack-ra722pc.sym",
    "POWER_JACK_RA722PC",
    "J",
    "Power_Jack.fp",
    "DC Barrel Power Jack (RA722PC, 3-pin: 2=Tip/+5V, 3=Sleeve/GND, 4=Shunt)",
    "User-provided Power_Jack.fp (RA722PC)",
    [],
    [(2, "TIP_5V", "pwr"), (3, "SLEEVE_GND", "pwr"), (4, "SHUNT", "pas")],
    width=1200,
)

# 6. 3-Pin Multi-SRAM Pin 30 Jumper (1=+5V, 2=SRAM_P30, 3=OPT_A17_GND)
write_sym(
    "jumper3.sym",
    "JUMPER_3P",
    "JP",
    "connector(1, 3)",
    "3-Pin Jumper (1=+5V for 28p VCC / 32p CE2, 2=SRAM Pin 30, 3=A17/GND)",
    "Standard 2.54mm 3-pin header",
    [(1, "P1_5V", "pas"), (2, "P2_COM", "pas"), (3, "P3_OPT", "pas")],
    [],
    width=1000,
)

# 7. AMS1117-3.3 Linear Regulator (SOT-223)
write_sym(
    "ams1117-33.sym",
    "AMS1117-3.3",
    "U",
    "SOT223",
    "1A 3.3V Low-Dropout Linear Regulator",
    "AMS1117 Datasheet",
    [(3, "VIN", "pwr"), (1, "GND", "pwr")],
    [(2, "VOUT", "pwr")],
    width=1200,
)

# 8. 10-Pin Altera JTAG Header (Standard USB-Blaster pinout)
write_sym(
    "jtag-10p.sym",
    "ALTERA_JTAG_10P",
    "J",
    "connector(2, 5)",
    "Standard 10-Pin Altera JTAG Header (USB-Blaster)",
    "Intel/Altera MAX II Device Handbook",
    [(1, "TCK", "pas"), (3, "TDO", "pas"), (5, "TMS", "pas"), (7, "NC_7", "pas"), (9, "TDI", "pas")],
    [(2, "GND_2", "pwr"), (4, "VCC_3V3", "pwr"), (6, "NC_6", "pas"), (8, "NC_8", "pas"), (10, "GND_10", "pwr")],
    width=1400,
)

# 9. 26-Pin Shared-Bus Expansion Header (Option A: 25 CPLD I/Os + GND)
exp_left = [(i + 1, f"EXP_AD{i}", "pas") for i in range(13)]
exp_right = (
    [(14, "EXP_AD13", "pas"), (15, "EXP_AD14", "pas"), (16, "EXP_AD15", "pas")]
    + [(17 + i, f"EXP_CTRL{i}", "pas") for i in range(9)]
    + [(26, "GND", "pwr")]
)
write_sym(
    "exp-bus-26p.sym",
    "EXP_BUS_26P",
    "J",
    "connector(2, 13)",
    "26-Pin Shared-Bus Expansion Header (Option A, Rev 1 Deferred)",
    "CPUBOARD Rev 1 Architecture",
    exp_left,
    exp_right,
    width=1800,
)

# 10. TI/Maxim MAX3232 (16-pin DIP-16/SOIC-16, 3.3V-native Dual RS-232 Transceiver)
max3232_left = [
    (16, "VCC_3V3", "pwr"), (15, "GND", "pwr"),
    (11, "T1IN", "in"), (12, "R1OUT", "out"),
    (10, "T2IN", "in"), (9, "R2OUT", "out"),
    (1, "C1+", "pas"), (3, "C1-", "pas"),
]
max3232_right = [
    (2, "V+", "pas"), (6, "V-", "pas"),
    (14, "T1OUT", "out"), (13, "R1IN", "in"),
    (7, "T2OUT", "out"), (8, "R2IN", "in"),
    (4, "C2+", "pas"), (5, "C2-", "pas"),
]
write_sym(
    "max3232.sym",
    "MAX3232",
    "U",
    "dip(16, 300)",
    "Dual RS-232 Transceiver (3.3V native, pin-compatible with MAX232)",
    "TI MAX3232 Datasheet (SLLS410)",
    max3232_left,
    max3232_right,
    width=1800,
)

# 11. 10-Pin IDC RS-232 Header (Standard DB9 ribbon pinout: pins 1-9, pin 10 NC)
write_sym(
    "rs232-10p.sym",
    "RS232_10P",
    "J",
    "connector(2, 5)",
    "10-Pin IDC RS-232 Header (DB9 pins 1-9: DCD,RX,TX,DTR,GND,DSR,RTS,CTS,RI; 10=NC)",
    "Standard 2x5 IDC to DB9 RS-232 Header",
    [(1, "DCD", "pas"), (2, "RXD", "pas"), (3, "TXD", "pas"), (4, "DTR", "pas"), (5, "GND", "pwr")],
    [(6, "DSR", "pas"), (7, "RTS", "pas"), (8, "CTS", "pas"), (9, "RI", "pas"), (10, "NC_10", "pas")],
    width=1400,
)



