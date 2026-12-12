# Changelog — sim990 host correction and VCON acceptance

This file supplements existing project history; it does not replace the vendor README or the repository's broader changelog. Alpha and cloud histories are separate.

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
