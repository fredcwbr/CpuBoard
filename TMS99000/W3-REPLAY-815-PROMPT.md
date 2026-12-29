# W3 Replay Kit & Prompt — Replaying `S300D` REGEN on the 815-Cylinder `.dsk`

**Prepared:** December 29, 2026 (from W3 dry-run milestone `w3-shared-irq14-dryrun-20261229`)  
**Target Window:** Post-2027-01-05 (when the 815-cylinder SVS-corrected `system.dsk` from Alpha is available)  
**Reference Archive (803-cyl dry-run `.dsk` & evidence):**  
<https://drive.google.com/drive/folders/151H5jvnIjEqBZLitJ-SXldAODQo4aeYy?usp=sharing>

---

## 1. Copy-Paste Replay Prompt (for Another Machine / Agent)

> **Task: Replay W3 `S300D` Six-LP Shared-IRQ14 REGEN on the 815-Cylinder SVS-Corrected `SYS300` Disk**
>
> You are replaying the verified W3 `S300D` REGEN procedure from `CpuBoard` (`TMS99000`, branch `b_cosci_w1_local`, tag `w3-shared-irq14-dryrun-20261229`) onto the **815-cylinder SVS-corrected `SYS300` disk** (geometry `815 × 19 × 61 × 256` + 16 B header = `241,813,776` bytes; historical Dec 23 correction-time SHA-256 `8ffdf9ca6f90d5bfa2ccd260e0ceaa935676ed59b2bfe8cb95828479311dc445`, or the current operator-pinned Alpha working hash).
>
> **Rules & Safety Boundaries:**
> 1. **Never modify the original 815-cylinder `.dsk` in place.** Always copy it to a disposable working directory and verify before/after SHA-256 equality on the input file.
> 2. **Verify source continuity first:** Confirm `simlp01_candidate.h`, `simio.c`, `ti990_mux.c`, `test_w3_lp_shared_irq14.c`, `test_w3_target_lp_irq14.c`, and `tools/w3_replay_s300d_regen.py` are present from tag `w3-shared-irq14-dryrun-20261229` (or later accepted W3 commit).
> 3. **Run pre-flight W3 & retained regressions** (Normal + ASan/UBSan):
>    - `software/ti990_os/sim990/test_w3_lp_shared_irq14.c` (expect `1,096` checks, `0` failures)
>    - `tests/test_w3_target_lp_irq14.c` (expect `1,068` checks, `0` failures)
>    - `tests/run_w2_mux.py` and `software/ti990_os/sim990/run_multi_lp_attach.py --driver software/ti990_os/sim990/lp01-fixtures/LPDSR-linked.bin`
> 4. **Execute the automated W3 `S300D` REGEN & native `PF` LP printout harness** on the 815-cylinder image into a NEW evidence directory outside `CpuBoard`:
>    ```sh
>    python3 -B TMS99000/tools/w3_replay_s300d_regen.py \
>      --image /path/to/system-815cyl.dsk \
>      --expect-cylinders 815 \
>      --volume SYS300 \
>      --input-config D300 \
>      --system-name S300D \
>      --output-dir /path/outside/CpuBoard/w3-815cyl-evidence \
>      --save-regen-dsk
>    ```
>    *(Add `--expect-sha256 <hex>` if pinning a specific snapshot hash.)*
> 5. **Verify all required evidence outputs in `<output-dir>`:**
>    - `W3-REGEN-RECEIPT.json` status = `W3_REGEN_AND_PF_EVIDENCE_PASS`, `input_geometry.cylinders = 815`, `input_sha256_before == input_sha256_after`.
>    - `dx10-extracted/D$SOURCE.txt` shows Level 14 = `DATA WSPE,PCM` and `TABLE` entries `>019E` (`LP01`), `>023E` (`LP02`), `>025E` (`LP03`), `>027E` (`LP04`), `>029E` (`LP05`), `>02BE` (`LP06`) with isolated `PDLP01..PDLP06` / `MPLP01..MPLP06`.
>    - `dx10-extracted/ERRFIL.txt` is empty (`0` lines), `ALGSLIST.txt` ends with `*** ALGS - NORMAL TERMINATION ***`, `PGSLIST.txt` confirms `SYSTEM S300D BOOTABLE`.
>    - `lp-prints/`:
>      - `SVS` (`SHORT=YES`) succeeded on all six `LP01..LP06` (`PRIMARY SYSTEM IMAGE: S300D`, `SECONDARY SYSTEM IMAGE: D300`, `CONTROLLER ERRORS : 0`).
>      - Concurrent `ST01→LP02` + `ST02→LP05` `LTS` produced bit-identical outputs (`bit_identical: true`) with zero cross-printer mixing.
>      - Native DX10 `PF` (`PRINT FILE`) captured non-empty printer streams for `D$LIST` (`LP01`), `LINKMAP` (`LP03`), `PATCHFIL` (`LP04`), `ALGSLIST` (`LP05`), and `PGSLIST` (`LP06`).
>    - `regen-media/SYS300-S300D-815cyl-regen.dsk` (and `.dsk.gz`) preserved with `SHA256SUMS.txt`.
> 6. **Additional 815-cylinder post-check:** Boot the regenerated 815-cylinder `.dsk` in a disposable clone and run long-form `SVS` (`SHORT=NO`) + `CKD` on `DS01` to confirm `CONTROLLER ERRORS : 0` across all 815 cylinders (including cylinder 814) and `0000 MULTIPLY ALLOCATED ADUS`.
> 7. **Do not promote to pristine or flash hardware without explicit operator sign-off.** Archive the reference outputs and wait for operator acceptance (plus 6× `LP↔PTY↔lprip` framed-EOJ validation if running full W3 peer closure).

---

## 2. Accessories Included in This Repository

| Accessory | Path | Role |
|---|---|---|
| Automated REGEN + 6-LP + `PF` harness | `TMS99000/tools/w3_replay_s300d_regen.py` | Runs `XGEN` → `ALGS` → `PGS` → `IGS` → `S300D` reboot → 6-LP `SVS` / concurrent `LTS` / native `PF` printouts; supports both 803-cyl and 815-cyl DS300 containers |
| Embedded TI-990/10 1024-byte Boot ROM | `TMS99000/include/ti990_bootrom.h` | First 1024 bytes match pinned SHA-256 `3a9e977cff665e8235f0b0de5bbd99c9837c23030cfcf514e17a6655fea58d13`; extracted automatically by the replay script |
| Host shared-IRQ14 `TB 15` / `PCM` implementation | `TMS99000/software/ti990_os/sim990/simlp01_candidate.h`, `simio.c` | Opt-in `-DSIM990_LP01_CANDIDATE` parallel LP adapter with effective CRU-window `TB 0` resolution for `R12 = base + >001E` |
| RP2040 target shared-IRQ14 implementation | `TMS99000/src/ti990_mux.c` | Matching `TB 15` non-destructive enable-gated probe, `SBO 14`/`SBZ 14`, `irq_en`-gated IRQ refresh, and `IRQ4` exclusion |
| Host 6-LP shared-IRQ14 unit test | `TMS99000/software/ti990_os/sim990/test_w3_lp_shared_irq14.c` | 1,096 checks exercising real DX10 `PCM`/`TABLE` on `sim990` CPU |
| Target 6-LP shared-IRQ14 unit test | `TMS99000/tests/test_w3_target_lp_irq14.c` | 1,068 checks exercising real DX10 `PCM`/`TABLE` on `tms99000` target CPU |
| W3 design & dry-run record | `TMS99000/W3-SHARED-IRQ14.md` | Full W3 design record, ARM budget, dry-run evidence, and reference archive URL |
| Reference 803-cyl dry-run `.dsk` & handback | Google Drive folder (`151H5jvnIjEqBZLitJ-SXldAODQo4aeYy`) | Reference artifact from the Dec 29, 2026 803-cyl dry-run for future cross-experiment comparison |

---

## 3. Host Machine Requirements

- Linux x86-64 (or POSIX with PTYs and loopback TCP), **GCC** (C99/C11 + `-pthread`), **Python 3.10+** (standard library only — zero pip packages required).
- For optional RP2040 ARM firmware rebuild: `arm-none-eabi-gcc` (12.2.1), `cmake`, `ninja`, `pico-sdk` (2.3.1), `PICO_BOARD=vcc-gnd_yd-rp2040_16m`.
- Free disk space: ~1.2 GiB temporary space for disposable working copy + saved regenerated `.dsk` (~242 MB) + `.dsk.gz` + `PF` printout evidence.

---

## 4. Manual / Interactive Fallback Procedure (If Running by Hand in `sim990`)

1. Build candidate `sim990` with `-DSIM990_LP01_CANDIDATE` and attach six printers on IRQ 14 in `session.cfg`:
   ```text
   a v0/u >100 10 24300
   a v1/u >120 10 24301
   a v2/u >140 10 24302
   a v3/u >160 10 24303
   a t0 >F980 11 NULL
   a m0 >F880 9 NULL
   a p1 >180 14 lp01.out
   a p2 >220 14 lp02.out
   a p3 >240 14 lp03.out
   a p4 >260 14 lp04.out
   a p5 >280 14 lp05.out
   a p6 >2A0 14 lp06.out
   a d0 >F800 13 working.dsk
   ```
2. Boot `D300` via monitor `b d0`, connect ST01, press F1 + `!`, and optionally run `IDT` to initialize date/time.
3. Run **`XGEN`**: `DATA DISK/VOLUME = DS01`, `INPUT CONFIGURATION = D300`, `OUTPUT CONFIGURATION = S300D`.
   - At `DEVICE TYPE?`, enter `LP` five times (`FILE`, `PARALLEL`, `NO`, `60`, CRU `>0220`, `>0240`, `>0260`, `>0280`, `>02A0`, all `INTERRUPT = 14`).
   - Press blank Return → at `NEXT?` type `BUILD` → at `BUILD? (YES)` type `YES` → wait for `***** GEN990 TERMINATED *****`.
4. Run **`ALGS`**: `DATA DISK = DS01`, `TARGET DISK = DS01`, `SYSTEM NAME = S300D`, listings blank → wait for batch completion (`*** ALGS - NORMAL TERMINATION ***` in `DS01.S$SYSGEN.S300D.ALGSLIST`, `ERRFIL` empty).
5. Run **`PGS`**: `DATA DISK = SYS300`, `TARGET DISK = SYS300`, `SYSTEM NAME = S300D`, listing blank → wait for batch completion (`SYSTEM S300D BOOTABLE` in `DS01.S$SYSGEN.S300D.PGSLIST`).
6. Run **`IGS`**: `TARGET DISK = SYS300`, `SYSTEM NAME = S300D` → verify `PRIMARY SYSTEM = S300D`, `SECONDARY SYSTEM = D300`.
7. Restart `sim990` and boot `b d0` → confirm `DX10 "S300D   " SYSTEM IPL`.
8. Exercise all six LPs (`SVS` to `LP01..LP06`, concurrent `LTS` from ST01→`LP02` & ST02→`LP05`) and run **`PF`** (`ANSI FORMAT = NO`, `DELETE AFTER PRINTING = NO`, `PAGE EJECT = NO`) for:
   - `DS01.S$SYSGEN.S300D.D$LIST` → `LP01`
   - `DS01.S$SYSGEN.S300D.LINKMAP` → `LP03`
   - `DS01.S$SYSGEN.S300D.PATCHFIL` → `LP04`
   - `DS01.S$SYSGEN.S300D.ALGSLIST` → `LP05`
   - `DS01.S$SYSGEN.S300D.PGSLIST` → `LP06`
