# Diagnosis: live RP2040 capture and blank mux inspector/terminal

## Findings

The uploaded session `0b4781549b584b60872a98ef73a8e17e` contains **real channel-1 screen traffic received by the host mux**, not only panel updates. Both JSONL files match their manifest SHA-256 values. The analyzer found no structural findings: sequence numbers, directional offsets, segment continuity, Base64 lengths, manifest counts, and completion metadata agree under these checks.

This establishes reception at the mux's USB boundary. The recorder does **not** observe delivery into each PTY or rendering in the terminal process, so it cannot alone prove or disprove a downstream terminal-display failure.

| Decoded payload | Bytes |
|---|---:|
| RP2040 → host, channel 0 (monitor/panel stream) | 4,521 |
| RP2040 → host, channel 1 (terminal) | 8,871 |
| RP2040 → host, channels 2, 3, 4 | 14 each |
| RP2040 → host, channel 6 | 1 |
| Host → RP2040, channel 0 | 22 |
| Host → RP2040, channel 1 | 3 |

These are decoded payload counts, excluding mux selectors. Raw totals are 13,473 received USB bytes and 29 bytes accepted by host USB writes. The manifest declares zero rejected/unwritten bytes. Those write observations are not firmware acknowledgments.

## What arrived on channel 1

Screen content includes:

- `TEXAS INSTRUMENTS`: events 1997–2013, RX USB offsets 3198–3214 inclusive, starting `2026-12-11T17:03:23.087622Z`.
- `DX10 "TPSYS`: events 2023–2033, RX offsets 3224–3234 inclusive.
- `WARNING:` followed by `SYSTEM IS NOT INITIALIZED:` in the reconstructed channel stream; `WARNING:` starts at event 4091, RX offset 7182, `17:05:02.529784Z`.
- A DX10 3.7.0 command-group menu, including `/DEV`, `/FILE`, `/PDEV`, `/SMAIN`, and `/SOP`, around `17:05:58Z`.
- `[]` at events 8430–8431, RX offsets 12775–12776 inclusive, around `17:05:59.085Z`.

The incoming channel-1 data uses **ANSI/VT102 cursor-position/clear sequences**. Offline reconstruction with the existing framebuffer parser produces this final nonblank content (blank lines omitted here):

```text
01:                        T E X A S   I N S T R U M E N T S
02:                        D X 1 0   S Y S T E M   3 . 7 . 0
06:                    SELECT ONE OF THE FOLLOWING COMMAND GROUPS
08:                           /DEV   - DEVICE OPERATIONS
09:                           /FILE  - FILE OPERATIONS
10:                           /PDEV  - PROGRAM DEVELOPMENT
11:                           /SMAIN - DX10 MAINTENANCE
12:                           /SOP   - DX10 OPERATION
24: []
```

This is a reconstruction of captured bytes, not proof of what your physical terminal displayed, guest correctness, or a completed readiness milestone. No bytes were transmitted or replayed to hardware during this analysis.

The host's three channel-1 payload bytes were `9C 21 0D`, observed in separate accepted writes at `17:05:00.250899Z`, `17:05:00.457098Z`, and `17:05:57.514671Z`. These observations are not automatically paired with any received screen output.

## Confirmed inspector defect

The session configuration records `translation_mode: "off"`, matching your launch command without `--ti911`.

In both the uploaded original mux and the first mirror-enabled version, `fbs[channel].feed(raw_out)` was inside an `if args.ti911` branch in **both** receive-dispatch locations. Therefore:

- `--gui` creates the inspector, but does not by itself feed it incoming screen data.
- With translation off, received channel-1 payload is still passed unchanged to its PTY, while the inspector stays empty.
- This was preexisting behavior that the mirror update preserved. I should have separated passive inspection from translation for your usage.

**Do not add `--ti911` merely to activate the inspector.** The capture already contains ANSI screen output, and enabling translation changes the processing path unnecessarily.

The attached narrow fix feeds the inspector when `--gui` is active, independently of `--ti911`, while preserving the exact PTY payload when translation is off. Both receive-dispatch paths use one helper. Headless raw mode remains unchanged, and the mirror recorder/writer are unchanged.

## Terminal symptom remains a separate downstream question

The confirmed inspector condition does **not**, by itself, explain a blank terminal: in raw mode the original code already writes these received ANSI bytes to `masters[1]`. The capture is upstream of that write and of the terminal process.

One related possibility: if you clicked **Redraw PTY** while the inspector was empty, the existing button could write a blank inspector image to the terminal. Such host-generated PTY output is not USB traffic and is not present in the mirror. This is a possibility, not an observed action. The fix gives that existing button an updated framebuffer to draw.

If the terminal is still blank after the fix, collect this non-consuming process/endpoint information **while the symptom is present**:

```bash
ps -eo pid,ppid,tty,args | grep -E '[t]i990_(mux|term|panel)\.py'
readlink -f /tmp/ti990_tty1
# If fuser is installed:
fuser -v /tmp/ti990_tty1
```

Check for stale or duplicate mux instances, a terminal attached to an old PTY after symlink replacement, or additional readers of channel 1. The mux itself retaining its slave descriptor is expected; an extra independent reader can consume bytes intended for the terminal. Do not start `cat`, `screen`, picocom, or another terminal on the same PTY just to inspect it. No serial-port probe or firmware reflash is needed for this check.

Also report whether you clicked **Redraw PTY**, what the terminal's bottom status line says, and the exact mux/terminal commands currently running.

## Install the narrow fix

This update is **against the already-installed mirror-enabled mux**, not the pre-mirror original. It changes only `tools/ti990_mux.py` and adds one regression-test file and this note. Keep your existing `tools/ti990_usb_mirror.py` and validator.

On your existing `b_cosci` branch, review/stage/commit the first mirror update before applying this follow-up so you retain both states. A branch alone does not preserve uncommitted edits.

Download **only** `usb-mirror-framebuffer-fix.tar.gz` (if the workspace download is an outer ZIP, extract this tarball from it first). From `~/C/CpuBoard/TMS99000`:

```bash
git status --short
git branch --show-current
# Review and commit existing mirror changes first if needed.

tar -tzf /path/to/usb-mirror-framebuffer-fix.tar.gz
# After checking the contents:
tar -xzf /path/to/usb-mirror-framebuffer-fix.tar.gz
python3 -m unittest discover -s tests -p 'test*.py' -v
```

Alternatively apply `usb-mirror-framebuffer-fix.patch` using `git apply --check` followed by `git apply`. Use **one** installation route, not both. If you have edited the mux since the first update, review/merge rather than overwriting it.

Keep the same launch flags: `--gui --mirror --mirror-dir ...`, without `--ti911` unless deliberately testing translation. Stop the old mux cleanly before launching the updated one; this replaces the mux process/PTYs, not the firmware. It will not recover past bytes from the live device; a newly started inspector needs fresh screen traffic or an intentional guest-side redraw. The captured screen above is offline evidence, not something the fix replays.

The follow-up was tested with the original 24 hardware-free regression tests plus six inspector-specific tests: GUI/raw inspection, unchanged byte output, unchanged headless raw behavior, existing translation behavior, panel passthrough, split ANSI sequences, and all-byte preservation. Physical Tk display and your live terminal still require confirmation on your workstation.
