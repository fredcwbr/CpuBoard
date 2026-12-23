# Native DX10 LP01 End-of-Print (`lp01-framed-eoj/1`, Option A)

> **Authoritative Status (2026-12-23):** This status banner supersedes the earlier Dec 20 offline 6×FF candidate notes below. **Option A (`lp01-framed-eoj/1`)** (`option_a.py`, `test_option_a.py`, `install_lp01_eoj.py`, `catalog.py`) has been installed on `SYS300` (`D300` / `D300C` + `OQ$COPY`), verified live across 4 concurrent VDT911 sessions (`ST01`–`ST04`) with [**`lprip`**](https://github.com/fredcwbr/lprip) (`--native-mode framed-eoj`), and promoted to the new `host-reference-pristine-SYS300` baseline (`77805ca4...`).
>
> - **Guest/Host Mode Pairing:** Enabled Option A guest (`ENABLE=1`) pairs with `lprip serve --native-mode framed-eoj`. Disabled/legacy guest (`ENABLE=0`) pairs with `lprip`'s default `--native-mode plain`. Primary startup launcher (`LP01-start-pristine.sh`) launch-mode update remains a separate reviewed step.
> - **Installer (`install_lp01_eoj.py`):** Fail-closed format-validated `S$PROGA`/`S$IMAGES` installer using bundled `catalog.py`. Accepts only the explicit experimental `--target` (or `--allow-tmp-test` on temp copies) and intentionally refuses protected primary/recovery disks.
> - **Portable Test Prerequisites:**
>   - `python3 -B -m unittest test_option_a.py -v` runs 3 Option A `D300C` driver tests + 5 Option A `OQ$COPY` worker tests (stubbing `*R10` supervisor I/O and surrounding loop; `xas99.py` cross-assembly skips gracefully if `xdt99` <https://github.com/endlos99/xdt99> is not installed or `XAS99` is unset).
>   - Legacy 6×FF baseline suite (38 tests on the old 154-byte worker): `EOJ_LPRIP_SRC=/path/to/lprip/src python3 -B -m unittest test_eoj.py -v`.
> - **Completion Caveats Preserved:** Sealing on `EOJ + CLOSE` proves transport-envelope completion only (`application_exit: null`), not supervisor CLOSE status or physical printer drain; historical SCI F1 / foreground-return caveats remain separate.

---

## Historical Section — Initial Offline 6×FF Candidate (2026-12-20, Superseded by Option A Above)

# Offline native PRINT end-marker patch experiment

**December 20, 2026 · experimental · disabled by default · NOT an installation kit**

This project implements the proposed OQ$COPY lifecycle hook and a separately gated LPDSR Write EOF encoder. It runs the patched native worker instructions against synthetic supervisor calls. It does not boot DX10, install anything, or modify a disk image, maintained CpuBoard source, host collector, or alpha runtime.

## What is implemented

- **154-byte worker extension**, relocatable as RORG source/object code through label fixups—not position-independent machine code. Original-image calls remain absolute and pinned to the inspected OQ$COPY build.
- **42-byte LP extension** for each retained VCONC/D300C mapping.
- Five guarded worker hooks and one guarded LP dispatch-word hook; no original-module growth is pretended to be an installed linked image.
- True-input-EOF state separate from the shared copy-return path; PAGE EJECT flag `>0040` is never used as the marker enable.
- Existing input-close errors are latched into the native input-error flag before finalization.
- EOF request attempted at most once, before CLOSE. A failed/partial marker request is not blindly retried; output-error state is latched and cleanup continues.
- Default-off worker and driver enables, an explicit selected output LUNO, and an explicit selected native LP control-block address. A different printer/control block retains legacy behavior.

The worker issues I/O **`>0D`**, not marker bytes as printable text. The enabled, selected LP driver route produces:

```text
>0A                           LF fence for a pending native final line
>0C >0C >0C >0C >0C >0C >0A   seven-byte end record
```

The leading LF is separate from the marker. It can also create an empty native line when the stream is already line-aligned; its handling must be reviewed in the eventual native-to-framed bridge. Original `>0E` Rewind, `>02` Close with EOF, OPEN, CLOSE, and ordinary write dispatch are unchanged.

## Source and review artifacts

| File | Purpose |
|---|---|
| [patch.py](patch.py) | Small symbolic extension emitter, relocation records, digest/old-byte guards, in-memory-only patch application, review export |
| [review/worker-extension.asm](review/worker-extension.asm) | Actual RORG worker extension source |
| [review/VCONC-driver-extension.asm](review/VCONC-driver-extension.asm) | Actual RORG LP extension for VCONC native references |
| [review/D300C-driver-extension.asm](review/D300C-driver-extension.asm) | Corresponding D300C source |
| [review/VCONC-offline-patch.json](review/VCONC-offline-patch.json) | Default-disabled VCONC review packet: hooks, extension bytes, symbols, relocations, baseline digests |
| [review/D300C-offline-patch.json](review/D300C-offline-patch.json) | Default-disabled D300C comparison packet |
| [fixtures.json](fixtures.json) | Small retained native module fixtures and pinned test-dependency hashes; no disk images |
| [harness.py](harness.py), [cpu_bridge.c](cpu_bridge.c) | CPU-assisted execution with explicit synthetic supervisor/buffer-handoff boundaries |
| [parser_bridge.c](parser_bridge.c) | Test wrapper around the existing, unchanged lprip C parser |
| [test_eoj.py](test_eoj.py) | Guards, native execution, error/control paths, relocation, and actual host-parser checks |
| [verify_xas.py](verify_xas.py) | Independent assembler/object/link comparison at four link addresses |
| [CHANGELOG.md](CHANGELOG.md) | Scope and validation record |

The JSON bases `>9000` and `>A000` are **isolated-harness placements**, not addresses claimed free in DX10. Both `ENABLE` words are zero. Worker `LUNO` and driver `CB` default to `>FFFF`, meaning unconfigured. The fake test LUNO `>42` and control block `>3000` are harness values, not recovered LP01 installation values.

## Reproduce offline checks

From this project directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_eoj
EOJ_UBSAN=1 PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -q test_eoj
```

The harness uses the existing CpuBoard C core and existing lprip parser **by reference**, not copied project trees. Their SHA-256 identities must match `fixtures.json`. The source paths are resolved from the workspace root. A C compiler and Python standard library are required. Shared libraries are compiled under temporary directories, not retained in the project.

To regenerate the review artifacts:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 patch.py --out review
```

Independent cross-assembly, given standalone xdt99 `xas99.py` and its matching `xcommon.py`:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 verify_xas.py --xas /path/to/xas99.py
```

The last command creates real RORG object modules, links each at `>8000`, `>9000`, `>C000`, and `>E000`, and compares every resulting byte against the emitter. Temporary objects/binaries are removed automatically. It does not download or install an assembler. Validation here used Ralph Benzinger's xas99 **v3.6.5**, with fingerprints:

```text
xas99.py  bd35499be17c391da6e3dcc0c81a1c00be6afa964b1604a5221a8e19f2e4895e
xcommon.py 23fcd254723ee5cf66348e582ff88bf25f20f271fdded92ba34b32e64cd52ba8
```

## Validation result and honest test boundaries

**38 unittest methods pass normally and under strict UBSan.** This is the same suite run twice, not 76 independent tests. **12 independent xas99 object/link comparisons also pass.**

Native execution covers nonempty/empty EOF, repeated EOF handling, PAGE EJECT YES/NO with preserved initial pagination, ANSI/native controls, page-length pagination, read/write/open/input-close errors, control-path exits, late disqualifying state, transient reopen, partial-marker failure, finalizer reentry, reset of private state, six relocated execution combinations, and disabled-mode native-data comparisons.

The native shared masks were checked against the actual BCA bytes: input error `>2000`, output error `>1000`, hold/control masks `>0400`, `>0200`, `>0100`; the finalizer rejects their union `>3700`. Allocated/active state `>0800` and PAGE EJECT `>0040` are not rejection conditions. Native completion is `>4000`.

**Important CPU-harness qualification:** an initial strict UBSan run exposed a pre-existing signed negative-displacement left shift in the referenced CpuBoard `src/tms99000.c`, line 532. The maintained source is unchanged. `cpu_bridge.c` handles taken backward conditional jumps locally using defined signed multiplication. Its branch adapter is tested for all 13 branch conditions over 64 status combinations and six signed displacements. The final sanitizer pass is for this explicitly adapted harness—not a claim that the unmodified maintained CPU core passes UBSan or has been fixed. The first 36-test normal run also passed before adding the adapter.

Supervisor requests, bid parameters, file reads, LP open properties, errors, and timed manager release are synthetic. The driver test executes the real selected handler instructions **only up to its existing buffer handoff**. No CRU engine, guest scheduler, actual driver drain, interrupts, device discovery, or installed DX10 task loader is tested.

## Deployment blockers—intentionally not hidden

1. **Native memory allocation and native linking:** a real task/driver rebuild or separately reviewed loader must reserve space and update native descriptors/layout. These packets contain no disk-image installer. Growing/relocating an original linked image is unsupported.
2. **Host framing:** the current passive native bridge/parser does not automatically close reports on this marker. Native output is not directly acceptable as framed v1 wire. Parser tests intentionally demonstrate both facts.
3. **Post-marker CLOSE tail:** unchanged native CLOSE emits CR CR after the end record. The actual parser test shows those two bytes remain pending after a framed cut. This must receive an explicit policy before integration; the tests do not silently discard or attribute the tail to another job.
4. **All `>0D` callers on the selected LP:** the driver gate is printer-specific, not caller-specific. Other callers such as TINFO must be reviewed before enabling that route.
5. **Coupled activation:** enabling only the worker while leaving the driver legacy produces ordinary CR/FF, not a marker. Mapping/activation of the two sides must be checked together. A successful I/O request alone does not prove the host recognized an end record.
6. **End is not success:** output CLOSE can fail after an end marker has already been emitted. Tests expose that ordering; marker recognition cannot certify application success or physical drain. Real concurrent-writer/cancellation ordering is not established by these synthetic cases.
7. **Reserved control record:** native-to-framed conversion must preserve literal payload, ordinary page controls, and marker boundaries without accepting a coincidental payload as control. The existing parser only proves that already-framed SPACE-prefixed six-FF payload is not an end record; it does not prove a native encoder implements that contract.

Do not apply these hooks in a debugger or enable them in an active installation. There is intentionally no launch/flash/install command.

## Attribution and environment

Project direction/materials: Frederico Carlos Wilhelms. Implementation, investigation, and test assistance: **Academia Co-scientist / Academia.edu, GPT-6.1 Sol**, remote headless Linux; Python 3, host C compiler, xdt99 cross-assembler. Native OS/driver fixtures remain **Texas Instruments** work and are not relicensed here. **Dave Pitts** is credited for SIM990 and historical references; no claim is made that he authored the TI queue modules. **Ralph Benzinger** is credited for xdt99. Existing CpuBoard/lprip contributions retain their notices. No alpha connection, guest boot, disk-image mutation, active-spool write, or upstream action occurred.
