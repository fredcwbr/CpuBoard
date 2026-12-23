# TI990 batch 1D Life — BASIC and COBOL

**Implemented:** two unattended ports of Nakazoto’s radius-2 B23/S24 rule, generating **500 evolved states, each 133 printable columns wide**. The seed is generation 0 and is not printed; row 1 is generation 1, and row 500 is generation 500. No reseeding, terminal input, headings, generation labels, or extra blank rows interrupt the pattern.

**Validation (v0.2, 2026-12-23 — Native DX BASIC 3.1 & DX10 COBOL 3.2.1 Verified):** Both sources have been updated with the minimal native dialect fixes discovered on live `SYS300` (removed `50 ON ERROR 900` in `LIFE133.bas` for 1980 DX BASIC 3.1; replaced `DIVIDE ... REMAINDER` with `DIVIDE ... GIVING` + `COMPUTE` and added non-`COMP` `GEN-DISP` for `DISPLAY` in `LIFE133.cob` for DX10 COBOL 3.2.1). Both passed host `verify.py` (7/7) **and** executed natively on live DX10 (`XCCF` `0 ERRORS, 0 WARNINGS`, `XCPF`, and DX BASIC 3.1 `RUN` → `480 BYE`). Captured `LP01` outputs from BASIC and COBOL matched each other byte-for-byte (`d302edee...`, 66,737 B) and matched `expected-500x133.txt` (`SHA-256 = 32fa9cf2439e98dc378b8b241008fd5f27b828b3b6417e9c724830ac911e5f7b`). See [CHANGELOG.md](CHANGELOG.md). *(Note: `XB` batch submission wrappers `RUNBASIC.sci`/`RUNCOBOL.sci` remain candidate batch streams; native verification used foreground BASIC `RUN` and `AS` + `XCPF`.)*

## Files

- `LIFE133.bas` — numbered TI BASIC source; exits with a numbered `BYE`, rather than waiting at the BASIC prompt.
- `LIFE133.cob` — fixed-format TI COBOL source; finishes with `STOP RUN`.
- `RUNBASIC.sci`, `RUNCOBOL.sci` — candidate native SCI batch streams. Both use synchronous `.BID` and an explicit `.STOP`; they do not install or replace any SCI procedure.
- `expected-500x133.txt` — **host-generated reference**, not native output: 500 ASCII/LF lines of 133 characters; trailing blanks matter.
- `verify.py` — reproducible subset-execution checks and decoded-output comparison. This is a test harness, not a general BASIC/COBOL implementation.
- `CHANGELOG.md` — implementation and evidence limits.

## Rule, geometry, and starting state

```text
neighbors = current[i-2] + current[i-1]
          + current[i+1] + current[i+2]

birth:     dead cell becomes live for counts 2 or 3
survival:  live cell remains live for counts 2 or 4
```

Both implementations use separate current/next arrays. Indices **3..135** are the 133 active cells; **1, 2, 136, 137** are explicitly cleared, permanently dead guard cells. There is no wraparound. The center is excluded from the neighbor count. Every next state is calculated before the current state is changed.

Both ports use the same small repeatable pseudo-random seed generator, rather than incompatible implementation-specific random functions:

```text
s = 73
for each active cell from left to right:
    s = (5*s + 1) modulo 1024
    cell = 1 if s < 512, else 0
```

This is a reproducibility choice for initialization only; it does not alter Nakazoto’s transition rule. Its largest intermediate value is 5116, within a signed 16-bit integer. Changing the seed requires the corresponding source change in both languages and regeneration of the reference.

### What “133 columns” means here

**133 printable cells**, not 132 cells plus an ASA control column. Cell 1 is real pattern data. Print with **ANSI FORMAT = NO**, not ASA/ANSI interpretation of the first character.

The ports write native sequential **disk report files**, then terminate. TI’s DX10 COBOL documentation requires even sequential logical-record lengths, so both programs append **one blank storage pad**, making **134 bytes per native data record**. The first 133 bytes are the requested pattern; byte 134 is always blank. This pad is not a 134th simulated cell or a carriage-control byte. The LF reference omits only this extra pad and retains all spaces within the 133-column row.

A conventional 132-column printer/renderer is not automatically a 133-column printer. Confirm the current LP01/rendering profile supports 133 printable columns before submitting the full report; do not silently truncate a cell or reinterpret column 1. If “133 columns” was intended to mean a 133-byte ASA record with 132 visible cells, that is a different layout, not the default supplied here.

There are no application-inserted form feeds or fixed page-height assumptions. Continuous forms can paginate normally without changing the 500 data generations.

## Native staging and execution

Use the accepted post-BASIC/COBOL SYS300 environment and its existing safeguards. These are **new program sources and job streams**, not an instruction to replay installation, modify the OS, reinstall tasks, promote a baseline, or restart a running session. A first native trial should use the existing approved working-copy workflow, not the frozen checkpoint.

### 1. Stage native text records

Host LF text is **not** a DX10 disk-image format. Use the established native editor or a separately verified record-aware transfer path. Preserve all leading spaces in COBOL; columns 1–6 are blank, column 7 is the comment indicator, and source ends by column 72. BASIC and SCI lines fit within 80 columns.

Suggested **new, unused** guest pathnames:

| Host source | Guest pathname |
|---|---|
| `LIFE133.bas` | `SYS300.LIFEBSRC` |
| `LIFE133.cob` | `SYS300.LIFECSRC` |
| `RUNBASIC.sci` | `SYS300.LIFEBJOB` |
| `RUNCOBOL.sci` | `SYS300.LIFECJOB` |

All names fit the eight-character component limit. Read back the staged sources before running/compiling. Stop on a name collision; do not replace or delete existing files. The jobs also require unused output/log names listed below. The examples use the SYS300 root to avoid assuming a new directory already exists; adjust all corresponding names consistently if a dedicated application directory is preferred.

### 2. BASIC: run the native batch stream

The BASIC job sets the program-start synonym `BA$INT` to `SYS300.LIFEBSRC` and bids the existing BASIC task **>8B on LUNO >10**, requesting **>18 = 24 KiB** workspace. It is derived from the already-recovered BASIC launcher’s synonym/task interface. The startup synonym’s automatic execution and numbered `BYE` on this exact DX 3.1 installation require a first native check; they have not been inferred from the small historical Hello World test.

Before submission, require unused `SYS300.LIFEBOUT` and `SYS300.LIFEBLOG`. BASIC `OPEN ... OUTPUT` is not a no-clobber operation. Do not run twice against the same retained result name.

At SCI, invoke **XB** using its prompts:

```text
INPUT ACCESS NAME:    SYS300.LIFEBJOB
LISTING ACCESS NAME:  SYS300.LIFEBLOG
```

The program writes `SYS300.LIFEBOUT`, closes it, then executes:

```basic
480 BYE "LIFEB COMPLETE: 500 GENERATIONS, 133 COLUMNS"
```

*(Historical note: line `50 ON ERROR 900` was replaced with a `REM` for 1980 DX BASIC 3.1 compatibility, leaving `900 BYE` as an unreachable historical handler.)* A partial output must not be accepted as a result. The success message is a useful observation, not a replacement for checking all records. The numbered `BYE` also allows an explicitly initiated foreground `RUN "SYS300.LIFEBSRC"` to terminate BASIC instead of returning to its prompt; it must not be used unintentionally inside a workspace containing unsaved work.

### 3. COBOL: compile once, then run in batch

Use the installed **XCCF** compiler procedure, with explicit responses:

| Prompt | Response |
|---|---|
| SOURCE ACCESS NAME | `SYS300.LIFECSRC` |
| OBJECT ACCESS NAME | `SYS300.LIFEOBJ` — must be new |
| LISTING ACCESS NAME | `SYS300.LIFECLST` — must be new |
| OPTIONS | blank |
| PRINT WIDTH | `80` |
| PAGE SIZE | `55` |
| PROGRAM SIZE | `1000` |

**Require zero errors and zero warnings before execution.** A created object or an echoed source listing is not evidence of a clean compilation. Preserve diagnostics if native syntax differs; do not run a failed or old object. The application is self-contained; this route uses the existing direct object runtime, not a guessed LINK/install step. Compilation is separate from the unattended run so that a failed compile cannot accidentally fall through into executing a stale object.

Require unused `SYS300.LIFECOUT`, `SYS300.LIFECMSG`, and `SYS300.LIFECLOG`. Then invoke **XB**:

```text
INPUT ACCESS NAME:    SYS300.LIFECJOB
LISTING ACCESS NAME:  SYS300.LIFECLOG
```

The job sets the complete output synonym `LIFERPT=SYS300.LIFECOUT` and bids the existing runtime **>8A on LUNO >10**, using the installed XCPF parameter order and `.S$SYSLIB.RCBMSG`. It keeps runtime diagnostics in `SYS300.LIFECMSG`, separate from pattern data and the batch listing. The output `SELECT` uses non-printer sequential `OUTPUT`, avoiding the carriage-control additions that TI documents for the `PRINT` device class.

All output operations check `FILE STATUS`. An open/write/close error reports the status and completed-generation count without an `ACCEPT`; it then stops. No nonzero SCI completion-code contract is claimed for this error path. Check diagnostics and report completeness even if the job appears to have ended normally. Do not run BASIC and COBOL jobs concurrently on a first target trial; they use existing shared language tasks and the current session’s resources.

### 4. Check, then print

Require:

1. A clean native compile for COBOL and normal execution/termination evidence for each job.
2. Exactly **500 data records**, each containing 133 pattern characters plus one blank pad; no prompts/headings in the data.
3. Only space or `*` in the pattern, and exact BASIC/COBOL/reference agreement after removing the single storage pad.
4. No runtime error diagnostics or incomplete output. Native directory record counts can include an EOM record; do not confuse directory accounting with the number of data generations.

After a **record-aware ASCII/LF or CRLF export** of each report, compare it using the host harness below. It accepts 133-character rows or 134-character rows with one extra trailing blank. It does not parse raw DX10 blocks or a mixed LP01 spool stream.

For native **PF**, after verification, use the accepted dialog:

```text
FILE PATHNAME(S):       SYS300.LIFEBOUT
ANSI FORMAT?:          NO
LISTING DEVICE:        LP01
DELETE AFTER PRINTING?: NO
```

Print `SYS300.LIFECOUT` separately using the same settings. Keep the existing approved spool routing. PF may add its own pagination or line-ending effects; this delivery does not change PF, LP01, the DSR, the host spooler, or printer completion behavior. In particular, printing/closing a file is not claimed to resolve the outstanding historical LP01 job-end/F1 behavior.

## Reproduce the host checks

From this project directory:

```sh
python3 -B verify.py
python3 -B verify.py --check-report expected-500x133.txt
# Substitute a new decoded native export for the reference path above.
# To generate another reference, choose a path that does not exist:
python3 -B verify.py --expected /tmp/life-reference-new.txt
```

Checks execute the checked-in BASIC statements and COBOL procedure paragraphs using deliberately narrow, allowlisted in-memory models. They cover all 500 default cycles, exact record shape and padding, guard preservation, normal termination, all 32 neighborhoods through both source rule sections, and modeled COBOL open/write/close failures. SCI text is checked for width, explicit termination, and synchronous bidding. **TI parsing, arithmetic representations, task startup, actual I/O, BASIC error dispatch, and physical printing are not emulated or proven.**

The LF reference is **67,000 bytes** with SHA-256:

```text
32fa9cf2439e98dc378b8b241008fd5f27b828b3b6417e9c724830ac911e5f7b
```

## References and provenance

1. Nakazoto. (2026, July 11). *1DLIFE.BAS*, CenturionComputer repository, commit `7517b596ece82c5e3b2febe16bcc8c364a7f52ea`. [Pinned source](https://github.com/Nakazoto/CenturionComputer/blob/7517b596ece82c5e3b2febe16bcc8c364a7f52ea/Software/New%20Software/1DLIFE.BAS). Rule and double-buffering basis; this is not based on the unmerged two-bit optimization PR.
2. Texas Instruments Incorporated. (1983, December 1). *TI BASIC Reference Manual*, part 2308769-9701, Change A. §§3.13–3.14 (RUN/BYE, printed 3-11–3-13), 5.4.4 (255-character strings), 5.6.1 (DIM requires constant dimensions), 5.9.2 (`&` concatenation), 6.3–6.5 (OPEN/CLOSE/PRINT). [Scan](http://bitsavers.informatik.uni-stuttgart.de/pdf/ti/990/basic/2308769-9701A_BASIC_refMan_Dec83.pdf). Relevant pages read from the existing workspace copy; this later manual is syntax evidence, not proof of all features in the installed 1980 DX BASIC 3.1 build.
3. Texas Instruments Incorporated. (1980, March 24). *990 COBOL II: Developing the 990 COBOL User Environment*. Supports COBOL release 3.2 and DX10 release 3.3. Appendix A, printed A-6–A-8, and §6.2: TI file structure and native batch examples. [Scan](http://bitsavers.informatik.uni-stuttgart.de/pdf/ti/990/cobol/DX10_COBOL_II_Student_Guide_Mar80.pdf).
4. Texas Instruments Incorporated. (1985, March). *DX10 COBOL Programmer’s Guide*, part 2270521-9701, revision C. §§2.3.4, 2.7.1.1, 6.1.1–6.2.1: batch streams, even sequential records and PRINT-class control additions, output synonyms, and direct object execution. [Scan](http://bitsavers.informatik.uni-stuttgart.de/pdf/ti/990/cobol/2270521-9701C_DX10_COBOL_Programmers_Guide.pdf). Relevant pages inspected; later-release evidence is distinguished from installed 3.2.1 execution.
5. Existing project evidence: `../../TI-990 SYS300 software catalog recovery/BASIC-INSTALL-PAUSED-CHECKPOINT.md`, `COBOL-COLD-RESTART-20261217.md`, and `POST-BASIC-COBOL-PRISTINE-CHECKPOINT.md`. These establish the recovered BASIC launcher interface and accepted vendor COBOL baseline, not acceptance of these new ports.

Prepared for **Frederico Carlos Wilhelms**, with AI assistance from **Academia Co-scientist / Academia.edu**, running **GPT-6.1 Sol** in a remote headless Linux environment (Python source-level testing), and **Antigravity** (live DX10 verification). Original automaton program attribution: **Nakazoto**. TI dialect/runtime attribution: **Texas Instruments**. The TI990/SIM990 project context credits **Dave Pitts** and the original contributors separately. No new upstream licensing permission is asserted; native DX BASIC 3.1 and DX10 COBOL 3.2.1 execution was verified on `SYS300` on December 23, 2026 (`XB` batch wrappers remain candidate batch streams).
