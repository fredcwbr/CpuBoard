## Third-party simulator licensing — clarification pending

The TI-990 work incorporates/adapts Dave Pitts’s **sim990**. The supplied vendor
baseline corresponds to sim990 1.5.0. Original source headers, credits and the
vendor `README.txt` are retained. In particular, `ibmfloat.c` credits **Peter
Kuschnerus (2000–2003)** and states that it was borrowed from **Hercules**.
Historical Hercules licensing records and the current upstream floating-point
module identify **Q Public License 1.0** terms. The terminal routines also
explicitly credit **SIMH / Robert M. (Bob) Supnik**; the source's original
spelling and all original credits remain unchanged. SIMH and Hercules are
distinct projects, and neither is represented as the author of the entire
sim990 adaptation.

Current upstream sim990 3.6.0 separately includes an **MIT license naming Dave
Pitts**. Its presence does not, by itself, establish additional licensing
permission for the Hercules-derived portions of the older code. Dave’s recorded
permission to mirror his site with attribution is also not a blanket
third-party relicensing grant.

**Frederico Carlos Wilhelms claims no ownership, authorship, relicensing power,
or other authority whatsoever over these third-party contributions. All such
rights remain with their respective holders. No new license is assigned to
`ibmfloat.c` or the other affected third-party material by this import.** Any
repository-wide GPLv3 or other license statement must not be read as a new
grant for those contributions. Existing applicable licenses, copyright notices,
conditions, credits, and disclaimers are retained; reference copies are labeled
by their upstream source and scope, not presented as replacement licenses.

For notice preservation, we cite **QPL 1.0 §3(a)**:

> Modifications must not alter or remove any copyright notices in the Software.

This citation documents an upstream obligation; it does **not** place the
Hercules-derived code under GPLv3, authorize a GPL/QPL combination, or create a
temporary exception while permission is sought. All other applicable QPL
conditions remain relevant. Any GPLv3 project context is subject to this
third-party licensing boundary, not a replacement for it.

We are trying to reach Dave Pitts, Peter Kuschnerus, and any other relevant
rights holders to clarify the terms and request permission on whatever license
or conditions they may choose to allow—or to respect their decision not to
authorize the proposed use. We will act accordingly. Contact research and draft
requests do not constitute permission; no additional authorization is claimed
as received.

**Rights-holder concerns:** a simple email to **fredcw@gmail.com**, identifying
the affected file/code and the concern, is sufficient to request exclusion.
No formal legal notice is required under this voluntary project policy. On such
a notification, the maintainer will suspend further distribution of the disputed
material and exclude the affected code from the maintained repository pending
clarification, without asserting ownership, relicensing authority, or an
entitlement to retain the disputed contribution against the request. Seeking
direct authorization continues independently; citation of §3(a) does not end
that effort or make permission unnecessary. Removal from the current tree does
not erase earlier Git history,
clones, forks, or downloads; any necessary history/publication cleanup will be
handled separately. This policy does not limit anyone's legal rights or remedies.

Pending clarification, we are preserving the relevant source history and notices
locally and deferring new public publication of the unresolved import and
combined artifacts. This disclaimer and the voluntary removal policy are not
permission, a new license, a linking exception, or a substitute for compliance.
See [the simulator’s third-party notices](TMS99000/software/ti990_os/sim990/THIRD-PARTY-NOTICES.md)
for source identities, reference license texts, scope limitations and permission
status.

Dave Pitts: https://www.cozx.com/dpitts/ti990.html
Hercules: https://sdl-hercules-390.github.io/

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
