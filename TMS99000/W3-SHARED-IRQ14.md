# W3 — Six-LP Shared-IRQ14 Primitives & Disposable `S300D` REGEN Dry-Run

**December 29, 2026 · Shared-IRQ14 host/target primitives implemented & verified; live `S300D` REGEN dry-run passed on disposable 803-cyl media; 815-cyl pristine REGEN & 6× `lprip` PTY chain pending.**

Direction: **Frederico Carlos Wilhelms**. Local implementation & verification:
**Google Antigravity (Gemini)**, Debian Linux x86-64, GCC `14.2.0`, ARM GCC
`12.2.1`, Pico SDK `2.3.1`, Python `3.13.5`. Original TI, Dave Pitts, Hercules /
Peter Kuschnerus, SIMH / Robert M. (Bob) Supnik and other contributor credits,
licenses and permission boundaries remain unchanged. No remote push or physical
flashing occurred.

## 1. Authoritative Per-LP Pending-Source Discovery (TI `GEN990` Evidence)

Per `UNIFIED-IMPLEMENTATION-SPEC.md` (v1.3) and `LP-SHARED-IRQ14-REVIEW.md`, no
pending-source bit was invented. Instead, TI's own `GEN990` (`XGEN`) was run on
a disposable copy of `system(2).dsk` (`SYS300` / `D300`) to add `LP02..LP06` at
approved CRU bases `>0220`, `>0240`, `>0260`, `>0280`, `>02A0` alongside
retained `LP01` (`>0180`), all on **printer-only shared IRQ 14** (`IRQ4`
exclusive, never used by LPs).

`GEN990` natively accepted all six parallel printers on IRQ 14 and generated:
- Level 14 trap vector switched from `DATA WSPE,PCS` (direct single-LP dispatch)
  to **`DATA WSPE,PCM`** (DX10 Multiple Interrupt Decoder).
- `WSPE` pointing `R9` to **`TABLE`** with six distinct `(CRU_probe, PDT, LPINT,
  MAP)` entries (`PDLP01..PDLP06`, `MPLP01..MPLP06`):
  - `LP01`: `>019E` (`>0180 + >001E`, CRU bit 15)
  - `LP02`: `>023E` (`>0220 + >001E`, CRU bit 15)
  - `LP03`: `>025E` (`>0240 + >001E`, CRU bit 15)
  - `LP04`: `>027E` (`>0260 + >001E`, CRU bit 15)
  - `LP05`: `>029E` (`>0280 + >001E`, CRU bit 15)
  - `LP06`: `>02BE` (`>02A0 + >001E`, CRU bit 15)
- `PCM` executes `MOV *R8+,R12; JEQ RETURN; TB 0; JNE PCM30` — probing each LP's
  **CRU bit 15** non-destructively (`EQ=1` = interrupting → `BLWP` into that
  printer's `PDLP0n`/`LPINT`, which acknowledges via `SBZ 15`).

## 2. Implemented Changes

- **Host reference simulator (`SIM990_LP01_CANDIDATE` only; default build untouched):**
  - `software/ti990_os/sim990/simlp01_candidate.h`: added `lp01_tb_bit()`
    implementing non-destructive enable-gated CRU bit 15 (`intenabled &&
    lp01.pending`) alongside preserved `TB 13` ready and `TB 11`/`TB 14`;
    tightened `lp01_irq_taken()` to mark `servicing=1` only on printers actually
    pending at vector entry.
  - `software/ti990_os/sim990/simio.c`: extended `testbit()` under
    `#ifdef SIM990_LP01_CANDIDATE` to resolve effective CRU bit addresses across
    attached `PRINTER` 16-bit windows without mutating guest `R12` (matching
    `VDT911`), so `R12 = base + >001E; TB 0` dispatches directly to `lp01_tb_bit()`.
- **RP2040 target firmware (`src/ti990_mux.c`):**
  - Rejected `irq_level == 4` in `ti990_mux_configure_lp()` (IRQ4 exclusivity).
  - Gated `ti990_mux_refresh_lp_irq()` on `lp->irq_en` so masked/disabled LPs
    retain local `irq_pending` without asserting CPU IRQ14.
  - Updated `ti990_mux_cru_read()` LP bit 15 to return `(lp->irq_en &&
    lp->irq_pending)` (non-destructive DX10 `PCM` probe) and `bit 13` (`!ready`),
    `bits 11/14` (`1`).
  - Updated `ti990_mux_cru_write()` to support DX10 `LPDSR` `SBO 14` (enable +
    coalesced initial-ready event on `0→1`), `SBZ 14` (disable while retaining
    local pending), and `SBZ 15` (acknowledge + level refresh), preserving W1
    `SBO 15` compatibility.

## 3. Verification & ARM Budget

| Suite | Normal | ASan/UBSan |
|---|---|---|
| W3 host 6-LP shared-IRQ14 + real DX10 `PCM` (`test_w3_lp_shared_irq14.c`) | **1,096 checks, 0 failures** | **1,096 checks, 0 failures** |
| W3 target 6-LP shared-IRQ14 + real DX10 `PCM` (`test_w3_target_lp_irq14.c`, `-Werror`) | **1,068 checks, 0 failures** | **1,068 checks, 0 failures** *(shift excluded on pre-existing `tms99000.c:532`)* |
| Retained W1 target / W2 mux48 / monitor / multi-LP / LPDSR | **PASS (0 failures)** | **PASS (0 failures)** |

- **Fresh W3 ARM build (`vcc-gnd_yd-rp2040_16m`, Pico SDK `2.3.1`, ARM GCC `12.2.1`, `0` warnings):**
  - Static main SRAM: **`193,244 / 262,144` B (`73.72%`, `+0` B vs. W2)**.
  - Firmware Flash code-window span: **`118,820 / 1,048,576` B (`11.33%`, `+472` B vs. W2)**.
  - UF2 SHA-256: `b6c9ecd73ccf66ad5503c20c3d71fec94ba3de92ebb115808fb74bf0c8f2b487`.

## 4. Live Native `S300D` REGEN Dry-Run (Disposable 803-Cyl `system(2).dsk`)

Executed on a disposable copy of `system(2).dsk` (803 cylinders, pre-SVS-815
dry-run; original `2d38ebc8...` verified unchanged afterwards) using W3
candidate `sim990` with `p1..p6` at `>180`, `>220..>2A0` on IRQ 14:

- **`XGEN` (`GEN990`)**: `D300` → `S300D` with `LP01..LP06` on IRQ 14 — **PASS**.
- **`ALGS`**: Assembled `D$SOURCE` (`0` errors, `ERRFIL` 0 lines), linked `S300D`
  (`**** LINKING COMPLETED`), generated `PATCHFIL` (`1,306` lines) — **`*** ALGS
  - NORMAL TERMINATION ***`**.
- **`PGS`**: Applied patches (`1,806` lines in `PGSLIST`) — **`SYSTEM S300D
  BOOTABLE`**.
- **`IGS`**: Installed `PRIMARY SYSTEM = S300D`, `SECONDARY SYSTEM = D300`.
- **Controlled `S300D` reboot & live 6-LP shared-IRQ14 I/O:**
  - Booted cleanly to `DX10 "S300D   " SYSTEM IPL`.
  - Individual `SVS` (`SHORT=YES`) to all six printers `LP01..LP06`: all six
    printed exact **`279` bytes** (`PRIMARY SYSTEM IMAGE: S300D`, `CONTROLLER
    ERRORS : 0`) **unassisted (`used_f1=False`)**; `lp01/03/04/06` share exact
    SHA-256 `d70bacc38d42cab449d5c0afcdd9797518fc4f0e2e7d5c4a03b9953430dc5ef0`.
  - Simultaneous overlapping `LTS` from `ST01 → LP02` and `ST02 → LP05` on
    shared IRQ 14: both printed exact **`1,621` bytes** (`1,900` B total each),
    identical SHA-256 `c410a4c385fd99a9ac9b032dc48647ce89a6830b086f6eeb10d9c4524d3c2e0f`,
    with zero byte loss or cross-printer mixing.

### Operational Notes Recorded for the 2027-01-05 815-Cylinder `.dsk` REGEN

1. Use 5-character system name **`S300D`** so phase suffixes `S300D1..S300DD`
   fit DX10's 6/8-character link/image naming cleanly while retaining `D300` as
   `SECONDARY SYSTEM`.
2. In `XGEN` (`GEN990`) loaded from `D300`, prompts start directly at `DEVICE
   TYPE?` and auto-assign `LP02..LP06`; exit with blank Return → `BUILD` → `YES`.
3. `ALGS` and `PGS` run in background batch (`QBID TASK=>20`), logging
   completion to `ALGSLIST` / `PGSLIST` rather than ST01 foreground; supply
   volume name `SYS300` to `PGS`, and run `IDT` first if you want to clear the
   benign `WARNING: SYSTEM IS NOT INITIALIZED` banner in batch logs.
4. Remaining W3 closure gates before pristine promotion: repeat `S300D` REGEN on
   the **815-cylinder** Alpha `system.dsk` (available after 2027-01-05) and run
   end-to-end 6× isolated `LP↔PTY↔lprip` (`lp01-framed-eoj/1` + `LP-FFFF`) peer
   validation.
