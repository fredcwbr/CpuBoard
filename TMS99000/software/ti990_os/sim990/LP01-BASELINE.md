# LP01 baseline/sequence harness (not a printer repair)

`test_lp01_baseline.c` uses the real `stepprog()` CPU and real CRU/device dispatch from this project. It loads the hash-frozen 1,086-byte linked LPDSR from the sibling LP01 checkpoint folder. `run_lp01_baseline.py` builds in a temporary directory, runs both this harness and the existing CRU TB regression, and removes its build products.

**An exit status of zero means the known broken baseline was reproduced—not that LP01 printing works.** There is no production simulator patch, reference printer adapter, boot, disk access, terminal connection, or live test.

## Run in an isolated offline checkout

From this project directory, with the preserved checkpoint fixture available:

```sh
python3 run_lp01_baseline.py --output-dir /tmp/lp01-evidence
python3 run_lp01_baseline.py --sanitize --output-dir /tmp/lp01-evidence
```

This is not an instruction to run anything in alpha's active simulator. Evidence names are variant-specific and the runner refuses to overwrite existing results. Use `--fixture PATH` for another location of the **same hash-frozen module**, not a modified driver. GCC and the existing project's host dependencies are required. Sanitized mode halts on ASan/UBSan errors and enables leak detection.

The runner records source hashes, revision and tracked diff, working-tree status, compiler/flags, assertions, the old regression summary, and instruction traces. It validates the frozen input before compiling and verifies source/fixture bytes are unchanged afterward. Compilation warnings from the inherited sources remain; the runner records their count and stderr hash. Any unexpected assertion, process failure, or sanitizer error fails the run. Fixture mismatch is BLOCKED.

## Implemented scope

- Selected/alternate mode branch.
- TB13 gate with EQ initially clear/set, and combined mode-selection-to-gate execution.
- Exact initialization writes through the boundary before >5F3E; naturally requested startup IRQ14 observed.
- Actual LPINT snippet through `B *R6`, entered explicitly; no CPU interrupt scheduler is claimed.
- 102 diagnostic character snippets: 17 input bytes × widths 7/8 × flags >0001/>0003/>0005. These **start after the blocked gate** at >5D64 without patching code or overriding TB. They exercise CPU MOVB/folding/INV, LDCR data/count, SBZ/NOP/SBO sequences, and baseline immediate output.
- Direct PRINTER/SERIAL TB11/13/14, enable/disable/bit15 behavior, plus the existing exhaustive CRU TB regression.

The wrappers rename the real CRU functions only in the test translation unit; they record calls then delegate unchanged. No alternate device behavior, forced readiness, changed transfer bytes, or candidate repair is injected. A private `tmpfile()` is flushed/read for observations, never a live FILE. The trace marks unavailable latch/pending/strobe fields null. `stepprog()` does not perform CPU IRQ delivery; that fact is explicit in every trace row.

### Corrected folding oracle

Actual CPU execution confirmed `SLA R0,14` tests original mask **>0004** for carry. Flag >0003 still folds lowercase; >0005 bypasses folding. This corrects the earlier inspection/specification's mask >0002 / fixture >0003 interpretation. Generated flag >0001 and the TB13 dead gate are unaffected.

## Not implemented or accepted

No candidate ready/busy model, parallel latch, accepted-edge policy, complete masking/interleaving test, exhaustive latch sweep, multi-device printer acceptance, two-character DX10 request lifecycle, timeout recovery, or live/RP2040 acceptance. No P03–P13 candidate acceptance claim is made. The existing regression count is evidence for that suite only, not for every possible emulator behavior.

The production `simio.c`, `simops.c`, and other emulator sources remain byte-for-byte unchanged. New harness files must remain separate from the normal simulator build. Preserve all unrelated project work; stage only the named harness/documentation files.

Credits: Frederico Carlos Wilhelms (operation/evidence), Texas Instruments (LPDSR), Dave Pitts (sim990), Ralph Benzinger (preceding xdt99 disassembly), Academia Co-scientist / Academia.edu, GPT-6.1 Sol (harness and documentation, headless Linux cloud environment).
