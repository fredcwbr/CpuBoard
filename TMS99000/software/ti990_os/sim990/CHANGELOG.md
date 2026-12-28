# Changelog — sim990 host correction and VCON acceptance

This file supplements existing project history; it does not replace the vendor README or the repository's broader changelog. Alpha and cloud histories are separate.

## 2026-12-28 — W1 GitHub synchronization and capacity/lifecycle hardening

- Fetched approved GitHub main `42c97e6` and merged it into the retained cloud branch at `7212f7a`, preserving unpublished W1/cumulative work. No fresh clone, reset/rebase or remote publication. Fixed-width upstream expected output retained exactly.
- Added reciprocal LP-related CRU collision validation before file/port opening; bounded the actual monitor's attachment-list rows/text; refreshed the old printer-only IRQ aggregate after successful candidate printer replacement, without changing failed-open state. Default printer byte/electrical behavior remains distinct and unchanged.
- Negative controls reproduced two overwritten/unterminated display-row assertions and one stale final-source IRQ assertion before their respective fixes. New real-monitor handler tests and high-slot CRU/IRQ/replacement checks pass. Both `fopen`/`v911open` preflight paths are instrumented.
- Final normal **and** ASan/UBSan W1 matrices: attachment **544 default / 2,141 candidate**, monitor **103/build**, CRU **57,371/build**, visibility **5/11,363**, frozen driver **970/2,889**, all 0 failures; 22 candidate harness IRQ14 deliveries. Complete host executables linked but not launched; source/fixtures unchanged; **84 compiler warnings/matrix**, not warning-free.
- Retained normal full native/platform self-tests pass; dual-controller **13,081 native / 12,598 reference** checks, CRU and **10,000-round/0-loss** IRQ regression pass. Sanitized controllers-only matrix passes. The attempted full native sanitized suite **fails** on the already documented `src/tms99000.c:532` negative left shift; no CPU correction/global sanitizer-clean claim. Hardware-free USB recorder **24** and mux inspector **6** tests pass.
- `TMS99000/W1-CAPACITY.md` records all capacity-consumer audit groups and reproducibility. The RP2040 port has fixed device structures, ten mux channels/four TI911 states/one LP latch, not the host Device array. No target compiler/CMake/Ninja on PATH; no ARM link/BSS/UF2/flash claim. Full W1 remains open; active-terminal lifecycle and printer reset semantics remain acceptance limits. No W2/W3, native boot/REGEN, service, Alpha or original-media operation.
- Frederico Carlos Wilhelms, project direction; Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux. Original TI, Dave Pitts and respective contributor credits/licenses retained.

## 2026-12-28 — Local host MAXDEVICES48 / numbered LP attachments

- User-authorized W1 source work: `MAXDEVICES=48` total slots (including implicit CI/CO); `p1`/`p01` → `LP01`, through `p99` → `LP99`. The two-digit identity range is not the simultaneous device count. Bare `p` retains `PR` and its same-identity replacement behavior; it is **not** an alias for `p1`.
- Added strict printer selector/address/IRQ parsing, printer-side CRU-window conflict checks, destination-length checks, and generic capacity rejection before destination/port opening. Same-identity replacement remains allowed at capacity; failed opens retain the existing attachment. Collision validation here covers incoming printers, not a certified all-device/hardware map or a new detach command.
- `run_multi_lp_attach.py` exercises real `attachdev`/`attachit`/`findtype`/CRU dispatch, temporary sinks and both default/candidate builds. Normal and combined ASan/UBSan each passed **233 default + 1,769 candidate new attachment checks**, **57,371 CRU checks per build**, **5 default / 11,363 candidate visibility checks**, and frozen-driver **970 baseline / 2,889 candidate checks with 22 harness IRQ14 deliveries**. Both full-main executables linked but were not launched; source/fixtures unchanged through tests. Each matrix emitted 72 compiler warnings; no warning-free build is claimed. Initial harness compile required a missing `memlen` extern declaration, corrected before these passing runs.
- Build/test files live in this existing CpuBoard project; all binaries, synthetic sinks and raw test logs are temporary, not release artifacts. Reproduce from this directory with `python3 -B run_multi_lp_attach.py` and `python3 -B run_multi_lp_attach.py --sanitize`; optional `--driver PATH` adds the pinned frozen-LPDSR checks above.
- Local host implementation only: no Alpha operation, push, live simulator startup, native REGEN/boot, RP2040 flash or core1/Mega2560/SLIP implementation. W2 mux48 and W3 SYS300D/shared-IRQ acceptance remain pending. Existing opt-in candidate printer electrical/IRQ semantics and historical fixture notices remain unchanged.
- Project direction: Frederico Carlos Wilhelms. Assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux. Original TI, Dave Pitts and respective contributor credits/notices/licenses remain controlling.

## 2026-12-13 — LP01 live visibility and unresolved foreground completion

### Alpha commits and measured results

- `5766b18` on `b_cosci_lp01_candidate`: opt-in `SIM990_LP01_CANDIDATE` parallel adapter and actual linked-LPDSR test fixture. Production changes were limited to guarded host printer behavior, not a guest patch.
- `6e12de2`: candidate printer stream unbuffered at attachment, bounded setup-error handling, focused tests and exact capture fixture. Default preprocessed source remains unchanged; non-printer streams and NULL sentinel are excluded.
- Local normal and ASan/UBSan each passed 11,363 focused candidate checks and 5 default checks, plus 2,889 frozen-driver assertions/22 harness IRQ14 deliveries, 970 baseline assertions and 57,371 CRU checks per default/candidate build. Full-main links and tested source hashes were verified. Inherited warnings remain.
- Old live stream accepted 3,439 bytes containing two LTS inventories/log starts while the disk file stayed empty; debugger capture and file after normal exit matched SHA-256 `4d4162c856dd701a4c6e20ef2493fa2d6c607c1fc29b314b7ce2796b4b03a433`.
- New executable `sim990-lp01-unbuffered` built separately, SHA-256 `87db16b1d571a915f43024c68d56c91e56f7ead6fadf0f8fe914b32f3c5e0e50`. VCON startup logging was visible live at 86 bytes; LTS was visible first at 633 bytes, later complete at 1,732 bytes with all ST01–ST39 rows and one form feed. Final SHA-256 `22f538652c4575a18cae7ad815f1d97a0fd8cce0debb766b3ff4a470ce122126`.

### Critical qualification — do not publish this as fully fixed

- At 00:19 the user clarified Enter left LTS in FOREGROUND; partial output was observed there; F1 returned to SCI; then the listing was observed complete. At 00:20 the user confirmed only SCI appeared, with no visible cancellation/termination/I/O message.
- Byte transfer and prompt host-file visibility are established. **Automatic request completion is not accepted.** The earlier explanation of the partial file as ordinary progress is withdrawn; F1 semantics/causality and the live completion path remain unresolved.
- No further IS/TGS/LTS repetitions, forced IRQ/fflush or blind reboot are implied by documentation or publication. Foreground capacity, full OS recovery, concurrent jobs, storage durability, RP2040/SD and final IGS remain open.

### Documentation/publication scope

- Updated README, this changelog, HOST-VALIDATION and LP01 stage notes with current evidence, one-shot VCON safeguards and explicit acceptance limits.
- The user's new instruction authorizes committing this documentation, updating the LP01 remote branch, integrating main and updating its remote. These operations are **planned, not already confirmed** by this entry; actual Git output/refs determine completion.
- Unrelated HDL, untracked vendor dependencies, disks, ROMs, executables and private captures are excluded from this publication step. Separate vendor import/license review is not silently folded in. No blanket license or hardware-fidelity claim is added.

## 2026-12-12 — Prior TI911 documentation integrated/published

The user reported alpha documentation commit `89db4aa`, fast-forward main integration and successful main publication (`978ab8c..89db4aa`) plus publication of `b_cosci_sim990_cru_tb`. This supersedes the preparation-time pending-integration wording retained in the historical entries below. It does not establish later LP01 publication or fresh-clone completeness.

## Historical preparation records

The following entries retain their original preparation-time state. Superseded LP01/output/status-06 and pending-integration statements must not be used instead of the current entries and HOST-VALIDATION.

## 2026-12-12 — Four-session host documentation milestone

### Confirmed on alpha

- Applied host correction `95a8779` on `b_cosci_sim990_cru_tb`, after source baseline `de64c9f`; reference main at documentation preparation: `978ab8c`.
- Native AUI created FRE001 privilege 0 and FRE002/FRE003 privilege 4. Passcodes remained local. Cold-process restart and fresh TPSYS LUI-to-ST01 listing confirmed persistence.
- Native TGS and closed-disk selector FFFF verification preceded one VCON IPL; all four attached terminals showed IPL banners. IS/ISL completed warmstart with ST01 attention and LP01 logging assignment.
- ST01 initial SYSTEM plus ST02 FRE002, ST03 FRE003, ST04 FRE001 were concurrently signed on. Native ST04 LTS with blank fields produced a readable inventory confirming all identities and VDT mode.
- F9 returned normal SCI after tested commands/errors. Explicit STxx output could flash and be overwritten; default TLF made the complete listing readable.

### Checked

- User-reported alpha normal and ASan/UBSan regressions: 57,371 checks / 0 failures each; debug host rebuild passed.
- Documentation-closeout cloud normal and ASan/UBSan reruns: 57,371 checks / 0 failures each; temporary builds removed automatically. Vendor format-overflow warnings remain.
- Documentation and cleanup were committed in the independent cloud source repository as `82fe183`; that is **not** an alpha commit or merge.

### Documentation and cleanup

- Added this alpha-ready README, CHANGELOG and HOST-VALIDATION note set. No production-code change is included in this documentation set.
- Cloud scratch: four regenerable executables removed; 91 other work files plus manifest preserved in a verified archive. Alpha files and running sessions were untouched.
- No new permanent diagnostic logging was introduced by the CRU correction. Regression tests and inherited DEBUG support remain intentionally preserved. No local debug-file deletion is claimed.
- Alpha's unrelated modified HDL and untracked references, vendor dependencies, build tree, media and other CPU work must be preserved during staging/merge. Complete vendor-source tracking remains a separately reviewed task.

### Still open

- LP01 actual output and missed log I/O status 06; printer attachment matched >0180/IRQ14, host interrupt enabled, file and pending buffer empty at last check. Exact status-06 meaning unverified.
- Proposed LTS single-row output to LP01: no result reported before pause; ask whether submitted before repeating.
- Earlier ST04 post-form formatting error 0004; later LTS success does not establish a root-cause fix.
- Earlier TPSYS LUI-to-file wait with FM outstanding TILINE count 1 and disk idle/complete. Restart recovery is not a fix.
- Foreground SCI capacity discrepancy (3 versus intended 8), fresh-clone simulator build, RP2040, SD and final IGS acceptance.
- Alpha milestone documentation commit and merge to main: **pending local execution and verification** at preparation of this file.

## 2026-12-12 — Host TI911 TB correction (`95a8779`)

- Resolved effective VDT911 bit addresses rather than requiring an exact base/control address in host `testbit()`.
- Added canonical `v911tb_bit()` while retaining the legacy driver entry and guest R12.
- Preserved keyboard-ready and interrupt behavior; limited correction to VDT911 TB dispatch.
- Added regression harness `run_tests.py` / `test_cru_tb.c` with sanitizer option. Matched unpatched cloud control: 57,371 checks / 1,241 failures. Corrected: 57,371 / 0, including sanitizers.
- Prior native ST01 warmstart and BRM >23 state >05 acceptance recorded separately from four-terminal authentication.

## 2026-12-12 — Original CRU-source baseline (`de64c9f`)

- Tracked the three relevant original simulator files before applying the bounded correction.
- Their full-file appearance in `git diff main...HEAD` is baseline import, not thousands of newly written correction lines.
- This baseline did not track the complete vendor distribution; preserve the still-untracked build dependencies.

Attribution: Dave Pitts (sim990), Texas Instruments (TI-990/DX10), Frederico Carlos Wilhelms (integration and local evidence), Academia Co-scientist / Academia.edu, GPT-6.1 Sol (assisted analysis, tests and documentation; headless Linux cloud environment).

## 2026-12-23 — SYS300 shared main-runtime launcher & capture (v1.2)

- Added `sim990-pristine.sh` (v1.2), `session_runner.py` (v1.2), `sys300_capture.py` (`CAPTURE_API = 1`), and `test_capture.py` from `host-reference-pristine-SYS300`.
- Extracted monitor recording and launch/start/exit receipts into reusable `sys300_capture.py`, deployed/imported from the main `TI990 regen/host-reference-pristine-SYS300` directory with reviewed module byte checks before execution.
- Centralized monitor logs, launch receipts, and coordinated lifecycle metadata under the main runtime's `sessions/session-<UTC>/` (production records, never cloned/isolated machine instances).
- Added exclusive capture reservations, observed recorder start/exit receipts, and receipt/return-code agreement checks; no automatic boot, guest input, forced shutdown, capture overwrite, media change, or guard bypass.
- Validation: `bash -n`; 97 host tests passed (0 failures/skips). Assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol.

## 2026-12-23 — Milestone: SYS300 `SVS SHORT=NO` 18 controller errors (SOLVED)

- **Symptom:** `SVS` short returned `CONTROLLER ERRORS : 0`, while `SVS SHORT=NO` incremented `CONTROLLER ERRORS : 18` with `# BAD: 0` and `NO BAD TRACKS WERE FOUND`.
- **Root cause:** Traced with `-DDEBUGDSK` in `simdsk.c`: `dskdocmd: unit = 8: Invalid cylinder: 814` (18 times). `system.dsk` had `cyls = 803` (data cylinders `0..802`), whereas DX10 `SVS SHORT=NO` probes the physical DS300 diagnostic/alternate cylinder `814` (`815` total cylinders).
- **Fix:** Extended `system.dsk` from `803` to `815` cylinders (`238,253,328` → `241,813,776` bytes, `+3,560,448` zero bytes for cylinders `803..814`), updated the `cyls` header word to `815`, and updated the SHA-256 (`8ffdf9ca6f90d5bfa2ccd260e0ceaa935676ed59b2bfe8cb95828479311dc445`) and `DISK_BYTES = 241813776` / `HELPER_SHA` pins. **Status: SOLVED.**
