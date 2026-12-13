# myTI990 — consolidated changelog

This file replaces the competing current-context changelogs for the USB recorder, inspector follow-up, and VDT batch. It records development stages, **not verified local Git commit order or commit IDs**. Earlier “pending” states below belong to their dates/stages; current operating and cleanup boundaries appear first.

## 2026-12-12 — Canonical context consolidation

- Consolidated the twelve supplied README, NOTES, CHANGELOG, and commit-message variants into one current set of four files for `TMS99000/`.
- Preserved the original project/build information, initial recorder history, separate inspector correction, VDT trace/correction, later build evidence, and operating milestone.
- Replaced stale current-status claims with dated history. Kept recorder/inspector, firmware correction, and production diagnostic retirement distinct.
- Qualified the original “clean-room” and “full ISA” claims; kept the softCPU allocation description from becoming a whole-system claim. Preserved instruction-family intent, reference pointers, and attribution obligations.
- Added a source-to-destination merge map and selective local documentation commit instructions. The current commit-message template covers this documentation merge, not unseen source changes.
- Documentation checks only for this consolidation: no fresh runtime test, target build, flash, workstation Git commit, push, or main-branch merge.

## 2026-12-12 — Reliable-VDT report and production-cleanup candidate

- Recorded the user's report that VDT operation is reliable following the correction and that REGEN resumed. This is not guaranteed regression validation or full TI-911 conformance.
- Prepared separate production cleanup removing temporary CRU tracing, trigger, trace commands, and CPU logging hooks while retaining the corrected VDT, architectural traps, interrupts, and original monitor/panel route.
- Prepared an alternative final VDT-only patch for a compatible original untraced mainline base; verified byte-identical final mux/header output across the two routes.
- Passed 14 production functional C scenarios; the preserved diagnostic path still passed 15. The omitted production case tested the retired tracing feature. Each path retained 10,000 interior reference operations, two renderer checks, ASan/UBSan, and existing CPU/MMU/DS10/RTC host tests.
- Actual workstation cleanup application, fresh target build, exact RAM recovery, and main-development reconciliation remain unverified here. Protect the separate unresolved XMA/ALGS/BRM live investigation; no reset/reflash for housekeeping.
- At the user's explicit request, deleted 27 uploaded raw mirror files and 15 session manifests after inventory: 1,853,259,843 bytes. Retained processed evidence, extracted trace, source/media archives, and synthetic decoder fixtures. Complete original-stream replay is no longer possible.
- Updated the separate technical manuscript through this milestone. Full-project paper target is approximately December 22; standalone versus addendum remains open.

## 2026-12-11 — Corrective target build and subsequent operating report

- The user supplied successful corrective patch application, whitespace check, native self-tests, and Pico SDK target build from alpha at 19:39 UTC.
- Target sections: text 112,072; data 0; BSS 233,504 bytes. Relative to the diagnostic build, text decreased 168 and BSS increased exactly 512 bytes. This is not a runtime-free-SRAM measurement.
- Later the user reported no remaining VDT symptom and resumed REGEN; the December 12 reliable-operation report supersedes the earlier uncompleted-acceptance status.
- Repository-wide status included HDL outside the software task. Untracked diagnostic includes also required separate review. No blind repository-wide staging or merge was authorized.

## 2026-12-11 — Corrective VDT candidate

- Separated latch loading, old-cell readback, display strobing, and cursor motion. Readback leaves the loaded output latch intact until a later strobe.
- Made both bit-8 values strobe without advance; implemented bit-10 set/reset as decrement/increment rather than erase.
- Expanded four VDTs from 1920 to 2048 logical cells each, adding 512 bytes total while retaining 1920 visible cells. Hidden cells remain readable/writable without invalid ANSI positions; decrementing 1920 reaches 1919.
- Chose explicit 11-bit modulo-2048 wrapping rather than duplicating the reference's extra sentinel/guard allocation. Differential comparison stays within interior addresses.
- Explicitly positioned each visible host glyph to avoid stale cursor-cache and delayed-autowrap assumptions. Preserved existing presentation/control behavior outside the correction's scope.
- Passed 15 corrective C scenarios, all six repaired mismatch cases, 10,000 compiled-reference interior operations, two renderer checks, ASan/UBSan, and existing host self-tests.
- The full-screen fixture repeats captured opcodes with test-supplied source progression; it does not replay unrecorded guest control flow.
- The incremental correction changed only `include/ti990_mux.h` and `src/ti990_mux.c` and retained tracing at this stage. Target build and live acceptance were then pending; later entries record their evidence separately.

## 2026-12-11 — Live CRU mechanism established

- The user built/ran diagnostic firmware and supplied an automatically triggered 256-event window from session `17199e15b9364a6eafe03aa7b02154d5`, selected segments 12–14.
- Verified the closed selected-segment hashes/counts and continuity before later deletion. Segment 14 contained only a start record; the overall session was not cleanly ended and earlier segments were outside that selection.
- Identified the actual eight-bit `SBO 10` / `LDCR *R7,8` / `STCR *R7,8` / `SBO 8` sequence: three defective cursor advances for two emitted spaces, followed by an ignored strobe.
- Matched all 53 retained firmware transmit bytes to one USB span and replayed all 256 retained callbacks against the identified defective source.
- Retained the cursor-1920 boundary interaction for correction tests. Established the local mechanism without asserting global CPU/transport correctness or an already validated fix.

## 2026-12-11 — Temporary diagnostic tracing and initial establishment

- Established incomplete erasure at the recorded USB boundary and reproduced remnants offline. Compared callbacks with the bundled Dave Pitts reference and found six targeted mismatches.
- Recorded user confirmation of `ti990_src.tar` as running source and matching mux/UART/main files against the focused snapshot. Source identity was not independent binary readback.
- Added a 256-event channel-1 CRU ring with PC/opcode context (including extension-word/X context), bit/value, word select, cursor/latch states, transmit submissions, gap-pattern trigger, 32-event tail, instruction-boundary pause, and channel-0 dump commands.
- Preserved defective VDT behavior for observation. Passed 17 diagnostic host checks, exact-baseline patch checks, and existing CPU/MMU/DS10/RTC self-tests.
- At preparation, target build, SRAM/stack review, and live capture were pending. The later user-run trace and corrective results are separate stages above. Transmit submissions were not treated as USB acknowledgments.

## 2026-12-11 — Inspector follow-up, separate from the initial recorder

- Fixed the inherited `--ti911` gating of GUI inspection through `prepare_rx_payload()` in both RX dispatch paths.
- With translation off, the GUI now observes received screen bytes while PTY payload is unchanged. Preserved headless raw mode, explicit translation, channel-0 panel passthrough, recording, and accepted-write accounting. Firmware and terminal/panel clients were unchanged.
- Added six inspector tests, bringing the recorded Python suite to 30. All 30 passed during development.
- Offline processing preserved all 8,871 captured channel-1 bytes and populated the menu model. The user reported the display issue appeared fixed; neither observation proves a separate physical-terminal root cause or full firmware readiness.
- The initial recorder and inspector correction were intended as separate commits. Do not overwrite the follow-up by reinstalling an older recorder package.

## 2026-12-11 — Initial passive USB recorder

- Added opt-in `--mirror` / `--mirror-dir`, binary-safe JSONL payloads, per-direction offsets, timestamps, session-wide ordering, exclusive sequential segments, session UUIDs, linked rotation/decoder state, and SHA-256/count manifests.
- Kept file writes/fsync/hashing/manifests outside the USB/PTY loop through a bounded asynchronous queue and single recording-owner thread. Reported queue overflow, I/O/fsync failures, and incomplete shutdowns explicitly.
- Added queued GUI **Flush & rotate** and flag-based `SIGUSR1` rotation. Rotation does not send guest commands, replay output, reset USB, or flash firmware.
- Replaced unchecked writes with ordered bounded retries of unaccepted suffixes and PTY-read backpressure. Distinguished scheduled from accepted TX framing state.
- Added a read-only streaming validator, synthetic rotated fixtures, usage/examples, and 24 hardware-free tests including Linux PTY comparisons with recording/translation on and off. Patch application/rerun passed; all 24 also passed on alpha.
- Preserved firmware, terminal/panel clients, and existing framing/translation. OS-accepted TX is not firmware acknowledgment; no automatic guest-success inference was introduced.
- The inspector still inherited `--ti911` gating at this initial stage. The separate follow-up above fixes it; that known issue is not the current intended behavior.

## Acknowledgment and environment

Consolidated with **Academia Co-scientist / Academia.edu**, **GPT-6.1 Sol**, in remote headless **Linux x86_64**; **Python 3.14.4**, **GCC/cc 15.2.0**, **Git 2.53.0**. Historical host checks and user-supplied workstation/target observations are distinguished above; they were not all rerun during this documentation consolidation.

Credit **Dave Pitts** for the bundled TI-911 reference. Preserve original authorship, copyright notices, licenses, and other contributors' credits. AI acknowledgment does not imply endorsement or hardware certification.

## December 13, 2026 — sim990 source tracking and licensing caveat

- Complete the reviewed local sim990 build-source tracking after the committed
  LP01 work; preserve existing functional changes and all original notices.
- Reinforce the root/project README disclaimer: no third-party ownership or
  relicensing authority is claimed; no new license assigned to affected code.
- Retain scope-labeled Hercules QPL/copyright, SIMH console permission/warranty/
  name-use, and later sim990 MIT reference texts. Seeking author clarification/
  permission; no additional authorization claimed.
- A simple email notification may request exclusion under the voluntary policy;
  this is not permission or a substitute for license compliance.
- No live executable/media change, merge, push, or deployment by this import.
- Prepared with Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
- Cite QPL 1.0 section 3(a) for copyright-notice preservation only, not as a
  GPL relicensing/compatibility exception or interim permission; retain direct
  authorization efforts and voluntary exclusion on a notification email.
