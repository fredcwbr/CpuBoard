# sim990 host: TI911 CRU correction and opt-in LP01 adapter

This directory contains Dave Pitts's TI-990 host simulator, the bounded TI911 `TB` address correction, and an opt-in printer adapter investigated with Texas Instruments DX10 VCON. This README supplements the vendor `README.txt`; it does not replace vendor attribution or licensing.

## December 28 — W1 cloud capacity and LP lifecycle

The maintained host now has **48 total slots including CI/CO**, distinct `p1`/`p01` → `LP01` through `p99` → `LP99` attachment identities, reciprocal LP-related CRU reservations, bounded monitor enumeration and candidate-only pending-IRQ cleanup after successful printer replacement. Bare `p` remains legacy `PR`, not an alias for `p1`. See [W1-CAPACITY.md](../../../W1-CAPACITY.md) for the current source pins, executable checks, retained failures and target gates; the historical sections below are not current acceptance receipts. No new detach command, mux48, native shared decoder, RP2040 deployment or pristine promotion is included. Original notices remain controlling; assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol.

## LP01 End-of-Print Native Driver Modification (`lp01-native-eoj/`, Option A)

The guest-side DX10 `LP01` end-of-print driver and `OQ$COPY` worker extensions (`LP01 driver end-of-print handling/native-eoj`) are included at [lp01-native-eoj/](lp01-native-eoj/):

- **Default-off safety:** With `ENABLE = 0`, `D300C` and `OQ$COPY` produce byte-identical legacy `lp01.out` output.
- **Option A (`lp01-framed-eoj/1`):** When enabled (`option_a.py`), `D300C` (gated on `LP01` `CB == >09F6`) DLE-escapes ordinary `DATA` (`>10` → `>10 >10`) and emits explicit lifecycle frames for `OPEN >00` (`10 4F 0D 0D`), `Write EOF >0D` (`10 45`), and `CLOSE >01` (`10 43 0D 0D 10 5A`). `OQ$COPY` hooks live DX10 BS SEQ EOF (`>0030` at `>0B04`) and device EOF with dynamic output LUNO wildcard (`>FFFE`) gated by `D300C`.
- **Host spooler companion:** Pairs with [**`lprip`**](https://github.com/fredcwbr/lprip) (`--native-mode framed-eoj`) for automatic, lossless report separation and IBM 1403 PDF rendering without silence timeouts or six-FF payload collisions.

## Current status — December 13, 2026

**LP01 byte transfer and live host-file visibility are demonstrated. Automatic foreground/request completion is NOT accepted.** In the latest test, LTS remained in FOREGROUND with partial output; the user pressed F1, returned to SCI with no other visible message, and subsequently observed the complete listing. F1 semantics and causality remain unresolved. Complete bytes/form feed must not be represented as proof of unassisted request completion.

Alpha code commits on `b_cosci_lp01_candidate`:

- `5766b18` — default-off LP01 parallel adapter, frozen-driver and IRQ tests.
- `6e12de2` — unbuffered opt-in printer attachment and visibility/failure tests.

The prior TI911 correction `95a8779` and documentation `89db4aa` were integrated into `main`; publication of `main` at `89db4aa` and `b_cosci_sim990_cru_tb` was user-confirmed on December 12. Publication/merge of the newer LP01 commits is a separate operation: see actual Git refs and returned command output, not this preparation-time note. Cloud commit IDs are independent from alpha's history.

## TI911 correction and earlier accepted host scope

DX10's shared scanner uses interior CRU bit addresses such as >011E. `testbit()` resolves effective VDT911 bit addresses in attached 16-bit windows and calls `v911tb_bit()`. Guest R12, signed displacement semantics, the legacy driver entry, and ready/interrupt side effects are preserved. Other device decoders are not generalized.

Previously confirmed: native VCON one-shot boot/warmstart, account persistence, ST01's initial SYSTEM session and concurrent authenticated ST02 FRE002/ST03 FRE003/ST04 FRE001 sessions. An ordinary unprivileged ST04 LTS to the default terminal local file (TLF) succeeded. This is not four simultaneous foreground jobs, a retest of all sessions under the new printer binary, or RP2040 acceptance.

## Opt-in LP01 behavior

Define **`SIM990_LP01_CANDIDATE` consistently for every simulator compilation unit**. Normal builds keep the prior behavior. The host adapter was derived from the actual linked LPDSR, not a guest patch:

- Parallel ready status, inverted data recovery, LDCR latch, matching low/high strobe and per-device acceptance state.
- Initial-ready/completion IRQ generation and acknowledgment bookkeeping.
- Accepted data bytes, including CR/LF/form feed/high bits, are preserved without host newline conversion.
- The follow-up configures real candidate printer streams unbuffered at attachment, before I/O. NULL-sentinel and non-printer streams are excluded; setup failure does not replace the prior device/stream.

These are explicitly chosen emulator policies, not claims of exact printer timing or full hardware fidelity. Mixed printer/non-printer IRQ sharing is unsupported. Unbuffered output provides prompt file visibility, **not fsync-level storage durability**. Existing `fopen(...,"w")` truncation remains: use fresh output paths, never attach over evidence.

## Tests

From this directory, use new evidence directories:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 run_lp01_visibility.py --baseline-ref 5766b18 --output-dir /new/path/visibility-normal
PYTHONDONTWRITEBYTECODE=1 python3 run_lp01_visibility.py --sanitize --baseline-ref 5766b18 --output-dir /new/path/visibility-sanitized
PYTHONDONTWRITEBYTECODE=1 python3 run_lp01_candidate.py --fixture lp01-fixtures/LPDSR-linked.bin --output-dir /new/path/driver-normal
PYTHONDONTWRITEBYTECODE=1 python3 run_lp01_candidate.py --sanitize --fixture lp01-fixtures/LPDSR-linked.bin --output-dir /new/path/driver-sanitized
```

The fixture paths above refer to alpha's installed LP01 package; supply the preserved external LPDSR fixture path in a checkout where it is not installed. The baseline reference is the alpha pre-visibility commit; use the appropriate available pre-change reference in a different repository. The scripts compile temporary test executables and do not boot guests or attach to live processes. Source hashes and input preservation are recorded.

Alpha normal and ASan/UBSan each passed:

- 11,363 focused candidate visibility checks and 5 focused default checks, zero failures.
- 2,889 frozen-driver candidate assertions, 22 actual harness IRQ14 vector entries, 1,619 steps; 970 baseline assertions.
- 57,371 CRU regression checks in each default/candidate build.
- Default preprocessed-source equality, full default/candidate executable links and tested-source hashes.

The IRQ workspace/continuation in the harness is synthetic; it is not reconstructed DX10 dispatcher context. Cloud controls also include the expected failure against the old buffered implementation and eight scoped patch-application/refusal cases. Inherited vendor format-overflow warnings remain. See `HOST-VALIDATION.md`, `LP01-CANDIDATE.md`, `LP01-VISIBILITY.md` and `LP01-BASELINE.md` for scope and evidence.

## Operating safeguards and remaining work

- VCON is the intended guest image. `ti990-10.rom` is the CPU boot ROM; `system.dsk` is the host disk container, not a guest-image name.
- Native TGS SYSTEM/VCON arms a one-shot `FFFF` selector. Stop cleanly and verify the closed disk before one IPL; the selector is consumed and a later blind boot can select primary TPSYS. Do not manually patch alpha's selector.
- Preserve the armed recovery disk and old outputs; clone to fresh run directories for controlled boots.
- Host Ctrl+E returns to `:`; `q` exits. SCI F1 has **not** been assigned a confirmed meaning in this investigation.
- LTS TERMINAL NAME blank selects the inventory; OUTPUT ACCESS NAME LP01 requests printer output, blank selects TLF. Do not repeat jobs/IS/TGS to hide a foreground wait.
- Do not run `make clean`: the supplied Makefile removes `*.out` and `*.trc`. Build every unit fresh in a separate temporary directory and link a separately named executable; never mix objects with different Device ABI/macro settings.
- Foreground/request completion, error/timeout recovery, SCI foreground 3-versus-intended-8, repeated/concurrent jobs, RP2040/SD and final IGS remain open. Status 06 was identified as aborted/timed-out I/O; the separate TPSYS logging-assignment status 21 remains undecoded.

Many vendor sources/headers/makefiles/ROMs were untracked in alpha's reviewed layout. Required local dependencies enabled the builds; fresh-clone completeness is not established by these LP01 commits. Preserve them and unrelated HDL/other CPU work. Vendor-source import, attribution/license review and redistribution questions remain separately reviewed work, not an invitation to `git add .`, push all branches, or assign blanket license terms.

## Attribution and assistance

Dave Pitts: sim990. Texas Instruments: TI-990/DX10/LPDSR. Frederico Carlos Wilhelms: integration, native configuration, execution and alpha evidence. Ralph Benzinger: xda99 used in the driver investigation. Academia Co-scientist / Academia.edu, GPT-6.1 Sol: assisted analysis, bounded implementation, tests and documentation in a headless Linux cloud environment. Cloud tests, user-reported alpha outcomes, and pending hardware acceptance are explicitly distinguished; no passcodes or private RAM/disk captures are included here.

## SYS300 shared main-runtime launcher & capture (v1.2)

- `sim990-pristine.sh` (v1.2): Reusable SYS300 launcher supporting `--launch` (default), `--check`, `--history`, and `--help`. Reads `CURRENT-BASELINE.json` and coordinates `lprip` + the main-primary monitor without autobooting.
- `session_runner.py` (v1.2): Coordinated monitor + owned `lprip` runner. Verifies `LP01-restart-isolated-spool.py` and `sys300_capture.py` hashes, runs preflight/launch safety checks, fingerprints `system.dsk` before/after, and records per-session start/stop/end receipts.
- `sys300_capture.py` (`CAPTURE_API = 1`): Monitor recording library that creates/validates private (`0700`) session directories under `runtime/sessions/session-<UTC>` and writes exclusive (`O_EXCL`) JSON receipts.
- `test_capture.py`: Host regression tests for `sys300_capture.py`.
- **DS300 `system.dsk` geometry (SOLVED):** `system.dsk` is extended to `815` cylinders (`241,813,776` bytes, `cyls = 815` in header) so `SVS SHORT=NO` probing diagnostic cylinder `814` does not trigger `Invalid cylinder: 814` / `CONTROLLER ERRORS : 18` in `simdsk.c`.
