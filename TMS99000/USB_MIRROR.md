# Passive USB mirror: mux modifications

## Scope and result

Generated against your **current** `uploads/usb-mirror-implementation-inputs.tar.gz`, not the older whole-board archive. Only the live mux is modified; the firmware, terminal client, and panel client are unchanged.

**24 hardware-free tests completed successfully.** These include actual Linux PTY/subprocess comparisons of your uploaded mux, the modified mux with recording off, and the modified mux with recording on—both with and without TI-911 translation. Fault tests use simulated short writes, blocking writes, disk/fsync failures, queue overflow, and slow disk work. A separate compatibility check decoded the generated two-segment example using the existing interactive analyzer: 10 events, 6 payload rows, no structural findings.

This is host-side evidence only. No RP2040, serial device, firmware flashing, or live Tk display was used. The Tk rotation/status wiring was exercised with a fake Tk implementation in the headless test environment.

## Deliverables

- `usb-mirror-mux-update.tar.gz`: ready-to-copy source, tests, documentation, and an explicitly synthetic two-segment example.
- `usb-mirror-mux-changes.patch`: unified patch with paths relative to your project root.
- `usb-mirror-test-results.txt`: actual 24-test run output. Error messages labeled simulated/overflow/timeout are intentional fault-injection cases.
- `usb-mirror-sample-validation.json`: standalone validator results for the new generated example.
- `usb-mirror-patch/`: unpacked source tree, also available directly in this output folder.

### Files inside the update

| File | Change |
|---|---|
| `tools/ti990_mux.py` | Modified: opt-in recorder, accepted-write queue/retry/backpressure, rotation/status controls in the existing GUI, headless rotation signal. Existing framing and translation functions preserved. |
| `tools/ti990_usb_mirror.py` | New: bounded write queue and asynchronous single-writer recorder. |
| `tools/validate_usb_mirror.py` | New: read-only streaming validator, with no device access or replay. |
| `tools/make_synthetic_usb_mirror.py` | New: generate fabricated two-segment fixtures without hardware. |
| `tests/test_usb_mirror.py` | New: 24 host-side tests. |
| `tests/fixtures/original_ti990_mux.py` | Exact uploaded mux retained only for regression comparisons; do not use it as your new launcher. |
| `examples/synthetic-usb-mirror/` | Two generated JSONL segments and their session manifest. All traffic is fabricated. |
| `USB_MIRROR.md` | These installation/usage notes inside the package. |

## Install

Work in the directory containing `tools/`, `src/`, and `include/`. Save editor buffers first. The uploaded original `tools/ti990_mux.py` has SHA-256:

```text
4b553b54b360c50c31ef86cb1c3d1b3c4c2cde347f853937f7e4656b3ba73ec0
```

Check with:

```bash
sha256sum tools/ti990_mux.py
```

If it differs, you may have newer edits: review/merge instead of blindly replacing the file.

### Preferred: apply the patch

Use your existing local Git repository and create a development branch named **`b_cosci`**, instead of copying a separate backup. Replace `/path/to/` with the location where you downloaded the patch.

**First review `git status --short`.** Commit any existing changes you want included in the pre-mirror baseline, or stash unrelated changes before proceeding. A new branch points to the current commit; it does **not** snapshot uncommitted edits. Review what you stage rather than blindly adding build files or the entire project.

```bash
# From the project root:
git status --short
# Resolve existing changes as described above, then create the branch:
git switch -c b_cosci
# Equivalent older syntax: git checkout -b b_cosci

git apply --check /path/to/usb-mirror-mux-changes.patch
# Proceed only if the check succeeds:
git apply /path/to/usb-mirror-mux-changes.patch
git diff --check
git status --short
```

If `b_cosci` already exists, inspect it and use `git switch b_cosci` only if it is the intended development branch; do not force-reset it. Patch application changes the working tree but does not stage or commit the modifications. Review the diff, run the tests below, and then stage/commit only the intended USB-mirror files. Your previous branch retains the pre-mirror committed baseline.

Alternatively, unpack the update tarball into a separate review directory, compare its `tools/ti990_mux.py` with yours, and copy the four `tools/` files while working on `b_cosci` after establishing the committed baseline. Install the included tests/examples/documentation if desired. Do not replace the terminal/panel clients or rebuild/flash firmware for this host-only change.

Run the tests from the project root:

```bash
python3 -m unittest discover -s tests -p 'test_usb_mirror.py' -v
```

The code uses Python's standard library. Tk is needed only for the existing `--gui` option. The PTY/signal tests target Linux/POSIX, matching your Debian workstation.

## Your launch commands

Keep firmware loading separate. Recording and rotation never invoke `stty`, copy a UF2, reconnect USB, or send a guest command.

Start your mux with the existing flags plus the two recording options:

```bash
python3 tools/ti990_mux.py --port /dev/ttyACM0 --channels 10 --gui \
    --mirror --mirror-dir "$HOME/myti990-usb-mirror"
```

This preserves your current **translation-off** configuration: do not add `--ti911` unless you deliberately want the preexisting translation behavior.

Terminal and panel commands remain exactly as supplied:

```bash
python3 tools/ti990_term.py --port /tmp/ti990_tty1
python3 tools/ti990_panel.py --port /tmp/ti990_tty0 --lp-port /tmp/ti990_tty9
```

Without `--mirror`, no recording directory/files are created; the USB short-write reliability fix still applies.

### Rotation and status

- The existing mux GUI gains **Flush & rotate**, current segment, recording/error status, observed RX/TX counts, and file-buffered RX/TX counts. Counts labeled file-buffered do **not** claim fsync durability. Controls work without `--ti911`, including a one-channel configuration.
- The GUI callback only queues a bounded request. The USB/PTY owner inserts the rotation into observation order; a separate disk-owner thread performs file writes, flush/fsync, hashing, and manifest updates.
- Headless mode works by omitting `--gui`. Send `SIGUSR1` to the **confirmed mux PID** to request rotation, e.g. `kill -USR1 "$MUX_PID"` after setting that variable yourself. The signal handler sets a flag only; it does not take recorder locks or manipulate files. Signals can coalesce; the GUI queue retains individual accepted button requests.
- Excess rotation requests are refused visibly when the 16-entry control queue is full. A full recording queue is instead a capture failure, not a silently dropped record.
- Stop normally with Ctrl-C/SIGTERM and wait for the final status. Shutdown allows up to five seconds for disk finalization; a timeout is reported as incomplete. If encoded USB bytes remain unaccepted at shutdown, their count is reported and the session is not labeled clean. Unsent bytes are never fabricated as transmitted events.

## Recording behavior

- Each successful USB `os.read()` result is recorded **before** demux, translation, framebuffer handling, telemetry suppression, or human-readable logging.
- Each positive USB `os.write()` return records **only the accepted prefix**, exactly once. Unaccepted suffixes stay in order; `BlockingIOError`, interrupted calls, and zero acceptance leave the suffix queued. Scheduled TX channel and accepted wire-parser state are separate.
- The unsent TX queue defaults to **256 KiB**. PTY reads are paused before it fills; USB RX remains serviced. This is backpressure, not dropping pending requests.
- The recorder queue defaults to **4 MiB raw bytes / 2048 events**. Only one disk write/rotation is in flight in addition to this bounded queue. Options: `--tx-buffer-bytes`, `--mirror-queue-bytes`, and `--mirror-queue-records`.
- Recording errors disable further capture for that session, immediately write an error to stderr, and appear in the GUI. The live USB/PTY loop continues where the failure is solely in recording. There is no automatic reconnect or automatic retry that silently resumes incomplete evidence.
- Every run has a new UUID session ID. Existing `mirror_*.jsonl` files are scanned for the next unused number and opened exclusively, including on allocation races between independent sessions. No existing capture is truncated or appended to.
- Segment-close flush/fsync and incremental SHA-256 occur on the disk-owner thread. Manifests list closed segments in order with hashes and counts, stay incomplete until clean finalization, and use an atomic replacement plus directory fsync. Open/current filename is included for recovery context.
- Metadata includes the port, channel count, translation setting, session/segment identity, links, timestamps, and boundary RX/TX escape/channel state. Use `--mirror-revision YOUR_REVISION` to supply a source revision; otherwise it is explicitly `unspecified`. No environment or credential dump is collected.

## Durability and recovery limits

Open segments are flushed to the OS approximately every 0.5 seconds of writer progress, **not fsynced periodically**. Process termination can lose queued/buffered observations; a machine/power failure can lose more of the entire open segment. Only closed/fsynced segments have the stated durability, subject to the filesystem and storage honoring fsync. The live connection is not stalled waiting for a slow flush/hash; a sufficiently long stall fills the bounded capture queue and visibly ends capture instead.

After disk-full/write/fsync failure, writing a final error record or updating the manifest may itself be impossible. The last valid manifest remains incomplete when available. Recover complete JSONL records, inspect findings and offsets, and retain the original files. Error-manifest counters are snapshots at their last successful update, not a promise to count every later uncaptured byte. Current-process observed/rejected counters continue updating for the final stderr/GUI status.

The USB reliability fix deliberately does not redesign preexisting PTY-output handling, translation chunk boundaries, terminal emulation, or framebuffer semantics.

## Validate and inspect

```bash
python3 tools/validate_usb_mirror.py "$HOME/myti990-usb-mirror"
```

This scans the directory's mirror files and manifests and prints JSON. Exit status is 0 for no findings, 1 for findings—not a machine or guest-program success result. The validator checks strict Base64/counts, schema and identity, sequence/directional offsets/segment continuity, links and boundary records, UTC/monotonic timestamps, clean completion, manifest counts/order, and available SHA-256 hashes. It handles malformed/truncated records and manifests without throwing away earlier valid records. Nonregular files such as serial device nodes are not opened.

Select individual segments when needed:

```bash
python3 tools/validate_usb_mirror.py \
    "$HOME/myti990-usb-mirror/mirror_000001.jsonl" \
    "$HOME/myti990-usb-mirror/mirror_000002.jsonl" \
    --manifest /path/to/session_ACTUAL_ID.json
```

Partial selections are expected to produce missing-context/file findings. Optional `--output NEW_REPORT.json` writes a new report exclusively, refusing to overwrite an existing report. Computed hashes establish byte identity, not authenticity.

The JSONL and manifest field names match the existing interactive channel-session analyzer. ZIP the desired mirror files and their manifest to inspect them there. Human test IDs/observations stay in separate evidence exports; the recorder never pairs reads with writes, interprets silence or rotation as completion, assigns a machine outcome, or treats accepted host writes as firmware ACKs.

## Synthetic fixture

The included example has a doubled literal escape split between files in RX and a channel selector split between files in TX. It also includes NUL and payload longer than the console's 32-byte summary. Generate another example in a separate directory:

```bash
python3 tools/make_synthetic_usb_mirror.py ./synthetic-usb-mirror-demo
python3 tools/validate_usb_mirror.py ./synthetic-usb-mirror-demo
```

This generator never accesses a serial port. These are fabricated bytes and illustrative human-readable strings, not a recorded Hello World execution or readiness demonstration.
