# myTI990 — development notes and context-merge record

Consolidated December 12, 2026. These notes accompany the canonical `README.md`, `CHANGELOG.md`, and one current `COMMIT_MESSAGE.txt`. They are intended for the actual **`TMS99000/` directory**. No workstation Git operation, runtime-source merge, or deployment is performed by supplying them.

## December 29 addition — W1–W3 follow-up: `ASR-TX-001`, IRQ4 exclusion, 6× `lprip` PTY chains, queue-wait stats, CPU UBSan & `sim2040` DS300 trace

- **Local commit trail (unpushed beyond `69bfa2b`):** `4399862` (`ASR-TX-001` nonblocking TX ownership/fault/reset lifecycle + host IRQ 4 exclusion on `PRINTER`/`ASR733`), `d8074db` (firmware/host queue-wait episode vs. poll counters + channel-0 `mem` & host `state()` diagnostics), `ab0b2ce` + `2d10376` (isolated `src/tms99000.c` `JMP` line 532 & `DIVS` line 822 UBSan negative-shift fixes; full-native selftest and `test_w3_target_lp_irq14` now pass strict unscoped ASan/UBSan).
- **6× simultaneous `guest LP → real PTY → lprip` (`07ad0eb`) chains:** All 6 `S300D` printers streamed concurrently (`max_concurrent_growing=6`) across 6 real POSIX PTYs and 6 distinct `lprip serve`/`lpnative` instances (`--native-mode plain`, 6 distinct `0700` roots), matching raw PTY SHA-256 byte-for-byte against `lprip` native archives (`135,735`..`1,621` B) with 6 `.READY` sealed reports plus `LP03` `SIGSTOP`/`SIGCONT` and PTY disconnect isolation. Upstream `lpnative.c:273` enforces `S_ISREG` (regular-file tailing), so a lossless PTY-master capture bridge was used and documented explicitly.
- **ARM budget & `rp2040_sim` (`sim2040`) comparison:** Rebuilt `vcc-gnd_yd-rp2040_16m` (`0` warnings): SRAM `193,444` B (`+200` B from `rx_wait_polls[48]` + global HOL counters), ARM `sizeof(mux)` `13,352` B (`+200` B), heap ceiling `68,700` B (`-200` B), Flash `119,276` B (`+456` B vs. pre-follow-up W3 `118,820` B; `+928` B vs. W2 `118,348` B). Verified `mem` (`RXQ` line, `Stack HWM=1,688/4,096` B) in `rp2040_sim` and captured `boot rom` TPCS dump (`F800: 0000 0400 0000 0000 0006 0200 0800 E100`, `PC=FFB2`) confirming `ti990_ds10.c:183` rejects `DS10_CMD_READ_UNFMT` (`cmd=4, len=6`) where `simdsk.c:677-717` returns the 3-word sector header.

## December 29 addition — W3 disposable two-ASR733 REGEN (`S300A`), opt-in `sim990` ASR733 PTY bridge & live `Virtual_ASR733` exercise

- **Disposable `S300A` REGEN (two ASR 733s on experimental IRQ 6):** Built `S300A` on a disposable copy of `SYS300-S300D-803cyl-regen.dsk` with `ST05`/`CS01`/`CS02` @ `>02C0` IRQ 6 (`TABL6` probe `>02DE`) and `ST06`/`CS03`/`CS04` @ `>02E0` IRQ 6 (`TABL6` probe `>02FE`), leaving IRQ 4 unused and original `system(2).dsk` untouched. Verified `S300A` boot, `LTS`, and all 5 native `PF` printouts (`D$LIST`, `LINKMAP`, `PATCHFIL`, `ALGSLIST`, `PGSLIST`). Experimental CRU/IRQ assignments remain labeled pending formal W04 approval.
- **Opt-in `sim990` ASR 733 PTY adapter (`-DSIM990_ASR733_CANDIDATE`):** Added `software/ti990_os/sim990/simasr733_candidate.h` + guarded `simdef.h`/`simio.c` hooks (`a a1..a99 <cru> <irq> <pty>`), verified against live DX10 `DSR733` (`ASRHAN`/`CASHAN`/`KBI733`): `SBO 12` acknowledges RX latch without discarding `rx_byte` before `STCR 7`; `LDCR 7` + `SBO/SBZ 7` parity + `SBO 11` transmits raw 8-bit bytes including `DLE`/`DC1..DC4`; `TB 15` serves `TABL6/PCM` shared IRQ 6. Default and `SIM990_LP01_CANDIDATE`-only builds/ABIs are unchanged.
- **Live `Virtual_ASR733` + `ipsumlorem.txt` findings & 5/5 PASS:** Exercised two live `Virtual_ASR733` instances (`tools/w3_exercise_asr733_s300a.py`) across `ST05`/`ST06` thermal printing (`1,623` B each, `0` crosstalk), `CS02`/`CS04` cassette recording (`42` blocks / `1,658` B each), `CS01 -> LP01` playback of `ipsumlorem.txt` (`132/132` blocks, `9,458` B, exact word match), simultaneous dual-ASR `CS01 -> CS04` tape-to-tape copy over shared IRQ 6 (`131` blocks / `9,207` B, exact word match), and `CS03 -> LP03` round-trip (`131/131` blocks, `9,458` B, exact word match). Recorded real-world TI `DSR733` wire behavior for `Virtual_ASR733`: DX10 inserts three `0x00` NUL timing-fill bytes between `DLE` and its command byte (and after every character for 30 cps pacing), and expects `CR`/`CRLF` line termination + `DC3` (`0x13`) EOF on line-format cassette playback.

## December 29 addition — W3 six-LP shared-IRQ14 primitives & disposable `S300D` REGEN dry-run

- **Authoritative CRU pending-source proof:** Running TI's own `GEN990` (`XGEN`) on a disposable copy of `system(2).dsk` with `LP01..LP06` (`>0180`, `>0220..>02A0`) on IRQ 14 confirmed `GEN990` generates `DATA WSPE,PCM` + `TABLE` entries probing `base + >001E` (**CRU bit 15**, `TB 0 / JNE PCM30`), with distinct `PDLP01..PDLP06` / `MPLP01..MPLP06` contexts.
- **Implemented primitives:** Added effective `PRINTER` CRU window bit resolution + non-destructive enable-gated `TB 15` pending probe in `simlp01_candidate.h`/`simio.c` (opt-in `SIM990_LP01_CANDIDATE` only) and matching `TB 15`/`SBO 14`/`SBZ 14`/`irq_en`-gated IRQ refresh + `IRQ4` rejection in `src/ti990_mux.c`.
- **Verification:** `test_w3_lp_shared_irq14.c` (1,096 checks, 0 failures Normal + ASan/UBSan), `test_w3_target_lp_irq14.c` (1,068 checks, 0 failures Normal + scoped ASan/UBSan), retained W1/W2/multi-LP suites PASS; fresh ARM build `0` warnings, `+0` B SRAM (`193,244` B), `+472` B Flash (`118,820` B), UF2 `b6c9ecd7...`.
- **Live `S300D` REGEN dry-run (disposable 803-cyl `system(2).dsk`, original untouched):** Complete `XGEN` → `ALGS` → `PGS` (`SYSTEM S300D BOOTABLE`) → `IGS` → reboot into `S300D` → all six `LP01..LP06` printed `279` B `SVS` unassisted + concurrent `ST01→LP02` and `ST02→LP05` `LTS` (`1,621` B each, bit-identical SHA-256) + native DX10 `PF` captured `D$LIST` (`LP01`, `135,735` B, `NO ERRORS, NO WARNINGS`), `LINKMAP` (`LP03`, `25,431` B), `PATCHFIL` (`LP04`, `38,598` B), `ALGSLIST` (`LP05`, `4,055` B), and `PGSLIST` (`LP06`, `69,388` B) over shared IRQ 14. Saved regenerated 803-cyl reference `.dsk` (`c94200df...`) / `.dsk.gz` (`506cf01f...`) for Drive folder `https://drive.google.com/drive/folders/151H5jvnIjEqBZLitJ-SXldAODQo4aeYy?usp=sharing`, added reusable `tools/w3_replay_s300d_regen.py` and `W3-REPLAY-815-PROMPT.md`, and tagged `w3-shared-irq14-dryrun-20261229`. Operational notes for the post-2027-01-05 815-cyl `.dsk` REGEN and remaining 6× `lprip` PTY gate are recorded in [W3-SHARED-IRQ14.md](W3-SHARED-IRQ14.md).

## December 29 addition — W2 local completion, ARM budget, `rp2040_sim` validation, and operator acceptance

- **Import & exact continuity:** Applied `TMS99000-W2-FROM-ACCEPTED-W1.patch` once onto `b_cosci_w1_local` (`c160bbc`, `HEAD:TMS99000` = `5264656e...`) as local commit `057c36da`, verified exact W2 `HEAD:TMS99000` tree `1b6fffbbf3e5c0a3b216947dd76f75fae16fb9f2`.
- **Offline regression & ARM target budget:** All 7 W2 and retained suites (normal + ASan/UBSan) passed with `0` failures and `0` warnings. Fresh out-of-tree ARM build (`vcc-gnd_yd-rp2040_16m`, Pico SDK `2.3.1`, ARM GCC `12.2.1`, `0` warnings): static main SRAM **`193,244 / 262,144` B (`73.72%`)** (ARM `sizeof(mux)` = `13,152` B), heap ceiling **`68,900` B** (`66,852` B unassigned above `2,048` B min `.heap`), Flash span **`118,348 / 1,048,576` B (`11.29%`)**, UF2 `a5fc644a...`.
- **Emulator validation (`rp2040_sim`):** Verified unmodified W2 `.uf2`/`.elf` with `ti990_mux.py --channels 48 --ti911` and 2 GiB sparse exFAT SD image (`RAM1M.BIN`, `RAM512K.BIN`, `DS10_0.DSK` from `system(2).dsk`): `RAM1M.BIN` 960 KB pager RW `PASS`, 48-PTY provisioning & cleanup, endpoint-0 panel authority, CRU UART `demo`, `Ctrl-C` break, and actual `PICO_ON_DEVICE` `mem` (`Stack cur=744 / HWM=1596 / 4096 B`, `Heap live=1044 / arena=3364 / ceiling=68900 B`, `MUX : 48 endpoints`). Recorded pre-existing DS300 `boot rom` `DS10_CMD_READ_UNFMT` (`0x0100`) boundary in unchanged `src/ti990_ds10.c:183` without modifying W2 source.
- **Operator acceptance:** Frederico Carlos Wilhelms formally accepted W2 (*"1 - I do accept W2 local compliance report, acknowleging the temporary substitution of a real RP2040 by the sim2040"*), deferring physical hardware flashing/CDC capture until hardware arrives. Status advances to **`W2_ACCEPTED_READY_FOR_W3`**. Local execution: Google Antigravity (Gemini), Debian Linux x86-64.

## December 28 addition — W2 mux48 cloud closeout

The accepted W1 local follow-up is imported as cloud commits `0da194b`, `95d97c5`, `65a6b66`; its exact TMS subtree matches local `c160bbc` (`5264656ef48e80b1fd0a964fb2a833e7ab205c89`). No checkout duplication, branch switch or history rewrite occurred. [W2-MUX48.md](W2-MUX48.md) records the incremental implementation, complete selector/identity map, reproducible checks, finite budgets and remaining target gates.

W2 software/host validation is complete:48 endpoint capacity, unchanged0..9 selectors, highest47=`1D 5F`, raw spare endpoints, invalid-selector quarantine, actual panel-only monitor reader, link-epoch partial-command reset, held-byte firmware backpressure, bounded independent PTY output queues, exclusive owner/prefix lifetime and no uncertain replay. Default host provisioning remains10; LP01/9 stays raw even under `--ti911`. Synthetic six-LP bindings are tests, not W3 guest generation or six accepted lprip chains.

Normal and scoped ASan/UBSan checks pass:626859 C checks,5 actual-monitor assertions,21 Python/interoperability/48-PTY tests,153 retained W1 target checks,16 sim911 checks,24 USB and6 inspector tests; retained host LP/default/candidate and dual-controller suites also pass. Scoped means exactly that: Python is not sanitizer-instrumented, TSan was not rerun, the unchanged full-native negative-shift finding remains open, and retained vendor matrices emit82/27 compiler warnings per multi-LP/dual run. Cloud lacks the ARM toolchain/CMake/Pico SDK; no W2 target SRAM/UF2 or physical HWM/CDC result is claimed. Host mux sizeof14136 is not an ARM measurement. A final reconnect audit added non-consuming link polling before the stalled-FIFO guard; a synthetic regression proves a full unconsumed endpoint cannot suppress link-reset recovery. W1 SRAM figures and waiver below remain historical.

A stopped endpoint can impose firmware head-of-line backpressure because the legacy stream lacks per-endpoint credits; host isolation is finite-budget only, with explicit fail-closed queue exhaustion. `mem` prints backpressure and honest stack/heap quantities: heap arena/ceiling are neither peak live allocation nor measured free memory. W3, native REGEN, live/media operations, flash, push and pristine promotion were not performed. Direction: Frederico Carlos Wilhelms; implementation/tests: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote Linux/GCC15.2/Python3.14.4. All original credits/notices remain.

## December 28 addition — W1 local completion, SRAM/XIP budget, bug audit, and operator waiver

- **Scope & branch:** Local development clone `/home/fredcw/co-scientist/CPUBOARDS/CpuBoard-W1-20261228`, branch `b_cosci_w1_local`, imported cleanly from cloud `fdf22ae0` onto GitHub base `42c97e67` (`d357a39`, after Attempt 1 stopped on missing `TMS99000-W1-FRESH-CLONE.patch` and operator manually supplied the exact SHA-256 `5f8673d2...` patch), followed by bounded W1 commits `574b899` (`w1-target-capacity-20261228`), `de4f618` (`w1-sim911-memstat-20261228`), and the W1 accepted-milestone documentation commit (`w1-accepted-milestone-20261228`).
- **Key W1 target & host architectural decisions recorded:**
  - **96 KB MMU LRU pager:** Reclaimed 32 KB from `phys_ram` (`192 KB → 160 KB`: `64 KB` pinned + `96 KB` `16 sets × 3 ways` = `48 × 2 KB`, keeping 1-cycle `(page & 15u)` indexing on Cortex-M0+); opt-in `TI990_PAGER_DEBUG_CRC` saves `2,048` B; lazy DS10 XIP dirty cache saves `8,440` B static `.bss`; boot `vbr`/`wb`/`rb` and `exfat`/`sd` 512 B buffers moved off the `4 KB` `SCRATCH_Y` core0 stack onto heap (`1,024` B mount-time exFAT or `512` B lazy raw SD).
  - **Flash-`const` 48-slot target registry (`ti990_devtab`):** Immutable identity tuples `(board, dev_id, dev_class, unit, func)` + bus windows + names reside in QSPI Flash XIP `.rodata` (`ti990_rp2040_baseline_descs`, `224` B @ `0x100171EC`, `0` B SRAM); runtime SRAM slots are `8` B each (`devtab` = `388` B total in `.bss`). Decoupled `mux_ep` (`-1` or `0..47`) preserves W1/W2 separation.
  - **Resolved defects:** `IRQ-BUG-1..5` + `IRQ-BUG-3b` on target `ti990_mux` (aggregate level refresh for IRQ8/10/14, phantom-IRQ reset cleanup, V911 burst FIFO buffering + strict `TB 15`-only RX pop, typed `ti990_lp_t[6]` per-LP state & reset/re-enable) and `V911-BUG-1..7` on host `sim911`/`simio`/`sim990` (per-slot mutex table outside `Device`, `v911stop()` joined teardown preventing `fclose(DEV_VDT)` crash & zombie threads, `SO_REUSEADDR`/FD-leak fix, `[0, 2047]` cursor clamp, disconnect-safe escape/IAC parser).
  - **Residual observations preserved honestly:** Pre-existing `src/tms99000.c:532` negative left shift under UBSan remains untouched and deferred out of W1; exclusive IRQ5 RTC `CKOF` clears deferred `tick_pending` (not a masked `cpu->irq_pending` bit) and `tick_pending` is a single-byte flag written from the Pico timer ISR; W3 guest shared-IRQ14 pending-source probe / DX10 decoder / REGEN remains an explicit W3 gate.
- **RP2040 SRAM & XIP map (`vcc-gnd_yd-rp2040_16m`, `pico-sdk 2.3.1`, `arm-none-eabi-gcc 12.2.1`):**
  - Static main SRAM: **`189,388 / 262,144` B (`72.25%`)** (reclaimed `42,912` B from `232,300` B baseline) + `2,048` B min `.heap` → **`70,708` B** unassigned; `SCRATCH_X` `4,096` B free (Stage 2 core1 stack); `SCRATCH_Y` `4,096` B core0 stack instrumented via `ti990_memstat`.
  - QSPI Flash / XIP (`16 MB`): firmware image `0x10000000..0x1001C75C` = **`116,572` B** (`11.12%` of 1 MB code window; `932,004` B free below `0x10100000`), `15 MB` XIP disk fallback `0x10100000..0x10FFFFFF`, `16 KB` `XIP_RAM` cache (`0` static).
- **Operator W1 waiver & readiness decision:** On December 28, 2026, Frederico Carlos Wilhelms explicitly stated: *"6 - i'm explicitly waiving stack/heap HWM capture for W1"*. All software/concurrency/capacity/IRQ/build gates passed (12/12 suites including TSan/ASan/UBSan); on-hardware YD-RP2040 HWM capture is deferred to W2/Stage 1 with `ti990_memstat` + `mem` already built in. Status advances to **`W1_ACCEPTED_READY_FOR_W2`**; no deployment, flashing, push, or W2 implementation has occurred. Local execution: Google Antigravity (Gemini Neon, High), Debian 13.8, GCC 14.2.0, ARM GCC 12.2.1, Pico SDK 2.3.1.

## December 13 addition — dual-controller candidate

The requested topology is now two TILINE controllers and eight DS300 disks: C0 U0 system, C1 U0 backup, six user/SYSGEN disks. [DUAL-TILINE.md](DUAL-TILINE.md) is the current implementation/validation boundary for this separate candidate. C0 >F800/IRQ13 and C1 >F820/IRQ12 are proposed guest mappings, not an already accepted VCON SYSGEN. Source work uses main `7c2bac55aed9dfbd3b6aee71a8ff3a79a6029cff` on isolated branch `b_cosci_dual_tiline`; no alpha deployment, Git push, guest-media merge, guest boot, or RP2040 build/flash occurred. Existing live sessions and source disks were not touched.

Academia Co-scientist / Academia.edu, GPT-6.1 Sol, performed remote Linux host tests. The new controller paths pass strict ASan/UBSan tests, but a full native CPU sanitizer run stops on an existing signed-shift issue; CPU source was deliberately left unchanged. Native formatting/unformatted operations remain unsupported and fail explicitly. The reference host is the intended preparation environment until the complete guest/media and target-build gates pass.

## 1. What was consolidated

Twelve uploaded documents represented several roles and development stages, not twelve interchangeable versions of the same README. The merge preserves unique substance, removes repeated acknowledgments, and replaces stale current-status statements with a dated chronology.

| Uploaded source | Material retained / destination |
|---|---|
| `README.md` | Original project architecture, instruction-family intent, host/Pico builds, monitor, and reference inventory; qualified in the canonical README |
| `README (1).md` | Early VDT establishment and trace-only scope; history in CHANGELOG and evidence interpretation below |
| `README (2).md` | Corrective VDT semantics, geometry, tests, and historical application/acceptance boundaries; README and these notes |
| `README-usb-mirror-framebuffer-fix.md` | Inspector correction, unchanged raw-byte behavior, launch commands, tests, and separate-commit intent |
| `NOTES.md` | Running-source provenance, six reference mismatches, diagnostic design, observation limits, and attribution |
| `CHANGELOG.md` | Initial VDT establishment, trace development, and AI-environment record |
| `CHANGELOG-usb-mirror-initial.md` | Initial recorder/write-queue features, 24-test evidence, and then-known inspector gating |
| `CHANGELOG-usb-mirror-framebuffer-fix.md` | Follow-up behavior, six added tests, 8,871-byte offline check, and qualified user report |
| `COMMIT_MESSAGE.txt` | Historical diagnostic-tracing intent and validation scope |
| `COMMIT_MESSAGE (1).txt` | Historical corrective-firmware intent and reference/resource limits |
| `COMMIT_MESSAGE-usb-mirror-initial.txt` | Historical recorder commit intent and its separate follow-up boundary |
| `COMMIT_MESSAGE-usb-mirror-framebuffer-fix.txt` | Historical inspector commit intent and validation boundary |

Current status was reconciled with the later retained live-CRU, corrective-build, operating-report, and production-cleanup records. Merely concatenating the uploads would have incorrectly left the live sequence “unrecorded,” the target build “pending,” and a known inspector defect as a current feature.

The four old commit messages were **suggested texts**, not proof that those commits exist in local or remote Git. Their technical content is retained here/in CHANGELOG. The new `COMMIT_MESSAGE.txt` describes documentation consolidation only; do not use it to imply that unreviewed runtime changes or production cleanup have been committed.

Uploaded collision suffixes such as `(1)` and `(2)` are not semantic version numbers and are not assumed to be actual workstation filenames. The uploaded originals have not been deleted by Academia Co-scientist; the user will remove them after review.

## 2. Historical stages and observation boundaries

### Passive recorder, then inspector follow-up

The initial mirror added opt-in binary-safe RX/TX JSONL, directional offsets, session-wide sequence numbers, bounded asynchronous recording, exclusive sequential segments, UUIDs, rotation/decoder metadata, SHA-256/count manifests, and explicit incomplete/error reporting. Disk writes, fsync, hashing, and manifest work were kept outside the USB/PTY loop through one recording-owner thread and a bounded queue.

The write path also changed: ordered bounded retries retain unaccepted suffixes after short, blocked, interrupted, or zero-acceptance writes. PTY-read backpressure prevents overfilling the encoded USB queue. Scheduled channel state is distinct from the channel/escape state actually accepted by host USB writes. None of this turns OS acceptance into a firmware acknowledgment.

The initial update preserved firmware, terminal/panel clients, framing, and translation behavior. Rotation did not replay bytes, reset USB, or infer request/output completion. A read-only streaming validator, fabricated rotated fixtures, examples, and 24 hardware-free tests were provided. All 24 also passed on the user's alpha workstation (reported duration 3.922 seconds; not a performance benchmark).

The inherited inspector feed was still gated by `--ti911`. The follow-up centralized both receive-dispatch paths in `prepare_rx_payload()`: GUI inspection is fed independently of translation, while translation-off PTY payload remains byte-for-byte unchanged. Six new tests brought the recorded suite to 30. Offline processing preserved all 8,871 channel-1 bytes from the supplied capture and populated the menu model. The user's report that the issue appeared fixed was an operating observation; it did not independently identify a physical-terminal root cause or establish firmware correctness.

The recorder observed USB, not PTY-write or terminal-stdout completion. Do not re-extract an older recorder package over the inspector correction. Preserve separate existing commits if they exist; this documentation merge does not squash or rewrite history.

### VDT defect, trace, correction, and later cleanup

The initial USB stream showed two spaces at positions three columns apart. A synthetic probe and six executable mismatches against the bundled Dave Pitts reference established candidate device-contract failures, but did not yet identify the actual guest loop.

The temporary trace added a 256-event channel-1 CRU ring, guest PC/opcode and execution context, CRU bit/value, word select, cursor/latch transitions, and transmit submissions. It recognized the known gap signature, retained a 32-event tail, paused at an instruction boundary, and dumped through channel 0. It was bounded, deliberately overwrote earlier events, added overhead, and was not a timing benchmark or guaranteed full-screen capture.

The user then ran the diagnostic firmware. The retained 256 callbacks identify `SBO 10` → `LDCR *R7,8` → `STCR *R7,8` → `SBO 8`: three defective cursor advances, two spaces, and an ignored strobe. All 53 logged transmit bytes matched a unique USB span before raw deletion; source replay matched all retained callbacks. This established the local mechanism, not global CPU/transport correctness.

The correction preserves old-cell STCR readback while retaining the newly loaded output latch until strobe. `simdef.h` defines 2048 cells; 1920 is the visible area, not the whole logical memory. Four devices therefore require 512 additional bytes. The firmware adopts 11-bit modulo-2048 wrapping; reference differential tests deliberately use interior addresses because the reference has sentinel/guard storage beyond that cursor range. Hidden cells and visible-boundary behavior have explicit separate tests. Seven-bit printable presentation/nonprintable-to-space policy and deferred cursor-only presentation are retained rather than presented as a complete display redesign.

Fifteen diagnostic-corrected C scenarios passed, including all repaired mismatches, old-content preservation, all-address readback, hidden cells, and four-device independence. A full-clear fixture repeated the four captured opcodes with **test-supplied** source-byte/pointer progression; it was not a reconstruction of unrecorded guest instructions. Both the supplied framebuffer and an independent delayed-autowrap model reconstructed a complete clear. Ten thousand interior reference comparisons, ASan/UBSan, and the original CPU/MMU/DS10/RTC host self-tests passed.

The user's December 11 corrective build reported text 112,072, data 0, BSS 233,504 bytes; the preceding diagnostic build reported 112,240 / 0 / 232,992. The +512 BSS change agrees with the intended geometry change. It does not measure runtime free RAM. The user subsequently reported no symptom, resumed REGEN, and on December 12 reported reliable VDT operation. Earlier “target build/live acceptance pending” wording belongs to its historical stage, not the current operating report.

Temporary diagnostic retirement is a **separate prepared candidate**: remove the CRU ring, trigger, trace commands, and CPU logging hooks; preserve architectural MID/privilege traps, interrupt handling, and the original panel monitor. Production checks pass 14 functional C scenarios; the omitted fifteenth tested the retired diagnostic feature. Reference, rendering, sanitizer, and original host checks remain. A final VDT-only mainline patch yields the same mux/header as cleanup. The trace state was reported as 12,356 bytes on the target; exact cleanup BSS recovery needs a new local build. No current-workstation cleanup application, target build, or main-branch integration is established here.

The cleanup patch expects the known corrected traced source. The mainline-only patch expects a compatible original untraced base. They are **not** instructions to apply both blindly.

## 3. Decisions and safeguards retained from the old instructions

- Correct the device contract; do not conceal the missing writes by filling gaps in the Python renderer.
- Keep the inspector correction separate from the firmware VDT correction. A functioning inspector cannot reconstruct missing incoming operations.
- Do not treat a synthetic reproducer as evidence of the exact live guest instruction stream.
- Do not equate the logical 2048-cell RAM with the 1920-cell viewport or blame a cursor-1920 load on the guest.
- Do not wait for the old defect-pattern trigger to recognize a successful corrected erase. Its former acceptance procedure used disarmed tracing; the diagnostic is now a retirement candidate.
- The panel has no Help button/free command-entry field. If a justified monitor interaction is required, use the existing panel route: HALT, wait for `99000>`, and send the command through the running panel's workstation FIFO `/tmp/ti990_panel.cmd`. This is not a request to interrupt the current guest session.
- Never open a competing USB owner or channel-0 reader; do not send firmware monitor commands through the guest terminal.
- `make` tests the native target; build the explicit Pico CMake target for RP2040 firmware.
- Earlier advice proposing six-character `TTYNEW` was wrong: GEN990 required fewer than six characters. A shorter unused name addresses that input error, not the VDT defect.
- Direct XMA bypasses the ALGS script but not necessarily its background-dispatch dependency. The later BRM lead remains unresolved, not a verified recovery.
- Do not blindly merge/stage unrelated HDL. A branch alone does not preserve uncommitted edits; review the real worktree and index.

The original README's “clean-room” and “full ISA” wording is not adopted as an audited fact. Source/patch adaptation and upstream notices require item-level attribution. The original zero-allocation description is not asserted for the whole C/Python/recorder system. The source architecture and intended instruction families are still documented in README without converting intent into conformance.

## 4. Provenance, retention, and references

1. User-confirmed running-source upload: `ti990_src.tar`, SHA-256 `5893e15fd9570c21c666516b963bc5a47556b206666ac2862471d06ff3eb166f`. Mux/UART/main matched the focused input snapshot byte-for-byte. This is not a device-binary readback or current HEAD identification.
2. Full supplied WIP: `CpuBoardV1.0_RP2040.tar(2).gz`; focused recorder/build baseline: `usb-mirror-implementation-inputs.tar.gz`. Source snapshots and incremental patches identify different stages and must not be conflated.
3. Dave Pitts reference: bundled `TMS99000/software/ti990_os/sim990/sim911.c` (`v911ldcr`, `v911stcr`, `v911seto`, `v911setz`) and `simdef.h` (`V911SCREENSIZE 2048`, extra guard allocation). This is a source comparator, not an independently checked original-TI conformance authority.
4. Development records: the separate `CDT erase-defect establishment` workspace batch contains the causal report, extracted CRU dump, source manifests/tests, build record, deletion inventory, and cleanup reconciliation. Those files are not assumed to be installed alongside these four runtime-project context files.
5. Public project: <https://github.com/fredcwbr/CpuBoard>. No public commit is asserted to match an unobserved current workstation HEAD.
6. Original README reference pointers: Bitsavers, TI TMS9900 component collection, <https://bitsavers.trailing-edge.com/components/ti/TMS9900/>, and TI-990 systems collection, <https://bitsavers.trailing-edge.com/pdf/ti/990/>; local inventory named `refs/SOURCES.md`. These are preserved source pointers, not externally reverified architectural citations or proof that the local inventory exists in every checkout.

At the user's explicit request, 27 uploaded raw mirror files and 15 session manifests were deleted on December 12: 1,853,259,843 bytes. Their inventory/hashes and processed evidence remain in the separate batch; raw content was not archived. Full original-stream correlation can no longer be independently replayed from this workspace. Source-based tests remain usable with retained source archives; synthetic decoder fixtures were deliberately retained. Hashes do not reconstruct removed bytes.

## 5. Installing and committing this context merge locally

1. Review the four merged files. Place `README.md`, `NOTES.md`, `CHANGELOG.md`, and `COMMIT_MESSAGE.txt` in **`~/C/CpuBoard/TMS99000/`**, replacing their matching context versions only. Do not overwrite the parent CpuBoard README.
2. Review any local documentation edits absent from the uploads before replacement. The cloud files are a merge of the supplied versions and retained records, not a Git three-way merge against your current HEAD.
3. Remove superseded local sidecars only after checking that they contain no unique later additions. Likely names include `README-usb-mirror-framebuffer-fix.md`, the two `CHANGELOG-usb-mirror-*.md` files, and the two `COMMIT_MESSAGE-usb-mirror-*.txt` files. Collision suffixes from uploads may not exist locally. Keep unique analysis/evidence documents; do not delete source, tests, or diagnostic reports under the guise of deduplication.
4. Inspect the actual branch, index, and diff before committing. Previously reported unrelated HDL changes are outside this merge.

```bash
# From the actual TMS99000 directory:
git branch --show-current
git status --short
git diff --cached --stat
git diff -- README.md NOTES.md CHANGELOG.md

# Stage the canonical project documentation only.
git add -- README.md NOTES.md CHANGELOG.md
# Optional, if you want the current message template tracked too:
# git add -- COMMIT_MESSAGE.txt

# For obsolete sidecars that were already tracked, stage only the reviewed
# deletions explicitly (git rm without -f refuses conflicting local edits).
# Do not use git add . or git add -A over the whole surrounding repository.

git diff --cached --check
git diff --cached --stat
git diff --cached
# Proceed only if the entire staged diff has the intended documentation scope.
git commit -F COMMIT_MESSAGE.txt
```

Staging named files does **not** remove unrelated files already staged. If source/HDL is staged, stop and sort the index deliberately; do not assume this message covers it. No reset, stash, force-push, history rewrite, source re-extraction, or firmware deployment is needed for this documentation merge.

Before `git push`, confirm the intended remote/upstream (`git remote -v`, `git branch -vv`); `git push --dry-run` can check the proposed publication. Publishing `b_cosci` does not itself merge that branch into main development. No push was performed here.

## 6. Acknowledgment and AI environment

Consolidated with **Academia Co-scientist / Academia.edu**, model **GPT-6.1 Sol**, using a remote headless **Linux x86_64** sandbox with **Python 3.14.4**, **GCC/cc 15.2.0**, and **Git 2.53.0**. Versions were rechecked for this consolidation. This turn reviewed documents/build configuration and checked the merged documentation; it did not rerun the historical runtime tests or build/flash the target.

The user performed the recorded alpha-workstation builds and live RP2040 operation. Preserve **Dave Pitts** credit, original authorship, copyright notices, and licenses. AI assistance is not endorsement, peer review, hardware certification, or permission to relicense third-party material.
