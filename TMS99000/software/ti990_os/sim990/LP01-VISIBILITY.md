# LP01 opt-in host-file visibility follow-up

This follow-up changes only printer attachment when `SIM990_LP01_CANDIDATE` is defined. The candidate configures each newly opened real printer stream with `setvbuf(nfd, NULL, _IONBF, 0)` before stream I/O and before replacing an existing device. `DEV_NULL` is excluded. Setup failure closes the new stream, reports a bounded diagnostic, and leaves the existing device/adapter state and stream open. Default builds and non-printer attachments retain their existing behavior.

This eliminates stdio's delayed visibility for accepted printer bytes. It does not promise fsync-level durability, change guest data/CR/LF/form-feed handling, add forced guest interrupts, or live-update an already running binary. A write error remains an adapter fault rather than a successful acceptance. The existing `fopen(...,"w")` creation/truncation behavior remains: a failed setup cannot undo creation/truncation of the attempted destination, particularly if someone reattaches the same pathname. Use fresh printer destinations; do not reattach to evidence files.

## Live status after alpha application — December 13, 2026

Alpha committed the follow-up as `6e12de2` after local normal/ASan/UBSan checks. Startup logging and an LTS listing were visible in the file while the new host ran, confirming the visibility policy. However, the user observed LTS remain in FOREGROUND with partial output and then pressed F1; SCI and complete output were observed afterward, with no other visible message. **Unassisted request completion is not accepted, and F1 semantics/causality are unresolved.** See `HOST-VALIDATION.md`. This visibility change is not a complete fix for every printer/foreground path and is not storage-durability or RP2040 acceptance.

## Motivation and fixture provenance

Alpha's verified candidate stream accepted 3,439 bytes while its disk file remained empty. A read-only debugger dump contained two VCON LTS inventories and log-start records. The fixture `lp01-fixtures/LP01-live-buffer.bin` is reconstructed from that user-pasted capture, with exact length and SHA-256 verified:

`4d4162c856dd701a4c6e20ef2493fa2d6c607c1fc29b314b7ce2796b4b03a433`.

It contains logical ST01–ST39 entries per inventory, not 39 attached terminals. No passcodes are included.

## Offline test

From any directory, use the script's path and a **new** evidence directory:

```bash
python3 run_lp01_visibility.py --baseline-ref PRE_PATCH_COMMIT --output-dir /path/to/new-normal-evidence
python3 run_lp01_visibility.py --sanitize --baseline-ref PRE_PATCH_COMMIT --output-dir /path/to/new-sanitized-evidence
```

The optional baseline reference must exist in that checkout and identify the source before this change (alpha's LP01 candidate was `5766b18`). The runner resolves the repository-relative source path, including nested TMS99000 layouts. It requires Python 3 standard library, GCC and existing host link dependencies only. It does not access running emulators or boot guests.

The matrix tests default and opt-in builds. Candidate checks use actual attachment and CRU latch/strobe output, independent file descriptors and kernel file-size reads, **without flushing, seeking or closing the output stream to observe data**. It replays all 3,439 captured bytes plus all 256 byte values; covers successful replacement, deterministic setup failure on first attachment and replacement, retained old stream/state, NULL-sentinel exclusion, SERIAL isolation, and immediate /dev/full write failure. Failure injection exists only in the harness by replacing the setvbuf symbol at preprocessing time; no production test hook is added.

Both default/candidate full-main executables are also compiled/linked but not launched. Existing `run_lp01_candidate.py` must still be run normally and with `--sanitize`, using its frozen LPDSR fixture. The focused harness uses temporary files, including filenames/directories with spaces, not user disks.

## Credits

Frederico Carlos Wilhelms: project, alpha execution and live evidence. Dave Pitts: original simulator; Texas Instruments: machine/OS/driver; Ralph Benzinger: xda99 used in the driver investigation. Follow-up preparation/testing: Academia Co-scientist / Academia.edu, GPT-6.1 Sol. This note does not assign new license terms to vendor components.
