#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
mkdir -p pcb generated

echo "=== 1. Regenerate Footprints, Symbols & Schematics ==="
python3 scripts/generate_footprints.py
python3 scripts/generate_symbols.py
python3 scripts/generate_schematics.py

echo "=== 2. Export tEDAx Netlist ==="
lepton-netlist -g tEDAx -o pcb/cpuboard.tdx schematics/*.sch

echo "=== 3. Import Netlist & Auto-Place Footprints in pcb-rnd (pcb/cpuboard.rp) ==="
pcb-rnd --gui batch -c "rc/library_search_paths+=./footprints" <<'EOF'
ChangeSize(Drawing, 160mm, 100mm)
LoadTedaxFrom(netlist, pcb/cpuboard.tdx)
DisperseElements(all)
AddRats(AllRats)
Select(All)
AutoPlaceSelected()
2
Unselect(All)
Query(select, "@.type == SUBC && @.p.flag.onsolder")
Flip(Selected)
Unselect(All)
AddRats(AllRats)
SaveTo(LayoutAs, pcb/cpuboard.rp)
Export(png, --outfile, generated/pcb-preview.png, --dpi, 150)
Quit()
EOF

echo "=== PCB GENERATED: pcb/cpuboard.rp ==="
