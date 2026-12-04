# CPUBOARD — Feasibility Brief & Architecture Checkpoint

**Date:** 2026-12-04  
**Status:** Preliminary Feasibility Study — **STOPPED FOR APPROVAL** before pin-level schematic or HDL generation.

---

## 1. Block Diagram & Requirements Matrix

```
                     +5V Barrel Jack
                            |
         +------------------+------------------+
         |                  |                  |
   [+5V Rail]      [3.3V Regulator]     [2.5V Reg (Deferred)]
         |                  |                  |
         |         +--------+--------+         |
         |         |                 |         |
         |   +-----v------+   +------v-----+   |
         |   | YD-RP2040  |   |  EPM240    |   |
         |   | Core Board |   | T100C5N    |   |
         |   | (Z80 Emu)  |   | Dev Board  |   |
         |   +-----+------+   +---+----+---+   |
         |         |  50MHz Clk   |    |       |
         |         +------------->|    |       |
         |         |  Const-Width |    |       |
         |         |<============>|    |       |
         |         |  Proc Link   |    |       |
         |                        |    |       |
         |     SA[16:0], /WE_L/H, |    |       |
         |     /OE (3.3V -> 5V    |    |  [Shared Bus Glue]
         |     TTL-compat inputs) |    |  (24A/16D <=40MHz,
         |         +--------------+    |   2.5V LVTTL + M-LVDS)
         |         |                   |   **PIN BUDGET DEFICIT**
         |         |   SD[15:0]        |   **SEE SECTION 3**
         |         |  +-----------+    |
         |         +->| 3.3V<->5V |<---+
         |            | Transcvrs |  (DIR controlled by EPM240)
         |            +-----+-----+
         |                  |
         v                  v
  +--------------+   +--------------+
  | TC551001PL-10|   | TC551001PL-10|
  | 128K x 8 LOW |   | 128K x 8 HIGH|
  | (Even Bytes) |   | (Odd Bytes)  |
  +--------------+   +--------------+
```

### Requirements Matrix

| Category | Item | Status | Notes |
|---|---|---|---|
| Processor | RP2040 software-emulated Z80 (YD-RP2040 Core Board, MLB2058624417) | **CONFIRMED** | Future targets (DDP-516, Nova 1220, PDP-11) are considerations only |
| CPLD | Intel/Altera MAX II `EPM240T100C5N` dev board (MLB2037970209) | **CONFIRMED** | TQFP-100, 240 LEs, 80 user I/O pins |
| Internal Clock | 50 MHz EPM240 design clock generated from RP2040 | **CONFIRMED** | Must use integer divider (e.g. `clk_sys = 100` or `150 MHz`) on `CLOCK_GPOUT0` (`GPIO21`) to avoid fractional jitter; must not conflict with EPM240 board's onboard 50 MHz oscillator |
| Local SRAM | 2× Toshiba `TC551001PL-10` (DIP-32, 128K × 8, 100 ns, 5.0 V ± 10%) | **CONFIRMED** | Organized as 128K × 16 (256 KiB), shared `SA[16:0]`, independent low/high byte lanes |
| Z80 Mapper | 8 × 8 KiB windows → 32 × 8 KiB pages (40 state bits), little-endian `LA[0]` | **CONFIRMED** | `win = LA[15:13]`, `word_addr = {page[win][4:0], LA[12:1]}` |
| Power Input | Single +5 V barrel jack input | **CONFIRMED** | Local 3.3 V regulation required; 2.5 V rail deferred until shared-bus PHY is defined |
| Processor Link | 8-bit multiplexed parallel link with `WAIT`/`RDY` handshake (13 pins) | **PROPOSED** | See Section 6 for candidates; awaiting approval |
| SRAM Level Shift | 2× 8-bit bidirectional 3.3 V↔5 V bus transceivers (`SN74LVC4245A` or equiv.) on `SD[15:0]` | **PROPOSED** | Direct 3.3 V drive on `SA[16:0]` and control inputs (`VIH_min = 2.2 V`) |
| Mapper Semantics | Reset identity map (`page[i] = i`), mapper registers via dedicated command/control cycle | **PROPOSED** | Open for approval; see Section 2 |
| Shared Bus | 24-bit addr / 16-bit data ≤ 40 MHz, 2.5 V LVTTL + M-LVDS/TIA-899 `D`-nets | **OPEN** | Connector, pinout, arbitration, PHY unconfirmed; **cannot fit non-multiplexed on EPM240T100** |
| VPMMU / OS | VPMMU paused; Xinu/Zeal is OS direction only | **CONFIRMED** | Out of scope for this schematic |

---

## 2. Consolidated Blocking Questions

1. **Shared-bus pin deficit resolution:** `EPM240T100C5N` has only **80 user I/O pins** (79 if the dev board's onboard 50 MHz oscillator stays connected). Local SRAM (38 pins) + clock/reset (2 pins) + processor link (13 pins) leaves **~26 pins**, which cannot directly drive a non-multiplexed 24-bit address + 16-bit data (40+ pin) shared bus. Which direction do you approve?
   - **Option A (Recommended for Rev 1):** Budget ~22–26 EPM240 pins as a **16-bit multiplexed shared-bus expansion header** (external address latches + 2.5 V LVTTL / M-LVDS transceivers on a future mezzanine or Rev 2), keeping the `EPM240T100C5N` dev board.
   - **Option B:** Defer shared-bus pins on this bench prototype and evaluate a larger CPLD (e.g., `EPM570T144C5N`, 116 I/O) or a second bridge CPLD when the shared-bus contract is finalized.
2. **Processor-link selection:** Approve **Candidate A (8-bit multiplexed parallel, 13 pins)** from Section 6, or prefer Candidate B (4-bit nibble) or C?
3. **Mapper reset & register semantics:** Approve identity reset mapping (`window[0..7] -> page[0..7]`) and writing mapper registers via a dedicated processor-link `REG_WR` command (so Z80 memory space is never polluted), with updates taking effect on the next memory transaction?
4. **Local datasheets & supplemental symbols:** Should I inspect `/home/fred/Documentos/Eletronica` and `/home/fred/sketchbook_bkp/Bima01/{sym,footprints,packages}` (requires a one-time read outside the workspace) to use your exact local datasheets and symbols?
5. **EPM240 dev board onboard oscillator:** Confirm which pin your physical board's 50 MHz oscillator is wired to (typically `PIN_12` or `PIN_64`), and whether we will leave it unpowered/unused while feeding the RP2040's 50 MHz clock to a different `GCLK` pin.

---

## 3. Package-Specific Pin Budget

### A. YD-RP2040 Core Board (Pico-compatible headers)
- **Total RP2040 GPIOs:** 30 (`GP0..GP29`).
- **Reserved/occupied on YD-RP2040:**
  - `GP23`: Onboard WS2812B RGB LED
  - `GP24`: Typically VBUS sense / user key (varies by board rev — treat as reserved until verified)
  - `GP25`: Onboard blue USR LED
  - `SWCLK`, `SWDIO`, `RUN`: Debug & reset (dedicated header)
- **Usable exposed GPIOs:** `GP0..GP22` (23 pins) + `GP26..GP29` (4 pins) = **27 usable GPIOs**.
- **Proposed allocation (Candidate A — 8-bit muxed link):**
  - `GP0..GP7` (8): `PL_D[7:0]` bidirectional data/address/command bus
  - `GP8..GP11` (4): `PL_CMD[1:0]` (or `ALE` + `CMD`), `PL_RD_N`, `PL_WR_N`
  - `GP12` (1): `PL_RDY` (backpressure/completion from EPM240)
  - `GP13` (1): `CPLD_RST_N` (RP2040-controlled CPLD reset)
  - `GP21` (1): `CLK_50M` (`CLOCK_GPOUT0` → EPM240 GCLK)
  - **Total used:** 15 pins. **Reserve:** 12 pins (UART console, SPI/I2C peripherals, future `IRQ_N` / bus-grant).

### B. EPM240T100C5N (TQFP-100 Dev Board)
- **Package total:** 100 pins = 80 user I/O (including 4 `GCLK`: pins 12, 14, 62, 64 — verify exact pinout against MAX II datasheet before assignment) + 4 dedicated JTAG (`TMS`, `TDI`, `TCK`, `TDO`) + 16 power/ground (`VCCINT`, `VCCIO1`, `VCCIO2`, `GNDINT`, `GNDIO`).
- **Onboard oscillator:** 1 `GCLK` pin occupied on dev board → **79 usable I/O pins**.

| Subsystem | Signals | Pin Count |
|---|---|---:|
| Clock & Reset | `CLK_50M` (GCLK), `RST_N` | 2 |
| Local SRAM Address | `SA[16:0]` (shared by both TC551001PL-10) | 17 |
| Local SRAM Data | `SD[15:0]` (via 3.3 V↔5 V transceivers) | 16 |
| Local SRAM Control | `SRAM_OE_N`, `SRAM_WE_L_N`, `SRAM_WE_H_N`, `SRAM_CE_N`, `SRAM_DIR` | 5 |
| Processor Link (Cand. A) | `PL_D[7:0]`, `PL_CMD[1:0]`, `PL_RD_N`, `PL_WR_N`, `PL_RDY` | 13 |
| **Subtotal (Local Core)** | | **53** |
| **Remaining for Shared Bus + Reserve** | **79 − 53** | **26** |
| *Shared Bus (Unmuxed 24A + 16D + Ctrl)* | *24 + 16 + ≥8 ctrl/M-LVDS* | *≥48 (**OVERFLOW by ≥22 pins**)* |

> **FEASIBILITY FINDING:** `EPM240T100C5N` fits the local RP2040 + 256 KiB SRAM + mapper comfortably (53/79 pins), but **cannot** directly attach a non-multiplexed 24A/16D shared bus. External multiplexing/latches or a larger/second CPLD is required for the shared bus.

### C. Local SRAM (2× Toshiba `TC551001PL-10`, DIP-32)
- Per chip: 17 address (`A0..A16`), 8 data (`I/O1..I/O8`), 4 control (`/CE1`, `CE2`, `/OE`, `/WE`), 2 power (`VDD`, `GND`), 1 `NC` = 32 pins.
- `CE2` tied to `+5 V` (via pull-up), `/CE1` driven by `SRAM_CE_N` (or independent `/CE_L`, `/CE_H` if desired; using independent `/WE_L_N` and `/WE_H_N` with shared `/OE_N` and `/CE_N` guarantees byte writes never disturb the opposite lane).

---

## 4. EPM240 Resource Estimate (240 LEs Total)

> **Disclaimer:** This is an analytical pre-synthesis estimate, **not** a verified Quartus II fit. Actual LE usage and routing congestion must be verified in Quartus II 13.1.

| Functional Block | Est. Registers (FFs) | Est. Logic Elements (LEs) | Notes |
|---|---:|---:|---|
| Z80 Mapper State (8 × 5-bit pages) | 40 | 40 | Exact confirmed state bits |
| Mapper Read/Write & 8:1 Window Mux (5 bits) | 0 | 25–35 | 8:1 mux × 5 bits + write decode |
| Processor-Link Interface & Address/Data Latches | 36 | 45–60 | 16-bit LA, 16-bit write/read data, FSM |
| SRAM Timing Controller & Byte-Lane Logic | 10 | 20–30 | Wait-state counter, `/OE`, `/WE_L/H`, `DIR` |
| Synchronizers & Reset Conditioning | 8 | 10–15 | `RST_N`, `RD_N`/`WR_N` edge/handshake sync |
| Shared-Bus Glue (Muxed stub / Rev 1) | 16–24 | 30–50 | **Tight** — full arbitration + 24A/16D will exceed 240 LEs |
| **Total (Local Core Only)** | **~94** | **~140–180** | **58%–75% of 240 LEs (Feasible)** |
| **Total (With Shared-Bus Stub)** | **~110–118** | **~170–230** | **71%–96% of 240 LEs (High fit risk)** |

---

## 5. Voltage-Domain & Power Plan

| Rail | Source | Consumers | Notes |
|---|---|---|---|
| **+5.0 V** | Barrel jack input (protected w/ fuse + reverse-polarity diode) | 2× `TC551001PL-10` (`VDD = 4.5–5.5 V`), 3.3 V regulator input, 5 V side (`VCCB`) of `SD[15:0]` transceivers, YD-RP2040 `VSYS` (via Schottky diode to prevent USB back-feeding) | Primary bench rail |
| **+3.3 V** | Local buck or LDO regulator (≥500 mA) | EPM240 `VCCIO1`/`VCCIO2` (3.3 V), `SD[15:0]` transceivers `VCCA`, pull-ups | EPM240 dev board has onboard AMS1117-3.3 (check if powered from +5 V or external 3.3 V) |
| **+2.5 V** | *Deferred* (local LDO when shared-bus PHY is populated) | Shared-bus 2.5 V LVTTL transceivers | EPM240 Bank 2 (`VCCIO2`) could run at 2.5 V on a custom PCB, but on the dev board both banks are tied to 3.3 V |

### Key Compatibility Checks (Datasheet-Based)
- **RP2040:** 3.3 V I/O (`IOVDD = 3.3 V`). **NOT 5 V tolerant** (`Abs Max = IOVDD + 0.5 V`). Interfaces only with 3.3 V EPM240 pins.
- **EPM240T100C5N:** `VCCIO = 3.3 V`. **NOT natively 5 V tolerant** without external clamping/series resistors.
- **TC551001PL-10:** `VDD = 5.0 V ± 10%`. Inputs are TTL-compatible (`VIH_min = 2.2 V`, `VIL_max = 0.8 V`), so EPM240 3.3 V outputs (`VOH_min ≥ 2.4 V`, typical `3.2 V`) safely drive `SA[16:0]` and control pins directly. Outputs (`I/O1..I/O8`) swing up to `VDD = 5.0 V`, so **2× 8-bit dual-supply bidirectional transceivers** (e.g., `SN74LVC4245A` or `SN74AXC8T245` / `74LVCH16245A` — verify 5 V tolerance on B-side) are required on `SD[15:0]` with explicit `DIR` and `/OE` control from the EPM240.
- **Power-off / Sequencing:** Use transceivers with `Ioff` partial-power-down support (`SN74LVC4245A` / `SN74AXC8T245`) so unpowered domains are not back-powered.

---

## 6. Candidate Processor-Link Protocols

| Candidate | Width / Pins | Protocol & Framing | Est. Z80 Byte R/W Time | Pros / Cons |
|---|---:|---|---|---|
| **A (Recommended): 8-bit Muxed Parallel** | 8 data + 5 ctrl = **13 pins** | `CMD[1:0]` selects: `ADDR_LO`, `ADDR_HI`, `DATA_BYTE`, `MAP_REG`. `RD_N`/`WR_N` strobes; `PL_RDY` provides backpressure. Auto-increment optional. | ~300–450 ns/byte (~2.2–3.3 MB/s; fast enough for >4 MHz emulated Z80) | Clean RP2040 PIO implementation, low LE count, easy to debug with logic analyzer |
| **B: 4-bit Nibble / QSPI-like** | 4 data + 4 ctrl = **8 pins** | 4 nibbles for 16-bit addr + 2 nibbles for data; clocked by RP2040 PIO | ~500–800 ns/byte | Saves 5 pins on EPM240, but higher LE count (shift/unpack FSM) and higher latency |
| **C: 16-bit Muxed Parallel** | 16 data + 5 ctrl = **21 pins** | Single-cycle 16-bit address phase + 8/16-bit data phase | ~220–320 ns/byte | Fastest, but consumes 21 RP2040 GPIOs (tight) and 21 EPM240 pins (worsens shared-bus deficit) |

**Reset & Safety:** On `RST_N` low, EPM240 deasserts `SRAM_WE_L_N`, `SRAM_WE_H_N`, `SRAM_OE_N`, `SRAM_CE_N` (all high), sets transceivers to safe direction/Hi-Z, and clears any in-flight link transaction so partial/aborted RP2040 transfers cannot cause spurious SRAM writes.

---

## 7. Preliminary Read/Write Timing Budget (50 MHz / 20 ns Nominal)

> **Note:** Calculated from `TC551001PL-10` datasheet limits and typical `EPM240-C5` / `SN74LVC4245A` delays. **Not post-fit TimeQuest results.**

### Clock Assumptions
- RP2040 `clk_sys = 100 MHz` or `150 MHz` → integer divide by 2 or 3 → `CLK_50M = 50.0 MHz` (`T_clk = 20.0 ns` nominal; ±1% crystal/jitter margin → `T_clk_min = 19.8 ns`).

### Read Path (`TC551001PL-10` `tACC = 100 ns max`, `tOE = 50 ns max`, `tOD = 35 ns max`)
- EPM240 address/control `tCO`: ~7.5 ns (estimate)
- `TC551001PL-10` `tACC`: 100.0 ns max
- Level transceiver (`SN74LVC4245A` B→A `tPD`): ~6.5 ns max
- EPM240 input setup `tSU`: ~4.0 ns (estimate)
- **Total minimum read path:** `7.5 + 100.0 + 6.5 + 4.0 = 118.0 ns`
- **Cycle count comparison:**
  - 5 cycles (100 ns): **FAILS** (violates `tACC` alone)
  - 6 cycles (120 ns nominal / 118.8 ns min): **0.8 ns margin — TOO TIGHT** (no board/routing/skew margin)
  - **7 cycles (140 ns nominal / 138.6 ns min): ~20.6 ns margin — RECOMMENDED STUDY BASELINE**
  - Plus **2 turnaround cycles (40 ns)** after `/OE` deassertion before driving `SD[15:0]` for a subsequent write (`tOD = 35 ns max` + transceiver turn-off).

### Write Path (`tWC = 100 ns min`, `tWP = 60 ns min`, `tAW = 70 ns min`, `tAS = 0 ns`, `tWR = 0 ns`)
- 1 cycle address/data setup (20 ns) + 4 cycles `/WE` low (80 ns, exceeds `tWP = 60 ns` with 20 ns margin) + 1 cycle recovery/hold (20 ns) = **6 cycles (120 ns)** total (`≥ tWC = 100 ns`, `tAW = 100 ns ≥ 70 ns`).

### Key Risk List
1. **EPM240 pin deficit for shared bus** (53 local pins + ≥48 unmuxed shared-bus pins > 79 usable pins).
2. **EPM240 240-LE capacity** if full shared-bus arbitration/bridge is added alongside the local core.
3. **5 V SRAM → 3.3 V CPLD overvoltage** if `SD[15:0]` is ever connected without level shifters.
4. **RP2040 50 MHz clock jitter** if generated with a fractional divider (`125 MHz / 2.5`) instead of an integer divider (`100` or `150 MHz`), or **bus contention** if wired to the same `GCLK` pin as the EPM240 dev board's onboard 50 MHz oscillator.
5. **USB vs. +5 V barrel jack back-feeding** on YD-RP2040 `VSYS` if not diode-isolated.
