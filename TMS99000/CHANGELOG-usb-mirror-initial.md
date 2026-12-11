# USB mirror changelog

## Initial passive recorder update — 2026-12-11

Baseline: `usb-mirror-implementation-inputs.tar.gz` supplied from the current TMS99000 checkout. Intended development branch: `b_cosci`.

### Added

- Opt-in USB JSONL recording with `--mirror` and configurable `--mirror-dir`.
- Separate received and host-OS-accepted byte observations, preserving complete Base64 payloads, per-direction offsets, timestamps, and session-wide event sequence numbers.
- Bounded asynchronous recording queue and a single disk-owner thread, keeping file writes, fsync, hashing, and manifest work outside the USB/PTY loop.
- Exclusive sequential segment creation, new UUIDs per session, linked rotation metadata, decoder boundary state, and SHA-256/count manifests.
- Recording/error status and a queued **Flush & rotate** button in the existing mux GUI, plus flag-based `SIGUSR1` rotation for headless operation.
- Visible capture failures and incomplete-session reporting for queue overflow, write/fsync errors, and shutdown timeouts.
- A read-only streaming validator, a fabricated two-segment fixture generator, examples, usage documentation, and 24 hardware-free tests.

### Changed

- Replaced unchecked USB writes with an ordered bounded queue that retains unaccepted suffixes and retries short, blocked, interrupted, or zero-acceptance writes.
- Applied PTY-read backpressure before the encoded USB queue fills.
- Distinguished scheduled TX channel state from channel/escape state actually accepted by USB writes.

### Preserved

- Existing channel framing, translation behavior, terminal client, panel client, and firmware sources.
- Recording remains opt-in; rotation does not send guest commands, replay bytes, reset USB, or flash firmware.
- Accepted host writes are not firmware acknowledgments. No automatic request/output pairing or guest-success assessment is performed.

### Validation

- All 24 host-side tests succeeded in the development environment, including real Linux PTY comparisons against the uploaded original with recording and translation on/off.
- Clean patch application and a test rerun on the applied source tree succeeded.
- The user installed the update on `alpha` and independently ran all 24 tests successfully in 3.922 seconds.
- The subsequent live capture contained structurally consistent, manifest-matching received bytes for both panel and terminal channels. This does not establish downstream PTY delivery or physical screen rendering.

### Known issue at this commit

The mux inspector still inherits the preexisting `--ti911` gating: `--gui` alone does not feed its framebuffer when translation is off. The separate follow-up `usb-mirror-framebuffer-fix.tar.gz` / `.patch` addresses that condition while preserving raw PTY output. **That follow-up is not part of this initial commit.** The reported blank physical terminal remains a separate downstream diagnostic question.
