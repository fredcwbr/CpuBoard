# W2 — mux48 software implementation and host validation

**December 28, 2026 · W2 software complete; local ARM/hardware gate open. W3 not started.**

Direction: **Frederico Carlos Wilhelms**. Implementation and cloud validation:
**Academia Co-scientist / Academia.edu, GPT-6.1 Sol**, remote headless Linux,
GCC 15.2.0 and Python 3.14.4. Original TI, Dave Pitts, Hercules / Peter
Kuschnerus, SIMH / Robert M. (Bob) Supnik and other contributor credits,
licenses and permission boundaries remain unchanged. No public push occurred.

## Baseline and boundaries

Authority: `UNIFIED-IMPLEMENTATION-SPEC.md` v1.3 in the W04 allocation handover.
The accepted local W1 follow-up was imported without resetting/rebasing the
maintained `CpuBoard` project or changing its `b_cosci_dual_tiline` branch:

| Local W1 | Cloud import |
|---|---|
| `574b8991ee4e5f483384853b6fb8c7b88084b1ad` | `0da194b37b86df6b7a5787fb063e3d4e37522909` |
| `de4f618d83b72b7955aa62bc29a2eaf4d70ec3b6` | `95d97c53f48ccf0872e7903e32aeb419168544de` |
| `c160bbce30072bbbdbb5aaa0d511cc3519c87b4b` | `65a6b660f572f24b291baf019cbc99b70c106ec3` |

Both final W1 histories have the exact `TMS99000` subtree
`5264656ef48e80b1fd0a964fb2a833e7ab205c89`; different commit IDs do not require
another W1 import. This W2 change is incremental from that subtree.

W1 operator acceptance and its explicit on-hardware HWM waiver are retained.
**The W1 waiver is not a W2 hardware pass or a new W2 waiver.** No live service,
USB hardware, guest image, native REGEN, firmware flash or pristine promotion
was used here. Synthetic CPU/driver unit programs are not native guest boots.

## Wire contract — no renumbering

- Capacity: **48 endpoints, numbered 0..47**. Default host provisioning remains
  **10**, preserving legacy paths and avoiding unsolicited extra clients.
- Select endpoint `n`: `0x1D, 0x30+n`. Endpoint 0 is `1D 30`, endpoint 9 is
  `1D 39`, endpoint 10 is `1D 3A`, endpoint 47 is **`1D 5F`** (`GS _`).
  This deliberately extends the old `'0' + channel` arithmetic; selectors after
  9 are punctuation/letters, **not decimal strings or hexadecimal text**.
- Literal `0x1D` in a payload is doubled: `1D 1D`. Other byte values are raw.
  Both C and Python retain partial-selector state across arbitrary input splits.
- A new sender/session explicitly selects its first endpoint. A new decoder
  initially assumes endpoint 0 for compatibility with historical boot banners.
- A selector outside the provisioned range enters quarantine. Subsequent
  payload, including doubled literals, is discarded until a valid selector;
  it is never sent to the previously selected peer. Invalid-selector counts
  are visible. A host configured for ten endpoints rejects 10..47.
- Endpoint 48 / a 49th endpoint is rejected. Host `--channels 49` exits before
  opening resources. Firmware raw APIs reject out-of-range endpoints.
- This is the existing USB mux framing, **not SLIP**, a Mega two-byte field,
  an LP envelope, or an automatic report-completion signal.

## Identity and guest bindings

| Endpoint | Retained meaning | Board/device; class; unit/function |
|---|---|---|
| 0 | Panel / monitor authority | 0/0; panel; 0/0 |
| 1..4 | ST01..ST04 TI911 | 0/5..8; TI911; 0..3 / 0 |
| 5..8 | Baseline EIA0..3, unchanged | 0/10..13; legacy EIA; 0..3 / 0 |
| 9 | LP01 | 0/9; LP; 1/0 |
| 10..47 | **Raw, unbound transport capacity** | No new guest identity allocated |

The retained EIA entries describe the accepted baseline, not new W04 EIA
allocations or a substitution for future TI911 ST05..ST08. W2 does not generate
new guest UART/CRU windows for spare endpoints. Device slots and mux endpoints
remain separate. `--list-endpoints` prints the planned identity/PTY map without
opening USB, PTYs or GUI resources. This inventory mirrors the W1 baseline;
it is not a new common device-dispatch authority.

The six-LP C test explicitly binds six **synthetic** independent LP paths to
endpoints 9..14 and checks all 256 values. Those test bindings are not a guest
REGEN allocation or proof of six operating LP↔PTY↔lprip chains. Actual W3
pending-source/guest decoder/PDT/workspace/native-map work remains gated.

## Ownership, raw bytes and reconnects

`tools/ti990_mux_protocol.py` supplies the shared Python codec;
`ti990_mux_io.py` owns PTYs/queues/resource lifetime; `ti990_mux_session.py`
provides the single-owner event loop. `ti990_mux.py` remains the CLI/GUI entry.

- One process owns the workstation USB file descriptor. `flock` plus `TIOCEXCL`
  rejects cooperating/late competing opens. This **cannot evict an unrelated
  reader that already held the tty**: stop competing readers before local use.
- A persistent `<prefix>.lock` inode serializes cooperating PTY publishers.
  Existing links/files refuse startup, not replacement. Partial startup and
  normal/error shutdown remove only this owner's matching links. The empty
  lock file intentionally remains; removing it while an owner runs can split
  flock ownership. Links can appear during setup; readiness is the printed
  `Multiplexing ...` message, not existence of the last link alone.
- Each peer attaches to its existing mux-provided raw PTY. GUI redraw callbacks
  request work; only the mux owner writes the PTYs. No second USB reader or
  printer fan-in/demultiplexer was added.
- `--ti911` defaults to translating only provisioned legacy endpoints 1..4.
  Panel, LP01/9 and spare endpoints stay raw. `--ti911-channels` explicitly
  selects other translated endpoints; endpoint 9 cannot be translated. Do not
  translate future raw LP/ASR/MT peers. Default translation remains off.
- USB loss ends the host owner visibly. There is no automatic reconnect,
  queue replay, EOJ, CLOSE inference or success acknowledgment. Exit/recorder
  state distinguishes unsent queues from OS-accepted bytes. A USB recorder
  still observes USB returns, **not firmware acceptance or PTY delivery**.
- RP2040 CDC connection edges clear partial mux input, queued RX and TX
  selection, without resetting guest CPU/media. A non-consuming link hook runs
  **before** the stalled-FIFO guard, so a full unconsumed endpoint cannot hide
  a disconnect and prevent transport recovery. A link epoch prevents a partial
  monitor command from one USB session completing in the next. Physical CDC
  edge behavior is implemented but **not exercised on hardware here**.
- The actual monitor command reader now polls the mux and consumes **endpoint
  0 only**, including while halted. Non-panel text remains in its own queue;
  it is not stripped of a selector and interpreted as monitor commands.

## Finite budgets and honest isolation limits

| Direction | Bound / behavior |
|---|---|
| Firmware raw RX | At most 256 raw bytes per poll; partial parser state retained |
| Firmware endpoint RX | Existing 64-byte ring, 63 usable; TI911 also has its existing one-byte latch |
| Firmware full FIFO | Hold the blocked byte and stop further raw reads until the consumer drains; saturating per-endpoint `rx_stalls` counter |
| Host PTY→USB | Default 262144-byte encoded queue; reserve 1026 bytes before each at-most-512-byte PTY read; retain exact short/EINTR/EAGAIN tails |
| Host USB→PTY | Default 65536 queued bytes per endpoint (`--rx-buffer-bytes`, minimum4096); independent bounded queues and partial writes |
| Host fairness | Rotate starting PTY; at most one512-byte read per ready peer per turn; at most4096 queued bytes per ready PTY write |
| Host output exhaustion | Explicit `BufferError`, nonzero owner exit, no silent truncation, replay or fabricated completion |

At 48 endpoints the maximum **queued host PTY-output payload** is 3145728
bytes, plus the TX queue, Python objects/framebuffers and kernel buffers. That
number is not an RSS estimate. All queue limits are finite.

**The shared legacy serial stream has no per-endpoint credit protocol.**
Firmware holding a full endpoint necessarily introduces head-of-line
backpressure; later selectors/panel traffic cannot bypass an unread serial
prefix. Host peer isolation holds while the stopped peer's finite budget
remains; exhausting it intentionally fails the entire owner closed. Do not
claim indefinite independent lossless service to an unconsumed peer. Do not
send production traffic into unbound spare endpoints without a consumer.
Changing this property would require a separately reviewed protocol/flow-control
change, not an undisclosed W2 encoding replacement.

The C tests verify stop/read-position stability and lossless resumption, not
merely a dropped-byte counter. Explicit link/device resets may discard
uncertain pre-reset input; per-device resets also clear that device's held byte.
Monitor `mem` reports mux invalid selectors/backpressure. Heap diagnostics now
say **live / arena / ceiling**: `mallinfo().arena` is not peak live allocation,
and the address-space ceiling is not measured free memory. Stack sentinel HWM
is distinct from heap quantities. No true heap live-HWM was added or measured.

## Reproduce without real devices

From `TMS99000/`:

```sh
python3 -B tests/run_w2_mux.py --log-dir /tmp/my-w2-normal
python3 -B tests/run_w2_mux.py --sanitize --log-dir /tmp/my-w2-sanitized
python3 -B tools/ti990_mux.py --channels 48 --list-endpoints
python3 -B tests/run_dual_tiline.py
python3 -B tests/run_dual_tiline.py --sanitize --controllers-only
python3 -B software/ti990_os/sim990/run_multi_lp_attach.py \
  --driver software/ti990_os/sim990/lp01-fixtures/LPDSR-linked.bin
python3 -B software/ti990_os/sim990/run_multi_lp_attach.py --sanitize \
  --driver software/ti990_os/sim990/lp01-fixtures/LPDSR-linked.bin
```

Choose new log directories. GCC, Make and Linux PTYs are required; Python code
uses the standard library. Builds use disposable `/tmp` directories. No guest
media, physical USB or existing runtime prefix is used by these tests.

### Independently rerun cloud evidence

| Check | Normal | Scoped ASan/UBSan |
|---|---|---|
| Actual firmware mux C tests |626859 checks,0 failures|626859 checks,0 failures|
| Actual monitor reader |5 assertions pass|5 assertions pass|
| Python/C/all48 real-PTY/ownership/limits/rotation tests |21 pass|21 pass; C peer sanitized|
| Retained W1 target |153 checks pass|153 checks pass|
| Retained sim911 lifecycle |16 checks pass|16 checks pass|
| USB mirror / inspector |24 /6 pass|24 /6 pass; Python is not ASan-instrumented|
| Native Make self-tests |pass|Intentionally not included in scoped pass|
| Dual-controller native/reference |13081 /12598 checks pass|same; native CPU self-tests skipped|
| Reference CRU / IRQ concurrency |57371 checks /10000 rounds,0 lost|same|
| Host W1 attach default/candidate |544 /2141 checks pass|same|
| Host monitor default/candidate |103 each pass|same|
| LP visibility default/candidate |5 /11363 checks pass|same|
| Frozen LP driver default/candidate |970 /2889 checks pass;22 candidate IRQ deliveries|same|

The strict W2 runner builds pass with `-Wall -Wextra -Werror`. Retained vendor
matrices emit existing compiler warnings: **82 per multi-LP run and27 per
dual-controller run** in this GCC environment; these are not advertised as
warning-free. Their vendor source is unchanged by W2. No TSan rerun or universal
race-freedom assertion is made.

The separately documented **full-native UBSan failure at
`src/tms99000.c:532:59` (left shift of negative `-4`) remains open**. CPU source
was not changed. Scoped sanitizer passes do not erase that finding. Its full
native diagnostic was not rerun for W2; the retained earlier evidence stands.

## Local acceptance and next gate

This cloud lacks `arm-none-eabi-gcc`, CMake and a configured Pico SDK, so **no W2
ARM link, UF2 or target SRAM map was produced**. The host size `sizeof(mux)=14136`
is a host ABI observation only, not an ARM size. The accepted **W1** ARM static
SRAM189388/262144 bytes and W1 build artifacts are historical baselines, not W2
measurements; the extra38 channel states must be included in a fresh local map.

Before accepting W2 for W3: apply the incremental patch once to the exact
accepted W1 tree; rerun the host suites; build W2 locally with the accepted
YD-RP2040 board/SDK/toolchain settings; record map/sections/firmware hashes and
budget; obtain separately authorized physical CDC/raw/panel checks and honest
stack/heap quantities. A hardware highest-spare-endpoint loopback needs a
reviewed diagnostic consumer of the raw API, not48 invented guest peripherals.
Do not flash or launch live peers merely because a build passed.

**W3 remains unexecuted:** no native shared-IRQ14 pending bit/decoder was
invented, no SYS300D generation/boot occurred, no six live lprip chains were
claimed, and cumulative SYS300/Y2K/LP/COBOL/BASIC and original media remain
untouched. No W04/pristine/Mega/core1/ASR/tape expansion is implied.

## Local W2 acceptance update (December 29, 2026 — `w2-accepted-milestone-20261229`)

The cloud software-complete status above has been imported, verified locally,
built for the ARM target, validated in the local RP2040 emulator, and accepted
by operator Frederico Carlos Wilhelms on branch `b_cosci_w1_local` (import
commit `057c36da`, verified `HEAD:TMS99000` tree
`1b6fffbbf3e5c0a3b216947dd76f75fae16fb9f2`):

- **Offline host & retained regression matrices (Debian Linux x86-64, GCC 14.2.0,
  Python 3.13.5):** All 7 handover suites exited `0` with `0` failures and `0`
  compiler warnings: W2 normal and ASan/UBSan (`626,859` C checks, `5` monitor
  assertions, `21` Python/C/PTY tests, retained `153` W1 target / `16` sim911 /
  `24` USB / `6` inspector, normal native Make self-tests), `--channels 48
  --list-endpoints` (`actual_resources_opened: false`), `run_dual_tiline.py`
  normal and `--sanitize --controllers-only` (`13,081` native / `12,598` ref /
  `57,371` CRU / `10,000` IRQ rounds, `0` lost), and `run_multi_lp_attach.py`
  normal and `--sanitize` with `LPDSR-linked.bin` (`544`/`2,141` attach,
  `103`/`103` monitor, `57,371` CRU, `5`/`11,363` LP visibility, `970`/`2,889`
  LPDSR, `22` IRQ deliveries). Pre-existing `src/tms99000.c:532` full-native
  UBSan negative shift remains documented separately.
- **Fresh local ARM build (`vcc-gnd_yd-rp2040_16m`, Pico SDK `2.3.1`, ARM GCC
  `12.2.1`, out-of-tree Ninja build, `0` warnings):**
  - Static main SRAM: **`193,244 / 262,144` B (`73.72%`)** (`+3,856` B vs. W1
    `189,388` B; actual ARM `sizeof(mux)` = `13,152` B vs. host `14,136` B).
  - Heap address-space ceiling: **`68,900` B** (`66,852` B unassigned above
    `2,048` B min `.heap`); `SCRATCH_X` `0 / 4,096` B; `SCRATCH_Y` `0` static +
    `2,048` B `.stack_dummy` (`4,096` B stack window).
  - Firmware Flash code-window span: **`118,348 / 1,048,576` B (`11.29%`)**
    below `0x10100000` XIP disk space.
  - Artifact SHA-256: `.elf` `2aaec48ec523d48acfba17df2faa7841708c68474fbd380a3a11364cca364017`,
    `.bin` `72a7eaa14d3fb12065cd2024732d76f5ef578288dccbaffe4a8c05236e882200`,
    `.uf2` `a5fc644aa60b4d08e8270be432875d0a718e46cbb28cc6c4558c05d1f31dc7ad`.
- **RP2040 emulator validation (`rp2040_sim` + `ti990_mux.py --channels 48
  --ti911`):** Executed unmodified W2 `.uf2` and `.elf` with sparse 2 GiB exFAT
  virtual SD (`RAM1M.BIN`, `RAM512K.BIN`, `DS10_0.DSK` copied from
  `system(2).dsk`). Verified boot banner, `RAM1M.BIN` 960 KB pager RW `PASS`,
  `14/48` target slots, exFAT mount, 48 PTY links (`0..47`) created and cleaned
  up cleanly, default `--ti911` restricted to `[1, 2, 3, 4]`, endpoint-0 panel
  authority (inputs on endpoints 1, 9, 47 ignored by monitor), CRU UART `demo`,
  `Ctrl-C` break, and actual `PICO_ON_DEVICE` `mem` output: `Stack cur=744 /
  HWM=1596 / 4096 B (SCRATCH_Y) | Heap live=1044 / arena=3364 / ceiling=68900 B
  (not heap live-HWM)` and `MUX : 48 endpoints, invalid selectors=0, link
  epoch=0`.
- **Operator W2 acceptance & deferred physical hardware disposition:** On
  December 29, 2026, operator Frederico Carlos Wilhelms formally accepted W2:
  *"1 - I do accept W2 local compliance report, acknowleging the temporary
  substitution of a real RP2040 by the sim2040"*. Physical RP2040 flashing and
  on-hardware USB CDC disconnect/reopen capture remain explicitly deferred until
  hardware arrives. **Status: `W2_ACCEPTED_READY_FOR_W3`.** Local execution:
  Google Antigravity (Gemini), Debian Linux x86-64. Backpressure follow-up
  `**** TODO **** count wait on queue space statistics` — **Implemented (local host & firmware paths, 2026-12-29):** firmware shared-stream RX HOL `rx_hol_wait_episodes`/`rx_hol_wait_polls` and per-endpoint `rx_stalls`/`rx_wait_polls` (`uint32_t` saturating, snapshot/reset API + channel-0 `mem` diagnostic route in `ti990_mux.{h,c}`/`tms99000_mon.c`); host `PTYOutput` (`wait_episodes`/`wait_attempts`/`overflow_errors`/`high_water_bytes`) and `PendingUSB` (`backpressure_episodes`/`backpressure_polls`/`write_wait_episodes`/`write_wait_attempts`/`high_water_bytes`, `uint32` saturating, exposed via `state()` mirror/boundary diagnostics). **Residual gap:** physical RP2040 USB-CDC-edge TX wait statistics remain deferred until physical hardware arrives.
