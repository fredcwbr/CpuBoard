# CpuBoard — First RP2040 + MAX II EPM240 CPUBOARD (Lepton EDA)

Local electronics-design and HDL project for the first RP2040-based CPUBOARD (software-emulated Z80 with hardware 8×8 KiB memory mapper in an Intel/Altera MAX II EPM240 CPLD and 256 KiB local SRAM via two Toshiba TC551001PL-10 devices).

## Project Status

- **Phase:** Feasibility & Architecture Checkpoint (awaiting approval before pin-level schematics and HDL)
- **Feasibility Brief:** See [`docs/00-feasibility-brief.md`](docs/00-feasibility-brief.md)

## Repository Layout

- `docs/` — Architecture, feasibility brief, timing analysis, decision log, open issues, references
- `schematics/` — Native Lepton EDA `.sch` authoritative sources (created after checkpoint approval)
- `symbols/` — Project-local Lepton EDA `.sym` files with datasheet attribution (created after checkpoint approval)
- `hdl/` — Synthesizable CPLD HDL, testbenches, Quartus `.qsf`/`.sdc` constraints (created after checkpoint approval)
- `scripts/` — Reproducible generation, netlist/DRC, and simulation check scripts
- `generated/` — Clearly identified generated review drawings, BOMs, and validation logs

## Local Toolchain (Verified on Host)

- **OS:** Debian GNU/Linux 13 (Trixie)
- **Git:** `2.47.3`
- **Lepton EDA:** `1.9.18.20220529` (`lepton-cli`, `lepton-schematic`, `lepton-netlist`, `lepton-symcheck`, `lepton-export`, `lepton-sch2pcb`)
- **HDL Simulation / Synthesis:** `iverilog` / `vvp`, `verilator 5.032`, `ghdl 5.0.1`, `yosys 0.52`, `gtkwave 3.3.121-1`
- **CPLD Fitter / STA:** Quartus II 13.1 (`/home/fred/altera/13.1/quartus/bin/`) & ModelSim ASE (`/home/fred/altera/13.1/modelsim_ase/linuxaloem/`)
- **Scripting:** `python3 3.13.5`, `guile 3.0.10`
