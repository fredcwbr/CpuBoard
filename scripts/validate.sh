#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p generated

echo "=== 1. Lepton Symbol Check ==="
lepton-symcheck -v symbols/*.sym | tee generated/symcheck.log

echo "=== 2. Lepton DRC2 Netlist Check ==="
lepton-netlist -g drc2 -o generated/drc2.txt schematics/*.sch
echo "DRC2 report written to generated/drc2.txt"

echo "=== 3. Lepton BOM2 Generation ==="
lepton-netlist -g bom2 -O attribs=device,value,footprint -o generated/bom2.txt schematics/*.sch
echo "BOM2 report written to generated/bom2.txt"

echo "=== 4. Lepton Review Drawing Export (PDF) ==="
for sch in schematics/*.sch; do
    base="$(basename "$sch" .sch)"
    lepton-export -f pdf -o "generated/${base}.pdf" "$sch"
done
echo "Exported review PDFs to generated/*.pdf"

echo "=== 5. Icarus Verilog HDL Simulation ==="
iverilog -g2001 -Wall -o generated/tb_cpuboard_cpld.vvp hdl/cpuboard_cpld.v hdl/tb_cpuboard_cpld.v
vvp generated/tb_cpuboard_cpld.vvp | tee generated/sim.log

echo "=== ALL LOCAL CHECKS COMPLETED ==="
