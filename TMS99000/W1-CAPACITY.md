# W1 — SIM48 cloud implementation and target boundary

December 28, 2026. Local work on `b_cosci_dual_tiline`; no publication or deployment.

## Source and scope

GitHub `fredcwbr/CpuBoard` main was fetched and verified at
`42c97e67618d00b049d8f102321f91013c51f649`. The existing cloud project was
retained, not cloned/reset/rebased. The clean local W1 head
`eb7b75de28a895d76b6ea86125df7b521ac1c32e` contained unpublished cumulative
work; main contained six additional commits. The histories were 43 local-only /
6 upstream-only commits before integration. The ordinary local merge is
`7212f7a`. Upstream's fixed-width Life expected output, including trailing spaces,
was preserved exactly; whitespace checking excluded end-of-line blanks for that
merge only. No push was attempted.

W1 is the 48-slot simulator-capacity/attachment step. W2 mux48 and W3 native
SYS300D/shared-IRQ generation were not started. Source identity is now pinned;
current installed firmware and the actual cumulative SYS300D media/configuration
are **not** newly verified by fetching GitHub.

## Existing implementation retained

`software/ti990_os/sim990/simdef.h` defines `MAXDEVICES 48`, including CI and CO.
Thus 46 further entries fit with those two implicit consoles present. Printer
selectors `p1`/`p01` through `p99` yield independent `LP01` through `LP99`
identities; the ID range does not increase slot capacity. Bare `p` retains `PR`
and is not an alias for `p1`. No detach command exists in the inspected monitor.

The previous selector/strict printer-number parser, destination-length guard,
pre-open capacity guard, failed-open preservation, and incoming-printer CRU
collision checks remain. Generic non-printer parsers have not been rewritten.

## Additional implementation in this W1 pass

1. **Reciprocal LP CRU reservation:** incoming console, card-reader, serial,
   floppy and TI911 attachments cannot overlap an installed printer. Floppy's
   secondary window is included. Validation occurs before file/port opening,
   replacement or worker startup. TILINE devices and legacy non-LP/non-LP
   collision policy are not redefined.
2. **Safe monitor enumeration:** the real `a` command bounds row selection and
   uses `snprintf`. A valid 79-byte destination previously overflowed the
   81-byte display row; the test reproduced both missing in-row termination and
   corruption of the following row before correction. Only display text is
   shortened; stored destinations remain intact.
3. **Candidate printer replacement IRQ cleanup:** after successful installation,
   recompute the replaced source's old printer-only IRQ level. This removes a
   stale request when its final pending printer is replaced, preserves another
   pending printer and other IRQ levels, and leaves pending state untouched on
   failed destination open/setup. The new regression first reproduced a stale
   IRQ14 after replacing the final pending high-slot printer. This change is
   guarded by `SIM990_LP01_CANDIDATE`; default electrical/byte behavior is not
   replaced. Mixed printer/non-printer IRQ sharing remains unsupported.
4. **Extended executable regressions:** final-slot CRU output/identity, final
   two-slot IRQ aggregation/acknowledgment, pending replacement and IRQ movement,
   failed pending replacement, reciprocal collisions, and full-capacity refusal
   for disk/tape/floppy/VDT/console-style devices. Both `fopen` and `v911open`
   are instrumented in the attachment harness. A separate harness invokes the
   actual static monitor command handler without launching main or a guest.

## Capacity-consumer audit

| Path / functions | Finding and boundary |
|---|---|
| `simdef.h`; `sim990.c` globals/startup | One maintained `MAXDEVICES` definition, one `Device devices[MAXDEVICES]` allocation; initialization uses that macro; CI/CO consume two entries. No second 20-slot allocation was found in the inspected maintained simulator C/H files. |
| `simio.c`: `attachdev`, `attachit`, `findtype`, `finddev` | Slot growth guarded; searches use `devcnt`; identifiers separate replacement from new allocation. LP-related CRU conflicts now checked in both attachment directions. No new detach operation. |
| `sim990.c`: `docommand`, shutdown | Enumeration uses bounded rows; 48 entries fit the existing 100 message rows. Shutdown iterates `devcnt`, handles stream sentinels and existing VDT socket cleanup. It is not a joined-worker teardown design. |
| `simio.c`: `resetdev`, `boot`, keyboard scan | Traversals use `devcnt`, not a historical literal slot count. `resetdev` clears the aggregate IRQ bitmap and delegates tape/disk/945 reset; it does not implement a new per-printer reset policy. Guest-visible reset/re-enable semantics are not certified. |
| `simlp01_candidate.h`: `lp01_refresh`, `lp01_irq_taken` | Printer scans use `devcnt`. High-slot adapter tests exercise masking/acknowledgment and replacement bookkeeping. They do not supply a native pending-source probe or guest shared decoder. |
| `simdsk.c`: `dskdocmd`; `simtape.c`: `tapedocmd`; `sim945.c`: `v945docmd` | Controller-local selection scans use `devcnt` with not-found guards before indexed unit access. Unit selects remain controller-specific; 48 table slots do not mean 48 drives per controller. Broad tape/945 functional correctness is not established by these checks. |
| `simfpy.c`: `fpyldcr`, `fpystcr` | Selection/status scans use `devcnt`; data-transfer not-found paths return rather than index beyond the table. Existing floppy protocol behavior is retained, not recertified. |
| `sim911.c`: `v911task`, `v911start` | Workers retain pointers into the fixed table. Capacity rejection is before `v911open`/startup, but active TI911 replacement, shared-field synchronization and joined shutdown were not redesigned or accepted. |
| `src/main_rp2040.c`, `include/ti990_mux.h`, `src/ti990_mux.c` | Different implementation: fixed mux/station/LP fields, not the host Device table. See target boundary below. |

This is a scoped capacity/lifecycle impact audit, not an all-device concurrency,
parser, hardware-decode or fault-recovery certification. ASan/UBSan are not a
thread-race detector.

## Checks actually run

Each normal **and** ASan/UBSan W1 matrix passed:

| Harness | Default | Opt-in LP candidate |
|---|---:|---:|
| Capacity / attachments / real CRU | 544 checks, 0 failures | 2,141 checks, 0 failures |
| Actual monitor command handler / 48-row listing | 103 / 0 | 103 / 0 |
| Retained CRU TB | 57,371 / 0 | 57,371 / 0 |
| Retained LP visibility | 5 / 0 | 11,363 / 0 |
| Frozen linked LPDSR CPU/IRQ harness | 970 / 0, baseline incompatibility reproduced | 2,889 / 0, 22 harness IRQ14 deliveries |

Both complete sim990 executables linked in each matrix but were not launched.
The monitor test invokes `docommand`, not main/startclk. Source and fixtures were
unchanged across each passing matrix. Each matrix reports **84 compiler
warnings**; the extra monitor translation unit changes compilation counts, so
warning totals must not be read as unique defects or a warning-free claim.

The final-slot test drives every input byte. Candidate output is byte-preserving;
default output is checked against its **existing 7-bit filtering/control behavior**,
not mislabeled as binary-transparent. No new pending-source read bit was added.

Additional retained checks:

- Normal full native-source/platform suite: original CPU/MMU/DS10/RTC self-tests
  pass; native dual-controller **13,081** and reference dual-controller **12,598**
  checks pass; CRU **57,371** checks pass; IRQ concurrency **10,000 rounds**,
  **0 lost-request rounds**.
- ASan/UBSan **explicit controllers-only** suite: native and reference
  dual-controller/CRU/IRQ checks pass. The native platform executable compiles,
  but this scoped command does not execute its original CPU self-tests.
- Full native-source `--sanitize` was also attempted and **failed**, as the
  earlier `DUAL-TILINE.md` already documents: `src/tms99000.c:532` shifts a
  negative branch displacement. UBSan halts there. The separately documented
  DIVS finding at line 822 was not freshly reached in this halted run. No CPU
  correction or global sanitizer-clean claim is included in W1.
- Existing hardware-free USB recorder tests: **24 pass**. Existing mux inspector
  tests: **6 pass**. Error-path recorder diagnostics are expected test output,
  not an actual USB connection or service operation.

Builds, synthetic media/sinks and raw logs are temporary. No original TI image,
ROM, active PTY, service, Alpha process, SD card or USB device was used.

## RP2040 / acceptance boundary

`TMS99000/CMakeLists.txt` builds `src/*.c`; it does **not** compile host
`software/ti990_os/sim990/simio.c` or its `Device` array. The inspected RP2040
port still declares 10 mux channels, four TI911 states and a single LP01 latch.
Its extra ST05–ST08 routes remain the earlier EIA implementation, not eight
TI911s. The single-LP CRU path is also not the host candidate adapter. These
are source findings, not a report of what firmware is currently flashed.

This sandbox has GCC/G++ but no `arm-none-eabi-gcc`, CMake or Ninja on PATH.
No target build/link, BSS/stack measurement, UF2, flash, SD deployment or
hardware acceptance is claimed. A target implementation must not be faked by
adding an unused `MAXDEVICES` macro or by blindly raising `TI990_MUX_CHANNELS`;
that would conflate W1 and W2 and leave actual device dispatch unchanged.

**Status: cloud host-capacity work implemented and tested; full W1 gate OPEN.**
Remaining W1 acceptance work includes the RP2040 device-capacity representation
and resource/build evidence, active-terminal lifecycle/concurrency acceptance,
and printer reset/re-enable semantics. Pin installed firmware/current cumulative
baseline before any later deployment or W3 media work. A real six-source native
printer pending interface/decoder is still W3 work, not supplied by this audit.
W2/W3 remain unstarted; no pristine promotion.

## Reproduce

From `TMS99000/`:

```sh
python3 -B software/ti990_os/sim990/run_multi_lp_attach.py --driver /path/to/LPDSR-linked.bin
python3 -B software/ti990_os/sim990/run_multi_lp_attach.py --sanitize --driver /path/to/LPDSR-linked.bin
python3 -B tests/run_dual_tiline.py
python3 -B tests/run_dual_tiline.py --sanitize --controllers-only
python3 -B -m unittest discover -s tests -p 'test_usb_mirror.py'
python3 -B -m unittest discover -s tests -p 'test_mux_passthrough_inspector.py'
```

Omit `--driver` when the private frozen fixture is unavailable; the runner then
omits those checks rather than inventing a pass. The pinned driver SHA-256 is
`58ebe41152999d1ac675c5b8d7efbbe7f9abffb41f6f0bf87654e84ba052b399`.
`tests/run_dual_tiline.py --sanitize` without `--controllers-only` currently
fails at the retained CPU finding described above; do not report it as passing.

## Local W1 completion update (December 28, 2026 — `w1-accepted-milestone-20261228`)

The cloud host-only status above has now been completed locally on branch
`b_cosci_w1_local` (commits `d357a39` → `574b899` → `de4f618` + milestone docs):

- **RP2040 target capacity & SRAM/XIP budget:** Added 48-slot Flash-`const`
  device registry (`include/ti990_devtab.h`, `src/ti990_devtab.c`: `388` B SRAM
  for 48 slots, `224` B Flash `.rodata` baseline descriptors), reduced
  `phys_ram` from `192 KB` to `160 KB` (`64 KB` pinned + `96 KB` `16×3`-way LRU
  cache), made `pager.page_crc` opt-in, decoupled DS10 XIP dirty cache into lazy
  heap allocation, moved `exfat`/`sd`/boot 512 B buffers off `SCRATCH_Y` stack
  onto heap, and added `ti990_memstat` runtime stack/heap HWM probe (`mem`
  monitor command). Verified `vcc-gnd_yd-rp2040_16m` (`pico-sdk 2.3.1`,
  `arm-none-eabi-gcc 12.2.1`) build with `0` warnings: static main SRAM
  **`189,388 / 262,144` B (`72.25%`, `-42,912` B reclaimed)**, `70,708` B
  unassigned after `2,048` B min `.heap`, firmware Flash `116,572` B / `1 MB`.
- **Target IRQ & per-LP fixes (`src/ti990_mux.c`):** Resolved `IRQ-BUG-1..5` +
  `IRQ-BUG-3b` (shared IRQ8/10/14 level recomputation, reset phantom-IRQ cleanup,
  V911 burst FIFO buffering + `TB 15`-only RX pop, typed `ti990_lp_t[6]` state
  and reset/re-enable without inventing a W3 guest pending-source TB bit).
  Verified by `tests/test_w1_target_capacity.c` (**153 checks, 0 failures**,
  Normal and ASan/UBSan).
- **Host `sim911` pthread sync & joined teardown (`sim911.c`, `simio.c`,
  `sim990.c`):** Resolved `V911-BUG-1..7` (per-slot mutex table outside `Device`,
  `v911stop()` joined teardown preventing `fclose(DEV_VDT)` crash and zombie
  threads on active replacement/shutdown, `SO_REUSEADDR`/FD-leak fix, cursor
  clamp `[0, 2047]`, disconnect-safe escape/IAC parser). Verified by
  `software/ti990_os/sim990/test_sim911_lifecycle.c` (**16 checks, 0 failures**
  under Normal, ASan/UBSan, and ThreadSanitizer `-fsanitize=thread`).
- **Operator waiver & disposition:** Operator Frederico Carlos Wilhelms
  explicitly waived on-hardware stack/heap HWM capture for W1 (*"6 - i'm
  explicitly waiving stack/heap HWM capture for W1"*), deferring hardware HWM
  readout to W2/Stage 1. **Status: `W1_ACCEPTED_READY_FOR_W2`.** Pre-existing
  `src/tms99000.c:532` sanitizer shift stays recorded separately; W2 (`mux48`),
  W3 (`SYS300D` REGEN), flashing, and push have **not** started.

## References and credits

1. Wilhelms, F. C. (2026, December 28). W1 → W2 → W3 instructions and
   *myTI990 consolidated implementation specification*, v1.3. Workspace:
   `Discuss - Produce the W04 TI-990 device allocation and GEN990 draft/UNIFIED-IMPLEMENTATION-SPEC.md`.
2. Wilhelms, F. C., and respective contributors. (2026). *CpuBoard*,
   `TMS99000`, GitHub revision `42c97e67618d00b049d8f102321f91013c51f649`.
   https://github.com/fredcwbr/CpuBoard/tree/42c97e67618d00b049d8f102321f91013c51f649/TMS99000
3. Pitts, D., and respective contributors. *sim990*, v1.5.0, maintained
   source/README.txt and original notices in `software/ti990_os/sim990/`.
4. CpuBoard project. (2026, December 13). *DUAL-TILINE.md*. Retained source,
   test scope and pre-existing CPU sanitizer qualifications; historical media
   and language-status statements there are not substituted for current SYS300.

Frederico Carlos Wilhelms: architecture/direction. Texas Instruments: original
system/software/manuals. Dave Pitts and respective contributors: original
simulator. Original Hercules/Peter Kuschnerus and SIMH/Robert M. Supnik notices
and licensing boundaries remain controlling. Assistance: **Academia Co-scientist /
Academia.edu, GPT-6.1 Sol**, remote headless Linux x86-64, GCC 15.2.0 and Python
3.14.4. No new license, rights-holder permission or upstream endorsement is claimed.
