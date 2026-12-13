# Opt-in LPDSR parallel printer candidate

**Offline candidate, not a default-build fix or live acceptance.** Dedicated cloud branch: `b_cosci_lp01_candidate`, based on baseline-harness commit `75f10df`.

## Isolation and source changes

Only builds compiled throughout with **`-DSIM990_LP01_CANDIDATE`** use the adapter. Without it, the old PRINTER/SERIAL fall-through remains. The default preprocessed `simio.c` including `simdef.h` was compared with commit 75f10df and was identical. All default/candidate objects must be compiled consistently; do not mix Device ABIs from the two modes.

- `simlp01_candidate.h`: included only by `simio.c` when enabled; per-device latch, strobe, readiness and IRQ behavior.
- `simdef.h`: candidate-only state in Device, initialized by the existing attachment/reset memset.
- `simio.c`: candidate-only PRINTER dispatch and an IRQ-taken notification at the real vector-dispatch boundary. SERIAL/VDT routines and CPU instructions are not rewritten.
- `test_lp01_candidate.c`: frozen-driver CPU transfer loops, real vector delivery and return, width/data/pulse/IRQ tests.
- `run_lp01_candidate.py`: default/candidate build matrix, existing regressions, and evidence export.

No configuration file, disk image, guest instruction, alpha source, or RP2040 firmware was changed. No push or deployment is part of this work.

## Chosen candidate policies

These are explicit compatibility policies for the selected LPDSR, not claims of measured printer electrical timing:

1. **Ready:** TB13 clears EQ while ready; sets EQ while holding an uncompleted latch or output fault. TB11/TB14 retain their baseline values. Other unestablished input bits are not assigned new hardware meanings.
2. **Data:** LDCR7/8 complements the wire byte and masks to the transmitted width. It loads only a latch; no output yet. Unsupported counts are ignored. A busy latch is not overwritten by another LDCR.
3. **Strobe:** only the bit matching the transfer width may arm/commit. Matching SBZ arms a valid latch. Matching SBO then accepts one character on the **low-to-high edge**. Idle or repeated high writes, wrong-width writes, and pulses without new data do not print.
4. **Output:** each recovered logical byte is written once, including CR/LF/FF, NUL and high-bit bytes in eight-bit mode. No inherited seven-bit filter or automatic FF-to-LF conversion is applied. This is an explicit file-output policy, not full physical printer formatting emulation. Existing platform TOEBCDIC handling is retained.
5. **Completion:** synchronous at the acceptance edge; ready is restored immediately. This does not model mechanical printer speed. Invalid/null output sentinel or a detected fputc error leaves a fault/busy condition rather than reporting a successful acceptance. Buffered stdio acceptance is not proof of durable storage; later flush errors are outside this candidate's detection.
6. **Enable:** SBO14 enables; a disabled-to-enabled, ready transition generates a coalesced initial-ready event, or reasserts an already pending completion. Repeated enables do not invent a new event when already enabled and acknowledged.
7. **Masking:** device completion is retained while disabled. An enabled pending event requests the simulator IRQ independently of the CPU mask; real CPU/global-mask checks control delivery.
8. **Acknowledge:** SBZ15 clears the serviced event without disabling interrupts. The real IRQ dispatch snapshots each printer's generation. A completion after that snapshot survives acknowledgment of the earlier event and gets another request. SBZ14 disables delivery while retaining device pending state.

Each printer has independent state. Pending requests from another candidate printer at the same level are preserved by acknowledgment. **Mixed PRINTER/non-PRINTER sharing of one IRQ level is not supported** by this candidate's request ownership model; use dedicated IRQ14 as in the inspected LP01 configuration. Shared-printer request-bit tests do not establish full shared-vector routing.

## Reproduce offline

From this project directory, using a fresh evidence destination:

```sh
python3 run_lp01_candidate.py --output-dir /tmp/lp01-candidate-evidence
python3 run_lp01_candidate.py --sanitize --output-dir /tmp/lp01-candidate-evidence
```

This is an isolated-test recipe, **not an instruction to rebuild/restart alpha**. The runner builds all source objects in temporary directories with candidate mode either off or on. It refuses fixture changes or evidence overwrites and records source hashes, compiler, flags, tracked diff and pre-commit revision. Sanitized mode enables ASan/UBSan, leak detection and halt-on-error. Build products are removed when each run ends.

The fixture must be the original 1,086-byte LPDSR, SHA-256 `58ebe41152999d1ac675c5b8d7efbbe7f9abffb41f6f0bf87654e84ba052b399`. Default lookup is the sibling LP01 checkpoint folder; `--fixture` may specify another copy of those same bytes.

## Evidence and boundaries

Each normal/sanitized matrix runs:

- Default mode: **970 baseline assertions**, reproducing the known dead gate; **57,371 existing CRU TB checks**.
- Candidate mode: **2,889 assertions**, including **22 real IRQ14 vector entries** and **1,619 CPU instruction steps**; **57,371 existing CRU TB checks**.
- All have zero failures; no sanitizer error. Default and candidate each retain 23 inherited format-overflow warnings in untouched simulator files.

The actual driver starts at >5D4E, passes its own ready gate, transfers `aAzZ 09~` as `AAZZ 09~`, and reaches **>5CFC**, the boundary before its end-of-buffer service logic. R8/count progress is checked. No post-gate bypass is used for these candidate transfer tests. All seven/eight-bit width and folding-control variants use the same real loop.

Real `checkinterrupts()` delivery reads vector IRQ14, saves context, enters frozen LPINT, executes SBZ15 and its B *R6, and returns through a **harness-owned RTWP at >7000**. The IRQ workspace **>0B00** and R6 continuation are controlled test fixtures, not a reconstruction of the DX10 interrupt dispatcher. PC/WP/status restoration and mask reduction are checked. Tests schedule service after driver instructions and at all five cuts around the eight-bit pulse. A directed generation-order test completes an armed transfer through the real CRU API after vector entry and before acknowledgment; this checks the ledger, not an autonomous hardware completion timer.

Independent direct-API sweeps check all **256 eight-bit and 128 seven-bit logical values**, exact private-file bytes, busy polarity, no LDCR-only output, wrong-bit/duplicate pulse rejection, disabled/masked pending delivery, second-printer isolation and SERIAL behavior. Existing VDT alias/ready-side-effect checks run unchanged.

Historical limits at candidate preparation: complete DX10 initialization/BZYCHK/end-request/error06/timeout recovery, the actual DX10 interrupt workspace/dispatcher and scheduling, alpha's current overlay identity (SCI foreground 8 versus later listing 3), live LP01 output, printer timing fidelity, RP2040/SD/IGS were unproven. Later alpha evidence now demonstrates native VCON logging/LTS byte transfer and live file visibility after the unbuffered follow-up. **Automatic foreground/request completion remains unaccepted:** the user pressed F1 after observing partial output in FOREGROUND; SCI and complete output were then observed, with no other visible message. F1 semantics are not established. See HOST-VALIDATION.md for the current scoped result; do not promote this as a fully resolved LP01 implementation or hardware acceptance.

The report/evidence are in `co-scientist-outputs/LP01 printer handoff checkpoint/`. Source stays in this existing project; no duplicate project or zip was made.

Attribution: Frederico Carlos Wilhelms (operation and preserved evidence), Texas Instruments (LPDSR), Dave Pitts (sim990), Ralph Benzinger (preceding disassembly), Academia Co-scientist / Academia.edu, GPT-6.1 Sol (candidate, tests and documentation). Headless Linux cloud environment.
