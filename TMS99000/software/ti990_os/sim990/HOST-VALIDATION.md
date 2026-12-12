# Alpha VCON host validation and safe integration notes

Prepared from local evidence through December 12, 2026, 20:45 UTC. Proposed installation directory within the existing alpha repository: `TMS99000/software/ti990_os/sim990/`. These are documentation files, not a copied simulator project.

## Milestone accepted

Native VCON boot/warmstart, account persistence, three account authentications plus the initial SYSTEM session, four concurrent signed-on SCI sessions and an ordinary unprivileged LTS command from ST04 are confirmed. This is not RP2040 acceptance, printer acceptance or a simultaneous four-job stress test.

| Terminal | Identity | Login required | Mode/default |
|---|---|---|---|
| ST01 | SYSTEM (initial SCI) | NO | VDT/VDT |
| ST02 | FRE002 | YES | VDT/VDT |
| ST03 | FRE003 | YES | VDT/VDT |
| ST04 | FRE001 | YES | VDT/VDT |

Fresh native LUI after a TPSYS process restart confirmed FRE001 privilege 0 and FRE002/FRE003 privilege 4. No passcodes included. LTS rows ST05–ST22 are software inventory, not proof of attached terminals.

## Source and test evidence

Alpha branch at checkpoint: `b_cosci_sim990_cru_tb`, HEAD `95a8779`, preceding baseline `de64c9f`, main `978ab8c`. User-reported normal and ASan/UBSan suites each passed 57,371 checks / 0 failures; debug rebuild passed. Later matched cloud reruns also passed each 57,371 / 0. Baseline cloud control had 1,241 failures. Existing vendor `sprintf` warnings persist. No source change in this documentation set.

Prior native BRM result: installed/run >23, state >05, priority 0, flags 6000/0000, WP >0656, PC >06EE. Not freshly re-read at the four-session milestone.

## Native boot/operation safeguards

TPSYS -> IS -> native TGS SYSTEM/VCON -> clean simulator stop -> closed-disk FFFF verification -> one VCON IPL was the accepted path. Do not manually patch alpha's selector. FFFF is consumed by IPL, so another uncontrolled reboot can fall back to TPSYS. A retained IGS/TGS status screen is not evidence of a freshly armed selector.

VCON initialization: ST01 attention, LP01 logging, system log task >05E, analysis output LP01, user log task 0. Assignment success is not emitted-printer-output evidence.

LTS form: TERMINAL NAME blank means all terminals; OUTPUT ACCESS NAME blank means TLF. Direct STxx output can be overwritten by SCI repaint. At 20:37 the user captured the complete readable TLF listing from ST04.

## Open issues

1. LP01: ST01 attention displayed `346:1719 **** DEVICE MISSED LOG MESSAGE, I/O STATUS=06`. Status meaning not verified. At 20:28 PID 618173, device index 7 was PR, `lp01-vcon.out`, CRU >0180, IRQ14, interrupt enabled, pending host FILE write buffer 0; file size 0. No host flush or forced interrupt was performed. These facts do not prove the guest printer protocol or interrupt delivery is correct.
2. Proposed LTS/ST04/LP01 single-row print test has no reported result. Ask whether submitted before repeating.
3. ST04 post-form LTS error 0004 recovered with F9; subsequent LTS worked. Root cause unresolved, not fixed by this documentation.
4. TPSYS LUI-to-file stall: TINFO >83 awaited FM; FM state >09 had one outstanding TILINE I/O while controller word >C000 indicated idle/complete/no error. No pending host IRQ; clock and global interrupts enabled. Buffered native listing rows were recovered. A backup and controlled restart recovered operation; root cause unresolved.
5. Foreground SCI 3 versus intended 8 remains a capacity/configuration question; fresh-clone build is unverified because vendor dependencies remain untracked; RP2040/SD/final IGS are pending.

## Recovery evidence — preserve

Local alpha disk directory: `$HOME/co-scientist-outputs/TI990 regen/host-reference-pristine`.

- `system.before-account-setup-20261212T191832Z.dsk`: SHA-256 `d3ef9c3f2737ee1fd51e9d8fa963780b839fb42eb7c0cd43a332e83e29c9684a`.
- `system.after-account-stall-20261212T201210Z.dsk`: SHA-256 `85e293e15928c1b0adfcdf1bc414c772b6d534d6bff8248dee4b816372fe6f47`, matching working disk when taken. Snapshot equality does not certify filesystem consistency.
- Workspace RAM `TPSYS-stall-full-2004.bin`: 2,097,152 bytes, SHA-256 `ee5077b04588a39f3d87a0cc66908b705226ae8f963320dd9ddfa1db73f97083`; companion host-state text and earlier RAM dumps retained. Raw memory/disk material may contain private account data even though notes omit passcodes.

Keep host-reference.cfg, host-vcon.cfg and every disk backup. No IGS or SD transfer is authorized by this milestone.

## Debug/trace cleanup review

- Correction production changes are the CRU-address fix, not a permanent trace patch. Keep `run_tests.py` and `test_cru_tb.c` as regression assets.
- Previous GDB batch probes detached. No new persistent GDB breakpoint/watchpoint is known from the final read-only probes. Do not delete a running executable, strip its debug symbols or rebuild merely for tidiness.
- Preserve inherited DEBUG conditionals; they belong to vendor code and may be useful for LP01 diagnosis.
- Preserve unrelated RP2040 trace guides/captures, HDL, DDP516, references, media, ROMs and untracked required vendor files. No alpha pathname is approved for deletion from its untracked status alone.
- Completed cloud cleanup is separate: four regenerable scratch binaries removed; 91 remaining scratch files plus manifest archived as `archived-investigation-workfiles.zip`, all hashes and CRC verified before temporary-directory removal. ZIP SHA-256 `8f21544982d9762c1c4ce728c172d6c213ebfb4e1f605aa0ec352568647b7bd1`.

## Safe alpha integration — gated, not an automatic script

The user operates alpha; Academia Co-scientist cannot perform or attest an alpha commit/merge remotely.

1. Install only these three new files in the directory above: `README.md`, `CHANGELOG.md`, `HOST-VALIDATION.md`. Preserve vendor `README.txt`. Stop rather than overwrite any existing destination unexpectedly.
2. Stage only those exact three repository paths. Inspect `git diff --cached --stat`, `git diff --cached --check` and the staged content before committing. Leave modified `hdl/cpuboard_cpld.v`, `hdl/tb_cpuboard_cpld.v` and all unrelated untracked files untouched. Do not use `git add .`.
3. Commit the documentation on `b_cosci_sim990_cru_tb`, recording accepted scope, prior local tests and no new code. An actual local hash is only known after the user returns it; do not fabricate it from the cloud history.
4. Verify main is still an ancestor, and review the branch diff. Integrate with a normal fast-forward-only merge when safe; do not force checkout, stash/reset unrelated work, or use an ordinary merge that could create unexpected conflict resolution. If Git refuses because of dirty paths or diverged history, stop and inspect; no workaround is assumed.
5. Keep the feature branch and source correction commits as provenance. Do not push or delete the branch automatically. Recheck worktree status and HEAD after integration. The two unrelated HDL edits must remain available unchanged.

The large main-to-branch source diff reflects the imported original versions of three files plus the correction/tests; it is not a newly written 4,699-line fix. Many remaining vendor dependencies are untracked, and this milestone does not silently import them. A separately reviewed full source import is necessary before claiming fresh-clone reproducibility.

Resume LP01 only after local commit/merge evidence is returned. Leave the current VCON process and sessions running throughout documentation and Git-only operations. Recheck process identity before future debugging; do not use historical PID 485964.

Attribution: Frederico Carlos Wilhelms, Dave Pitts, Texas Instruments, and Academia Co-scientist / Academia.edu (GPT-6.1 Sol; headless Linux cloud assistance). Local alpha evidence is user-reported; cloud checks and cleanup are independently performed and explicitly labeled.
