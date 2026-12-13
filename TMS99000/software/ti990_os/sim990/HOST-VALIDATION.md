# Alpha host validation — TI911 and LP01

Evidence through December 13, 2026, 00:20 UTC. Publication is being prepared under the user's 00:22 instruction; an actual documentation commit, LP01 branch push, main integration and main push must be established from Git output afterward. Local operation is user-reported; cloud tests are independently performed. This is not RP2040 acceptance.

## Current result and unresolved issue

**Accepted:** native VCON bytes reach LP01's host output stream; the unbuffered follow-up makes output visible while the host is running. **Not accepted:** automatic/unassisted LTS completion and return to SCI.

The user clarified the latest sequence: Enter on LTS, remaining in FOREGROUND, observation of an incomplete file, F1, return to SCI with no other visible message, then observation of complete output. This supersedes the earlier explanation that the partial snapshot was simply ordinary progress. It does not establish F1's meaning or prove a printer IRQ, scheduler, cancellation, flow-control or terminal root cause. Complete bytes/form feed alone do not prove normal OS request completion.

Preserve the running instance and evidence. Do not blindly resubmit LTS/IS/TGS, force an interrupt/fflush, or reboot. A future reproduction must observe pre-F1 foreground/request state before intervention.

## Alpha source history and tests

- `de64c9f`: original three-file CRU baseline; `95a8779`: TI911 effective-bit correction.
- `89db4aa`: prior host documentation, subsequently integrated/published to main by the user. The prior feature branch publication was also reported.
- `5766b18` on `b_cosci_lp01_candidate`: default-off LP01 adapter, nine patch paths plus frozen-driver fixture; 739 insertions.
- `6e12de2` on that branch: candidate printer stream unbuffered at attachment, tests/docs/binary-fixture attributes; six paths, 224 insertions. This is a separate commit from the protocol adapter.

Local normal and ASan/UBSan each passed 11,363 visibility assertions and 5 focused default assertions; 2,889 candidate-driver assertions, 22 real CPU IRQ14 vector entries and 1,619 steps in the harness; 970 default-baseline assertions; and 57,371 CRU checks per default/candidate build. Failures: zero. Full-main links, default preprocessed equality and tested-source hashes were verified. The harness's IRQ workspace/continuation is synthetic, not the actual DX10 dispatcher.

Cloud controls: pre-visibility implementation fails the new visibility harness as expected; eight nested-layout application/refusal cases pass. No production test hook was added. Inherited vendor format-overflow warnings persist. Cloud code/assistance commits are independent from alpha history and must not be merged/pushed as though they were alpha commits.

Alpha evidence beneath `$HOME/co-scientist-outputs/LP01 printer handoff checkpoint/`:

- `local-normal-20261212T223830Z`, `local-sanitized-20261212T223940Z` — initial candidate matrices.
- `local-visibility-normal-20qDtjUH/{visibility,regression}` and `local-visibility-sanitized-QSQpQZys/{visibility,regression}` — follow-up matrices. JSONs preserve compiler/source/baseline audits.

Default baseline trace SHA-256: `951dbc55243feb89b82f9fe1d232f014ffba6b954e2435c21aa7c5a8a21c81d1`.
Candidate trace SHA-256: `8deaaadf59b7a47f94423b12329c3be9d7e715e8b13aef0e0e4bd7ffb1c4c546`.

## Live protocol and buffering evidence

Actual linked LPDSR was recovered from preserved media; all 1,086 bytes matched the linked image (54 relocated words and 23 external fixups). Its ready gate and inversion/latch/strobe/ack protocol motivated the emulator adapter, not a guest patch. The fold test is bit `>0004` (SLA R0,14), not `>0002`.

Under the first candidate, the file remained empty while slot 7 PR0180/IRQ14 had accepted 3,439 bytes, all in FILE's write buffer. Generation and serviced markers were both 3440; these are not IRQ-delivery counters. Busy/pending/servicing/fault and the global IRQ request bitmap were zero in that snapshot. A read-only debugger dump contained two LOG STARTED records and two LTS inventories. On normal process exit, the 3,439-byte printer file matched the dump exactly:

`4d4162c856dd701a4c6e20ef2493fa2d6c607c1fc29b314b7ce2796b4b03a433`.

This proves that the empty-file observation was explained by buffering for those bytes. It does not retroactively establish that both foreground requests completed without user intervention.

The new unbuffered executable was built separately, not over the old binary:

- Path under the output root: `host-build-unbuffered-eZLCU8pm/sim990-lp01-unbuffered`.
- SHA-256: `87db16b1d571a915f43024c68d56c91e56f7ead6fadf0f8fe914b32f3c5e0e50`.
- Last verified process: PID `843255`; run directory `host-unbuffered-YsGni7Ux`. PID is historical and must be rechecked before future inspection.
- Explicit VCON IPL and warmstart completion reported. Native LDC LP01: PRINTER, >0180, IRQ14, ON, CODE8 Y. V0–V3 match >0100/>0120/>0140/>0160, IRQ10, ports 2000–2003.

Live file observations on that run:

| Observation | Bytes | Content |
|---|---:|---|
| Startup | 86 | LOG STARTED, visible while running |
| LTS partial | 633 | One header, ending mid-ST13; FOREGROUND reported |
| After user F1 and return to SCI | 1,732 | One header, ST01–ST39, guest timestamp and one form feed |

Final live file SHA-256: `22f538652c4575a18cae7ad815f1d97a0fd8cce0debb766b3ff4a470ce122126`.
Partial SHA-256: `dd2a387adca961e442e98b3efbdac6b4b127be87588719ee651eed6844ad2b0c`.

The printed December 12, 1989 date is guest time, not the observation date. ST01–ST39 are logical table entries, not 39 attached devices. Raw/readable exports and the evolving handoff remain outside the code repository in the user's output folder. Do not sweep private disk/RAM captures or executables into a source publication.

## Boot and output safeguards

VCON is secondary; TPSYS is primary. Native TGS TARGET DISK SYSTEM / SYSTEM NAME VCON, normal completion, clean stop and closed-disk FFFF verification precede exactly one VCON IPL. The flag is consumed; `b D0` selects no filename interactively and can boot TPSYS if the flag is 0000. An IGS/TGS status display alone is not a selector read. Do not manually patch alpha's selector.

Armed recovery copy: output-root `host-live-6qSsgu2U/system.dsk`; preserve it. Clone before boot and verify the clone's disk header/names/FFFF. Original `TI990 regen/host-reference-pristine` disk/config/snapshots were preserved and hash-verified. Candidate test runs used separate directories and output files.

Host Ctrl+E returns to the simulator monitor; `q` exits normally. This is distinct from SCI F1, whose role remains unverified. Use the proper primary/TPSYS mapping (>0060 printer) only for native selector recovery, then VCON's >0180/IRQ14 mapping. Do not overwrite either configuration or printer evidence; attachment uses write/truncate mode. Setup-failure handling preserves the old stream/device but cannot undo fopen's creation/truncation of an attempted destination.

Never run `make clean` as generic cleanup: it removes `*.out`/`*.trc`. Build all compilation units fresh with a consistent candidate macro and keep old/new executables separate. Unbuffered file visibility is not fsync-level persistence.

## Earlier host acceptance and open work

Previously confirmed: persistent native FRE001 privilege 0 and FRE002/FRE003 privilege 4 accounts, three authenticated SCI sessions plus initial SYSTEM, and successful unprivileged ST04 LTS to default TLF. Passcodes remain local. This does not establish all-session revalidation under the printer build or four concurrent foreground jobs.

Preserve recovery snapshots, including `system.before-account-setup-20261212T191832Z.dsk` SHA-256 `d3ef9c3f2737ee1fd51e9d8fa963780b839fb42eb7c0cd43a332e83e29c9684a` and `system.after-account-stall-20261212T201210Z.dsk` SHA-256 `85e293e15928c1b0adfcdf1bc414c772b6d534d6bff8248dee4b816372fe6f47`. Snapshot identity does not certify filesystem consistency. Raw RAM/disk captures may contain private account information; do not publish them by default.

Remaining: F1/foreground completion path, real DX10 end-request/timeout recovery and exhaustive IRQ/scheduling integration, SCI foreground 3-versus-intended-8, earlier TPSYS LUI-to-file wait, ST04 error 0004 cause, fresh-clone completeness, RP2040/SD and final IGS. DX10 I/O status 06 was verified as aborted/timed-out I/O; separate logging-assignment status 21 remains undecoded. Neither maps by assumption to an offline printer.

## Source/publication scope

Documentation and the two LP01 code commits may be published under the user's explicit instruction, with this unresolved status intact. Review exact staged paths; no blanket add/stash/reset/forced checkout/push, no branch deletion, no disk or executable commits, and no unrelated HDL/vendor-source import. Use the actual alpha remote and inspect fetch/history/ancestry before choosing integration. Stop on unexpected divergence, dirty-path conflict or remote rejection rather than forcing.

The existing vendor-source-completeness and license/provenance review is separate. Untracked required sources must not be deleted or silently included. These LP01 commits do not establish redistribution clearance or assign blanket GPL/MIT terms to historical third-party material. Remote synchronization is only confirmed after branch/main remote refs match the intended commits.

Attribution: Frederico Carlos Wilhelms; Dave Pitts; Texas Instruments; Ralph Benzinger (xda99); Academia Co-scientist / Academia.edu, GPT-6.1 Sol (headless Linux assistance). Tests and live evidence are explicitly scoped, not full fidelity/hardware certification.
