# sim990 host: TI911 CRU correction and VCON validation

This directory contains Dave Pitts's host TI-990 simulator and the bounded TI911 `TB` address correction used to validate a generated Texas Instruments DX10 VCON system. This README supplements, and does not replace, the vendor `README.txt`.

## Status — December 12, 2026

The correction is committed on alpha as `95a8779`, following original-source baseline `de64c9f`, on branch `b_cosci_sim990_cru_tb`. At the documentation checkpoint, `main` was `978ab8c` and an ancestor of this branch. A merge has **not yet been reported**; Git is the authority for subsequent branch state.

Local host evidence confirms VCON one-shot boot and warmstart, persistent native accounts, and four concurrent SCI sessions:

| Terminal | Identity | Login required |
|---|---|---|
| ST01 | SYSTEM, initial session | NO |
| ST02 | FRE002 | YES |
| ST03 | FRE003 | YES |
| ST04 | FRE001 | YES |

ST02–ST04 passed normal account authentication. LTS executed successfully on ST04 using the default terminal local file (TLF), and reported these four identities. The remaining ST05–ST22 rows are software-table entries, not attached hardware. This is not a four-way simultaneous foreground-job stress test, and not RP2040 acceptance.

## Correction

DX10's shared TI911 scanner uses interior CRU bit addresses such as >011E. The old exact-address lookup missed them. `testbit()` now resolves effective VDT911 bit addresses within attached 16-bit windows and invokes `v911tb_bit()`. It preserves guest R12, signed displacement semantics, the legacy driver interface and existing ready/interrupt side effects. Other device decoders are not generalized by this change.

Production files: `simio.c`, `sim911.c`, `simdef.h`. Regression harness: `test_cru_tb.c`, `run_tests.py`. These tests are maintained regression coverage, **not disposable debug files**.

## Validation

```bash
python3 run_tests.py
SIM990_SANITIZE=1 python3 run_tests.py
```

The harness compiles in a temporary directory and removes that build afterward. Both local reported runs and later cloud reruns passed **57,371 checks / 0 failures per run**. Matched cloud baseline had **1,241 failures / 57,371 checks**. A local debug host rebuild also passed. Existing vendor `sprintf` format-overflow warnings remain unresolved.

No new production source or firmware change accompanies this documentation milestone. Previously accepted native BRM evidence: ID/run >23, state >05, priority 0, WP >0656, PC >06EE; this was not freshly re-read at the four-session checkpoint.

## Repository completeness warning

The alpha status at 20:45 UTC showed many vendor simulator sources, headers, makefiles and ROM files as **untracked**. The branch's diff from main imports only the three original CRU source files plus the two tests; it is not a complete vendor-source import. Existing local dependencies enabled the reported builds. A fresh-clone build from this branch/main is therefore **not established**.

Preserve those files. Do not delete them as cleanup, and do not sweep them into a milestone commit with `git add .`. Any complete vendor import should be explicitly reviewed, attributed and committed separately. The standalone cloud source repository and its commit IDs are independent from this alpha repository.

## Operation and remaining work

- Blank LTS OUTPUT ACCESS NAME selects the native TLF and gives readable output. Explicit STxx output can be immediately overwritten by SCI redraw; a flash alone does not verify output contents.
- LP01 printing/logging is **not accepted**. A missed-log warning with I/O status 06, empty host printer file and no pending host output buffer remain under investigation. Do not assign an unverified meaning to status 06.
- A previous ST04 LTS formatting error 0004 did not consistently recur; root cause unresolved.
- An earlier TPSYS LUI-to-disk-file I/O stall was recovered through a preserved snapshot and controlled restart; root cause unresolved. Native screen listing and account persistence succeeded afterward.
- Foreground SCI 3 versus intended 8, RP2040 firmware/live validation, SD transfer and final IGS remain separate work.

See `HOST-VALIDATION.md` for evidence and resume safeguards, and `CHANGELOG.md` for chronology.

## Preservation and cleanup

Do not remove a running `sim990`, disk images/backups, ROMs, required vendor sources, references, raw captures or unrelated HDL/DDP-516 work. Do not remove maintained tests or inherited compile-time DEBUG facilities merely because of their names. No new permanent diagnostic print/trace path was added by this correction; the live GDB inspections were detached after use.

Cloud investigation scratch was archived with verified hashes, then temporary copies and four regenerable cloud executables were removed. That cleanup did not touch alpha. Any local cleanup needs an explicit reviewed pathname list; none is authorized by an assumption that untracked means disposable.

## Attribution and assistance

Dave Pitts: sim990. Texas Instruments: TI-990 and DX10. Frederico Carlos Wilhelms: project integration, native configuration and local operation/evidence. Academia Co-scientist / Academia.edu, GPT-6.1 Sol: assisted diagnosis, bounded correction, regression work and technical documentation using a headless Linux cloud environment. Cloud checks, user-reported alpha checks and pending RP2040 acceptance are distinguished throughout.
