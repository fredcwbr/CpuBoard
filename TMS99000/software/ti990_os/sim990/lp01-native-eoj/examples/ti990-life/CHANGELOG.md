# Changelog

## 0.1 — December 23, 2026

- Added TI DX990 BASIC and fixed-format TI DX10 COBOL ports of Nakazoto’s radius-2 B23/S24 automaton.
- Defined 133 visible cells, four explicitly dead guards, a common repeatable seed (73), and exactly 500 updates/output generations (1–500).
- Used two buffers in both languages; no dependency on the unmerged optimization PR.
- Added disk report output: 133 pattern bytes plus a blank even-record pad. No ASA control column is hidden inside the 133 cells.
- BASIC uses constant DIM bounds, TI string concatenation, an explicit output record size, ON ERROR, CLOSE, and a numbered BYE for unattended termination.
- COBOL retains the validated vendor division/configuration structure, uses file-status checks without input prompts, and terminates with STOP RUN.
- Added candidate SCI job streams using existing task IDs >8B and >8A, LUNO >10, and explicit .STOP termination; no installer/procedure replacement or .QBID path.
- Added an independent 500-by-133 LF reference, narrow actual-source subset executors, exhaustive local-rule checks, modeled COBOL I/O-failure checks, and decoded-report comparison.
- Documented native staging, separate compile acceptance, batch submission, print-width/record-padding distinctions, references, and outstanding target validation.

**Evidence boundary:** host source-level models pass; native DX BASIC 3.1 execution, DX10 COBOL 3.2.1 compilation/execution, startup/batch services, native file creation, and 133-column LP01 printing have not been tested. No emulator, guest, existing media, Alpha runtime, installed language task, or old result was changed. This is an implementation candidate, not a claimed native acceptance result.

Prepared for Frederico Carlos Wilhelms. Original program: Nakazoto; dialect/runtime: Texas Instruments; TI990/SIM990 context: Dave Pitts and original contributors. AI assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux/Python environment.
