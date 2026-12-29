## December 29 — W1–W3 local follow-up (`ASR-TX-001`, IRQ4 exclusion, 6× `lprip` PTY chains, queue-wait stats & CPU UBSan)

Closed locally testable W1–W3 review follow-up items on `b_cosci_w1_local` (local commits `4399862` → `d8074db` → `ab0b2ce` → `2d10376` + docs, unpushed): repaired `ASR-TX-001` in `simasr733_candidate.h` (nonblocking single-slot TX ownership/drain/fault/reset lifecycle + `test_asr733_tx_lifecycle.c` `185/0` injected I/O & real POSIX PTY), enforced host IRQ 4 exclusion on `PRINTER`/`ASR733`, exercised 6 simultaneous live `S300D` `LP01..LP06 → real PTY → lprip serve/lpnative` (`07ad0eb`) chains (`max_concurrent_growing=6`, raw SHA-256 exact match, `LP03` pause/disconnect peer isolation; upstream `lpnative.c:273` `S_ISREG` bridge explicitly noted), implemented measurable `uint32` saturating episode-vs-poll queue-wait counters (`ti990_mux.{h,c}`, `tms99000_mon.c`, `ti990_mux_io.py`, `ti990_usb_mirror.py`, `ti990_mux_session.py`), resolved pre-existing `src/tms99000.c` `JMP`/`DIVS` UBSan negative left-shifts (full-native selftest & `test_w3_target_lp_irq14` pass strict unscoped ASan/UBSan), rebuilt RP2040 firmware (`193,444` B SRAM `+200` B, `119,276` B Flash `+456` B vs. pre-follow-up W3, `0` warnings), and captured the reproducible `rp2040_sim` `boot rom` DS300 `DS10_CMD_READ_UNFMT` (`W7=E100`) trace vs. `sim990`. Physical RP2040 flashing, pristine 815-cyl Alpha REGEN (post-2027-01-05), and W04 ASR approval remain explicitly deferred.

## December 29 — W3 disposable two-ASR733 REGEN (`S300A`), opt-in ASR733 PTY bridge & live `Virtual_ASR733` exercise (`w3-asr733-handback-20261229`)

Extended the W3 disposable 803-cyl dry-run with a two-ASR733 DX10 REGEN (`S300A`: `ST05`/`CS01`/`CS02` @ `>02C0` IRQ 6 and `ST06`/`CS03`/`CS04` @ `>02E0` IRQ 6 via `GEN990` `TABL6/PCM` `TB 15` probes `>02DE`/`>02FE`; IRQ 4 unused; experimental assignments pending W04 approval), an opt-in `-DSIM990_ASR733_CANDIDATE` bidirectional raw PTY/TTY CRU adapter (`software/ti990_os/sim990/simasr733_candidate.h`, default & `SIM990_LP01_CANDIDATE` ABIs unchanged), and a 5-test live dual-`Virtual_ASR733` + `ipsumlorem.txt` exercise (`tools/w3_exercise_asr733_s300a.py`) verifying `ST05`/`ST06` thermal printing, `CS02`/`CS04` RDC/ADC cassette recording, `CS01 -> LP01` playback, simultaneous shared-IRQ6 `CS01 -> CS04` tape-to-tape copy, and `CS03 -> LP03` round-trip (`exact_word_match=True`, `0` regressions across all W1/W2/W3 Normal & ASan/UBSan suites). Complete W2+W3+ASR733 Co-scientist handback and `S300A` disposable `.dsk.gz` archived in <https://drive.google.com/drive/folders/151H5jvnIjEqBZLitJ-SXldAODQo4aeYy?usp=sharing>.

## December 29 — W3 six-LP shared-IRQ14 primitives, `PF` evidence & 815-cyl replay kit (`w3-shared-irq14-dryrun-20261229`)

[W3-SHARED-IRQ14.md](W3-SHARED-IRQ14.md) and [W3-REPLAY-815-PROMPT.md](W3-REPLAY-815-PROMPT.md) document the W3 shared-IRQ14 milestone (`w3-shared-irq14-dryrun-20261229`) on `b_cosci_w1_local`: TI `GEN990` confirmed `PCM`/`TABLE` probes CRU bit 15 (`base + >001E`, `TB 0`) per printer; host (`SIM990_LP01_CANDIDATE`) and RP2040 target (`ti990_mux.c`) implement non-destructive enable-gated `TB 15`, `SBO 14`/`SBZ 14`, and `IRQ4` exclusion (`+0` B ARM SRAM, `+472` B Flash, `0` ARM warnings). New W3 host (`1,096` checks) and target (`1,068` checks) suites plus retained W1/W2/multi-LP suites pass, and `tools/w3_replay_s300d_regen.py` ran a full native `XGEN` → `ALGS` → `PGS` → `IGS` → `S300D` reboot dry-run on a disposable copy of `system(2).dsk`, printing cleanly across all six `LP01..LP06` (including concurrent `ST01→LP02` + `ST02→LP05` and `273,207` B of native `PF` `D$LIST`/`LINKMAP`/`PATCHFIL`/`ALGSLIST`/`PGSLIST` evidence on shared IRQ 14). The regenerated 803-cyl reference `.dsk` archive folder is recorded at <https://drive.google.com/drive/folders/151H5jvnIjEqBZLitJ-SXldAODQo4aeYy?usp=sharing>. Final 815-cylinder REGEN (post-2027-01-05) and 6× live `lprip` PTY validation remain pending before pristine promotion.

## December 29 — W2 local milestone accepted (`w2-accepted-milestone-20261229`, ready for W3)

Local W2 completion on `b_cosci_w1_local` (import commit `057c36da` → verified W2 `HEAD:TMS99000` tree `1b6fffbbf3e5c0a3b216947dd76f75fae16fb9f2` + this acceptance commit) verified all 7 W2 and retained offline regression matrices (normal and ASan/UBSan, `0` failures, `0` warnings), produced a fresh out-of-tree ARM build (`vcc-gnd_yd-rp2040_16m`, Pico SDK `2.3.1`, ARM GCC `12.2.1`, `0` warnings: static main SRAM **`193,244 / 262,144` B = `73.72%`**, ARM `sizeof(mux)` = `13,152` B, heap ceiling **`68,900` B**, Flash span **`118,348` B = `11.29%`**, UF2 `a5fc644a...`), and validated the unmodified W2 `.uf2`/`.elf` in `rp2040_sim` with `ti990_mux.py --channels 48 --ti911` (`Stack cur=744 / HWM=1596 / 4096 B`, `Heap live=1044 / arena=3364 / ceiling=68900 B`, `MUX : 48 endpoints`). Operator Frederico Carlos Wilhelms formally accepted W2 acknowledging temporary substitution of physical RP2040 hardware by `rp2040_sim` (physical flashing/CDC capture remains deferred). Status: **`W2_ACCEPTED_READY_FOR_W3`**. See [W2-MUX48.md](W2-MUX48.md), [NOTES.md](NOTES.md), and [CHANGELOG.md](CHANGELOG.md).

## December 28 — W2 mux48 software complete; ARM/hardware gate open

[W2-MUX48.md](W2-MUX48.md) is the current implementation and validation record. The accepted W1 follow-up is integrated with an exact matching source tree. Both mux ends now support endpoints **0..47** (`GS _` selects47), while the CLI defaults to ten legacy PTYs. Spare endpoints are raw/unbound capacity, not new guest UARTs. Invalid selectors quarantine payload; only endpoint0 supplies monitor commands. Exclusive ownership, bounded queues, partial-write handling and reconnect boundaries are tested; finite shared-stream backpressure/isolation limits are explicit.

Independent cloud checks: **626859 C checks,5 actual-monitor assertions,21 Python/C/real-PTY tests**, plus retained W1/USB/inspector/sim911/LP/dual-controller regressions, pass normally and in the documented scoped sanitizer matrix. The known full-native CPU UBSan finding remains separate; retained vendor compiler warnings are disclosed. **No W2 ARM build, physical CDC/HWM acceptance, W3 REGEN, deployment, flashing or push occurred.** Heap diagnostics now distinguish live/arena/ceiling instead of presenting arena as peak live heap. W1 acceptance/waiver is historical, not a W2 hardware pass. Direction: Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote Linux. Dated entries below retain their historical stage boundaries.

## December 28 — W1 local milestone accepted (`w1-accepted-milestone-20261228`, ready for W2)

Local W1 completion on `b_cosci_w1_local` (commits `d357a39` → `574b899` → `de4f618` + this milestone docs commit) extends the cloud host SIM48 baseline with:

- **Target 48-slot Flash-`const` device registry** (`include/ti990_devtab.h`, `src/ti990_devtab.c`: `TI990_MAX_DEVICES = 48`, immutable identity tuples in Flash XIP `.rodata` `0` B SRAM, `8` B/slot runtime SRAM = `388` B total).
- **RP2040 SRAM/XIP & stack budget:** `TI990_PHYS_RAM_SIZE = 160 KB` (`64 KB` pinned + `96 KB` `16×3`-way LRU pager cache), opt-in `TI990_PAGER_DEBUG_CRC`, lazy heap DS10 XIP cache, heap-backed `exfat`/`sd`/boot 512 B buffers, and `ti990_memstat` (`SCRATCH_Y` stack sentinel + heap HWM probe + monitor `mem` command). Static main SRAM dropped **`42,912` B** (`232,300` → **`189,388` / `262,144` B = `72.25%`**, **`70,708` B** unassigned); firmware Flash span `116,572` B (`11.1%` of 1 MB code window below `0x10100000`).
- **13 defects identified & resolved:** Target `IRQ-BUG-1..5` + `IRQ-BUG-3b` (shared IRQ8/10/14 level recomputation, reset phantom-IRQ cleanup, V911 burst FIFO buffering & premature mid-`STCR` pop fix, typed `ti990_lp_t[6]` per-LP state & reset/re-enable) and host `V911-BUG-1..7` (`sim911` per-slot mutex sync, joined `v911stop()` teardown on active replacement/shutdown, `SO_REUSEADDR`/FD-leak fix, cursor clamp, disconnect-safe escape parser).
- **Verification & operator gate:** All **12** host & target suites pass (`0` failures, `0` warnings), including `test_w1_target_capacity` (153/153 Normal + ASan/UBSan) and `test_sim911_lifecycle` (16/16 Normal + ASan/UBSan + ThreadSanitizer). Pre-existing `src/tms99000.c:532` sanitizer shift remains documented separately. Operator Frederico Carlos Wilhelms explicitly waived on-hardware stack/heap HWM capture for W1 (*"6 - i'm explicitly waiving stack/heap HWM capture for W1"*), closing W1 acceptance for W2 (`mux48`) continuity. No deployment, flashing, push, or W2 implementation has occurred. See [W1-CAPACITY.md](W1-CAPACITY.md), [NOTES.md](NOTES.md), and [CHANGELOG.md](CHANGELOG.md).

## December 28 — W1 SIM48 cloud implementation

See [W1-CAPACITY.md](W1-CAPACITY.md) for the GitHub-synchronized host capacity/LP lifecycle implementation, final-slot and real-monitor regressions, retained native/USB checks, and explicit RP2040 boundary. Host capacity is 48 total slots including CI/CO; this is **not** 48 mux endpoints or RP2040 acceptance. Full W1 remains open; W2/W3 have not started. Original credits/licensing below remain unchanged. Prepared with Academia Co-scientist / Academia.edu, GPT-6.1 Sol.

## December 13 candidate: dual TILINE / eight DS300 disks

See [DUAL-TILINE.md](DUAL-TILINE.md) for the two-controller source changes, local unit/file mapping, tests, and deployment gates. This is an offline-tested candidate, not a built/booted consolidated VCON disk set. The RP2040 target build is pending; existing CPU sanitizer findings are explicitly documented. Work prepared with Academia Co-scientist / Academia.edu, GPT-6.1 Sol, in a remote Linux host sandbox; original credits and licensing below remain unchanged.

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
See [the simulator’s third-party notices](software/ti990_os/sim990/THIRD-PARTY-NOTICES.md)
for source identities, reference license texts, scope limitations and permission
status.

Dave Pitts: https://www.cozx.com/dpitts/ti990.html
Hercules: https://sdl-hercules-390.github.io/

# myTI990 — RP2040 emulator and workstation tools

**Status: alpha; context consolidated December 12, 2026.** myTI990 is the TI-990-oriented implementation within [CpuBoard](https://github.com/fredcwbr/CpuBoard). Its purpose is practical use of the historical environment, not a claim of cycle accuracy, complete instruction coverage, or certified TI-990/10A equivalence.

This is the canonical README for the **`TMS99000/` project directory**, not a replacement for the surrounding CpuBoard repository's top-level README. Use [NOTES.md](NOTES.md) for development decisions and evidence limits, and [CHANGELOG.md](CHANGELOG.md) for the consolidated history. Older task-specific READMEs and changelogs are superseded as current context; unique source/evidence reports need not be deleted.

## Current operating milestone

### LP01 End-of-Print Driver Modification (`lp01-framed-eoj/1`, Option A)

The guest-side LP01 end-of-print handling work (`LP01 driver end-of-print handling/native-eoj`) is now included in this project at [software/ti990_os/sim990/lp01-native-eoj/](software/ti990_os/sim990/lp01-native-eoj/).

- **Scope:** Operation-aware, 7-bit clean DLE-escaped native framing (`lp01-framed-eoj/1`) implemented across the active DX10 `D300C` LPDSR overlay (`CB == >09F6`) and `OQ$COPY` print worker (`option_a.py`, `test_option_a.py`).
- **Behavior:** Default-off (`ENABLE = 0` is byte-for-byte identical to legacy DX10). When enabled, ordinary `Write ASCII >0B` / `Write Binary >0C` data is DLE-stuffed (`>10` → `>10 >10`), `OPEN >00` emits `DLE 'O' CR CR`, `Write EOF >0D` (triggered on live DX10 BS SEQ EOF `>0030` at `>0B04` or device EOF) emits `DLE 'E'`, and `CLOSE >01` emits `DLE 'C' CR CR DLE 'Z'`.
- **Host companion:** Consumed by [**`lprip`**](https://github.com/fredcwbr/lprip) (`--native-mode framed-eoj`), which defers automatic report publication until the `EOJ + CLOSE` envelope completes, preserves literal `6×FF` / `DLE` in data with zero false cuts, and renders IBM 1403 PDFs via `cvtpdf.sh` + `prt1403`. Verified live on DX10 `D300` across 4 concurrent VDT911 sessions (`ST01`–`ST04`).

The user supplied a successful corrective RP2040 build and subsequently reported reliable VDT operation and resumed REGEN. That is an operating milestone, **not guaranteed regression validation**. Complete COBOL, BASIC, and FORTRAN Hello World sessions, TTY readiness, DOCS execution, and complete regenerated-system installation are not established by this record.

A separate XMA/ALGS background-dispatch investigation remains unresolved. **Do not reset, reflash, or remove the SD merely to consolidate documentation or commit source.**

Production removal of temporary CRU tracing is prepared and host-tested in a separate delivery project. Its application to the current workstation checkout, new target build, and main-development integration have not been verified here. Documentation consolidation alone does not remove instrumentation from the running firmware.

## Implementation scope

- C instruction interpreter with memory-backed workspace registers (`PC`, `WP`, `ST`, and sixteen workspace registers), guest big-endian word access, and callback-based memory and CRU I/O.
- Source paths for dual-operand word/byte moves, arithmetic, compares and logical operations; the four addressing modes; branches, shifts and immediates; single-operand/workspace operations; `COC`, `CZC`, `XOR`, `XOP`, and unsigned `MPY`/`DIV`.
- TMS99000-related extension paths named in the original project overview: signed `MPYS`/`DIVS`, `BLSK`, `BIND`, `LST`, `LWP`, `LDS`/`LDD`, supervisor/user privilege handling, and MID trapping. These are implementation-scope descriptions, not exhaustive test results. Source names such as TMS99105A, TMS99110A, and TI-990/10A do not make the processors interchangeable.
- CRU operations `SBO`, `SBZ`, `TB`, `LDCR`, and `STCR`; a TMS9902-inspired UART; memory mapping; DS10-oriented disk emulation; RTC services; and RP2040 storage integration.
- A resident 160 KiB guest-memory buffer in the current RP2040 W1 platform (`64 KiB` pinned + `96 KiB` `16×3`-way LRU cache for optional SD-backed paging; reduced from 192 KiB to reclaim 32 KiB SRAM). Static map totals are snapshot-specific; runtime stack/heap HWM is instrumented via `ti990_memstat` (`mem` command) for future hardware boot capture.
- The original monitor provides register/workspace inspection, examine/deposit, stepping, run/reset, and other platform controls. Architectural traps and this monitor/panel route are **not** disposable tracing instrumentation.

The original README's “clean-room” and “full ISA” claims are not retained as verified findings. Its zero-allocation description concerned the C softCPU; it must not be generalized to the C/Python/recorder system, and no new allocation audit was performed for this consolidation. See the provenance and attribution discussion in [NOTES.md](NOTES.md).

## Build and test

Run these commands from the actual `TMS99000/` directory. Host testing and RP2040 firmware building are different operations.

### Native host

```bash
make -B test
./tms99000_test --mon
```

The retained Makefile uses C99 and warnings as errors. Its self-tests are selected synthetic checks, not a DOCS run or hardware certification.

### RP2040 / Pico SDK

With the Pico SDK and ARM toolchain configured:

```bash
# Configure only if this build directory is not already configured.
cmake -S . -B build
cmake --build build --target tms99000_rp2040 -j4
arm-none-eabi-size build/tms99000_rp2040.elf
```

The inspected CMake project selects C11 and produces the target ELF and UF2 under `build/`. A successful build does not establish runtime SRAM margin. Building does not require flashing; deployment restarts the emulator and must respect the live guest/storage state.

### Host mux regression tests

For the checkout containing the passive-recorder and inspector updates:

```bash
python3 -m unittest discover -s tests -p 'test*.py' -v
```

The recorded combined suite has 30 Python host tests: the original 24 recorder/PTY tests plus six inspector tests. This is historical validation of identified updates, not a fresh run against an unseen current HEAD. Firmware corrective/cleanup test counts are separate; see [CHANGELOG.md](CHANGELOG.md).

## Workstation routing and optional USB recording

The mux is the **single owner** of the RP2040 USB connection. Terminal and panel clients use its per-channel PTYs. Reuse already-running processes rather than creating competing readers.

```bash
python3 tools/ti990_mux.py --port /dev/ttyACM0 --channels 10 --gui
python3 tools/ti990_term.py --port /tmp/ti990_tty1
python3 tools/ti990_panel.py --port /tmp/ti990_tty0 --lp-port /tmp/ti990_tty9
```

These represent separate processes/terminals, not commands to start twice over an existing session. The terminal is the TI terminal client/emulator; the panel controls/interfaces the TI-990/10A machine. `tmux` can arrange clients but does not replace the USB demultiplexer.

To start a new mux with passive recording deliberately enabled, use this **instead of** the first command above:

```bash
python3 tools/ti990_mux.py --port /dev/ttyACM0 --channels 10 --gui \
    --mirror --mirror-dir "$HOME/myti990-usb-mirror"
```

Recording is opt-in. It observes USB RX and host-OS-accepted TX as binary-safe JSONL with offsets, timestamps, event ordering, rotated segments, and integrity manifests. GUI **Flush & rotate**, or `SIGUSR1` for the headless recorder, requests rotation without sending guest commands or resetting USB. Host write acceptance is not firmware acknowledgment or guest success. Loss/error conditions are reported rather than silently treated as complete sessions.

The inspector now receives GUI screen traffic independently of `--ti911`. **Do not add `--ti911` merely to activate the inspector.** Translation-off PTY bytes remain unchanged. Headless raw mode, explicit translation, panel passthrough, and recorder accounting retain their separate behavior. A newly started inspector needs fresh screen traffic; it does not replay prior captures.

## Corrected VDT behavior

The firmware correction separates character loading, display readback, display strobing, and cursor movement:

- LDCR loads the output latch; it does not immediately write or advance.
- STCR reads the old addressed display cell without moving the cursor or destroying the output latch.
- Either value written to bit 8 strobes the latch without advancing.
- In data mode, set bit 10 decrements; reset bit 10 increments.
- The cursor addresses **2048 logical cells**; only **1920** are visible. Hidden cells retain data without invalid ANSI positions. Decrementing 1920 reaches visible cell 1919.
- Visible strobes explicitly position the ANSI host before the glyph to avoid stale cursor-cache and delayed-autowrap assumptions.

The chosen wrap is modulo 2048; it is not blind duplication of the Dave Pitts reference's extra sentinel/guard storage. Full TI-911 conformance is not claimed.

## Attribution, references, and AI assistance

Credit **Dave Pitts** for the TI-990 emulator/reference work, including bundled `sim990/sim911.c` and `sim990/simdef.h`, and retain other contributors' authorship, notices, and licenses. Original TI references are identified by the project's reference inventory, where present (`refs/SOURCES.md`); a reference link or source comparison alone is not a conformance result. A source/patch attribution and redistribution review remains necessary before a broader release.

Prepared with **Academia Co-scientist / Academia.edu**, model **GPT-6.1 Sol**. The remote headless **Linux x86_64** sandbox used **Python 3.14.4**, **GCC/cc 15.2.0**, and **Git 2.53.0** for recorded host work. The user controlled the separate workstation, target builds, flashing, and live operation. This consolidation changes documentation only; no new runtime tests or target build were performed for it. AI assistance implies neither endorsement nor hardware certification.
