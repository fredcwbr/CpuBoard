#!/usr/bin/env python3
"""Generate overlapped 300-mil / 600-mil DIP-32 footprint (footprints/DIP32_300_600.fp)."""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP_PATH = os.path.join(ROOT, "footprints", "DIP32_300_600.fp")
os.makedirs(os.path.dirname(FP_PATH), exist_ok=True)

lines = [
    'Element["" "Overlapped 300/600-mil DIP-32" "U?" "DIP32_300_600" 0 0 0 -10000 0 100 ""]',
    "(",
]

# Coordinates in 0.01 mil (100 mil = 10000)
# Outer 600-mil rows: X = 0 (pins 1..16) and X = 60000 (pins 32..17)
# Inner 300-mil rows: X = 15000 (pins 1..16) and X = 45000 (pins 32..17)
# Thickness = 6200 (62 mil), Clearance = 2000 (20 mil), Mask = 6800, Drill = 3500 (35 mil)
for i in range(16):
    y = i * 10000
    p_left = i + 1
    p_right = 32 - i
    fl_l = '"square"' if p_left == 1 else '""'
    # Left 600-mil & 300-mil pins (same pin number)
    lines.append(f'    Pin[0 {y} 6200 2000 6800 3500 "{p_left}" "{p_left}" {fl_l}]')
    lines.append(f'    Pin[15000 {y} 6200 2000 6800 3500 "{p_left}" "{p_left}" {fl_l}]')
    # Right 300-mil & 600-mil pins (same pin number)
    lines.append(f'    Pin[45000 {y} 6200 2000 6800 3500 "{p_right}" "{p_right}" ""]')
    lines.append(f'    Pin[60000 {y} 6200 2000 6800 3500 "{p_right}" "{p_right}" ""]')

# Silkscreen outlines: 600-mil outer body + 300-mil inner body + Pin 1 notch
lines += [
    "    ElementLine[-5000 -5000 65000 -5000 1000]",
    "    ElementLine[65000 -5000 65000 155000 1000]",
    "    ElementLine[65000 155000 -5000 155000 1000]",
    "    ElementLine[-5000 155000 -5000 -5000 1000]",
    "    ElementLine[10000 -5000 10000 155000 600]",
    "    ElementLine[50000 -5000 50000 155000 600]",
    "    ElementArc[30000 -5000 5000 5000 0 180 1000]",
    ")",
]

with open(FP_PATH, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print(f"Wrote {FP_PATH}")
