# Samples & Demo Snippets

## 1. Host `framed-eoj` Demo (`demo_framed_eoj.sh`)
Run directly on Linux (no simulator required):

```sh
bash samples/demo_framed_eoj.sh
```

Demonstrates:
- Back-to-back Option A (`lp01-framed-eoj/1`) report separation with zero idle gap
- Lossless preservation of literal `6×FF` (`0C 0C 0C 0C 0C 0C`) and literal `DLE 'E'`, `'C'`, `'O'`, `'Z'` inside `DATA`
- DX10 `CR+FF` page-break conversion (`\r\x0c\r` → v1 `VT`) and uniform column-1 alignment

## 2. DX BASIC 3.1 Sample (`BASLOR.bas`)
Generates `SYS300.CBLTEST.BOUT` with **120 continuous lines** followed by **three 30-line pages** (ASA column-1 `' '` and `'1'`, 210 lines total).

Print on DX10 `LP01` without DX10's 61-line auto-eject:
```text
PF
  FILE PATHNAME(S):            SYS300.CBLTEST.BOUT
  ANSI FORMAT?:                YES
  LISTING DEVICE:              LP01
  DELETE AFTER PRINTING?:      NO
  NUMBER OF LINES/PAGE:        999
  PAGE EJECT BEFORE PRINTING?: NO
```

## 3. DX10 COBOL 3.2.1 Sample (`CL3.cob`)
Compiles with `XCCF` (`0 ERRORS, 0 WARNINGS`) and runs via `XCPF` to generate `SYS300.CBLTEST.COUT` (even 64-byte sequential records via `ASSIGN TO OUTPUT`, avoiding `PRINT`-class NUL bytes). Print with the same `PF` settings (`ANSI=YES`, `NUMBER OF LINES/PAGE=999`, `PAGE EJECT=NO`).
