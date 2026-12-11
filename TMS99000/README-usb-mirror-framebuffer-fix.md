# Mux framebuffer follow-up

## Status

This is the follow-up to the initial passive USB-mirror update. The user reports that the display issue **appears fixed** after applying it. The initial mirror update and this correction should remain separate commits on `b_cosci`.

This document supplements the project's existing `README.md`; it does not replace it. The earlier `USB_MIRROR_FRAMEBUFFER_FIX.md` is the diagnostic/install note delivered with the fix and records what was known at that time.

## What changed

The mux previously fed its inspector only when `--ti911` was enabled. In the user's translation-off configuration, channel-1 screen bytes arrived over USB and were forwarded to the PTY, but the inspector model stayed empty.

`prepare_rx_payload()` now handles both RX dispatch paths. With `--gui`, it feeds the inspector regardless of translation mode. Without `--ti911`, it returns the received payload unchanged for PTY delivery. Headless raw mode, explicit translation, and panel passthrough retain their existing behavior.

Changed runtime file:

```text
tools/ti990_mux.py
```

Added regression tests:

```text
tests/test_mux_passthrough_inspector.py
```

The recorder helper, firmware, terminal client, and panel client are unchanged by this follow-up.

## Run

Keep the same translation-off launch command:

```bash
python3 tools/ti990_mux.py --port /dev/ttyACM0 --channels 10 --gui \
    --mirror --mirror-dir "$HOME/myti990-usb-mirror"
```

Terminal and panel commands remain:

```bash
python3 tools/ti990_term.py --port /tmp/ti990_tty1
python3 tools/ti990_panel.py --port /tmp/ti990_tty0 --lp-port /tmp/ti990_tty9
```

Do not add `--ti911` just to activate the inspector. No firmware rebuild or flashing is required. A new mux process needs fresh screen traffic; the fix does not replay previous captured bytes.

## Validation

```bash
python3 -m unittest discover -s tests -p 'test*.py' -v
```

The combined suite contains 30 host-side tests. The six new tests cover raw GUI inspection without altering output, unchanged headless raw mode, preserved translation, panel passthrough, split ANSI sequences, and all-byte preservation. These 30 tests succeeded during development; they should also be run locally before committing.

Offline processing of the user's capture preserved all 8,871 channel-1 bytes and populated the inspector model with the captured DX10 menu. This does not, by itself, establish physical terminal rendering or firmware correctness. The user's subsequent report that the issue appears fixed is recorded as an operational observation, not a comprehensive validation claim.

## Commit this already-applied fix

Do not re-extract the original mirror update over the follow-up. First confirm the initial update is committed, that you are on `b_cosci`, and that no unrelated staged changes would enter this commit:

```bash
git branch --show-current
git status --short
git log -2 --oneline
git diff --cached --stat
```

Download this README, `CHANGELOG-usb-mirror-framebuffer-fix.md`, and `COMMIT_MESSAGE-usb-mirror-framebuffer-fix.txt` into the project root. The message file is input to Git; it need not be tracked.

Stage only the intended follow-up files:

```bash
git add tools/ti990_mux.py \
    tests/test_mux_passthrough_inspector.py \
    USB_MIRROR_FRAMEBUFFER_FIX.md \
    CHANGELOG-usb-mirror-framebuffer-fix.md \
    README-usb-mirror-framebuffer-fix.md

git diff --cached --check
git diff --cached --stat
git diff --cached
python3 -m unittest discover -s tests -p 'test*.py' -v
```

Review the staged diff and test result before committing. Staging the named files does not remove unrelated files already staged, so inspect the entire cached diff.

```bash
git commit -F COMMIT_MESSAGE-usb-mirror-framebuffer-fix.txt
```

No Git command has been run on the user's workstation by Co-scientist; the commands above are for the user to execute locally. See `CHANGELOG-usb-mirror-framebuffer-fix.md` for the change record and `USB_MIRROR_FRAMEBUFFER_FIX.md` for the original detailed diagnosis.
