# USB mirror changelog — framebuffer follow-up

## Feed the mux inspector independently of translation — 2026-12-11

Follow-up to the initial passive USB-mirror update on branch `b_cosci`.

### Fixed

- Removed the inspector's unintended dependency on `--ti911`. With `--gui` and translation off, received per-channel payload now feeds the framebuffer while being forwarded unchanged to the PTY.
- Applied the correction in both receive-dispatch paths: a channel-selector transition and the end of a received USB batch.
- Centralized that behavior in `prepare_rx_payload()` to keep the two paths consistent.

### Preserved

- Raw PTY payload bytes when translation is off, including all byte values.
- Existing TI-911 translation behavior when explicitly enabled.
- Headless raw-mode behavior and channel-0 panel passthrough.
- USB recording, write accounting, framing, channel numbering, and rotation behavior.
- Firmware, terminal client, and panel client: no changes.

### Added

- Six inspector-specific regression tests in `tests/test_mux_passthrough_inspector.py`.
- Follow-up usage and validation notes in `README-usb-mirror-framebuffer-fix.md`.

### Evidence and validation

- The supplied live capture had valid hashes and continuity and contained 8,871 channel-1 payload bytes, including ANSI screen updates and the DX10 command-group menu. This localized the confirmed inspector problem downstream of USB reception.
- All 30 host-side tests succeeded during development: the original 24 recorder/PTY tests plus six inspector tests.
- Offline processing of the uploaded channel-1 payload through the corrected raw GUI path preserved all 8,871 bytes and populated the inspector model with the captured menu. No bytes were sent to a device or PTY for that check.
- After applying the follow-up, the user reports that the display issue **appears fixed** on the workstation. This is a user-reported operational observation, not an independently observed physical-GUI test or a broader firmware/readiness assessment.

### Diagnostic scope

The original USB mirror does not record PTY writes or terminal stdout. The confirmed code defect explains why the inspector remained empty with translation off. The earlier terminal-display symptom was not independently localized; do not infer a separate proven terminal root cause from the capture or from the reported resolution.
