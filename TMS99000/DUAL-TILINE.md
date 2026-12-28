# Dual TILINE / eight DS300 candidate

Date: December 13, 2026. Base: `fredcwbr/CpuBoard` main at `7c2bac55aed9dfbd3b6aee71a8ff3a79a6029cff`. Local work branch: `b_cosci_dual_tiline`.

**Controller support is a host-tested candidate. Eight private native DS300 filesystems now exist: SYS300, SYSBACK, and six user/SYSGEN volumes.** Native GEN990/ALGS/PGS produced D300 with eight devices; assembly/linking had zero errors/warnings and patching reported zero errors. All eight passed bounded native CKD checks. Primary archived-ROM boot passes. Independent C1 backup software IPL, SCI, filesystem reads, CKD and normal warmstart pass with C0 absent; **the archived-ROM C1 bootstrap attempt timed out before the IPL banner and remains unresolved.** BASIC/COBOL/FORTRAN installation and target hardware acceptance remain pending. All guest execution used disposable remote-cloud working media. Alpha, SD cards and RP2040 were not accessed; no remote changes were pushed.

## Requested layout

| Controller | TPCS bank | IRQ proposal | Local unit | W6 select (high-byte low nibble) | Host attachment | exFAT filename | Intended content |
|---|---|---|---|---|---|---|---|
| C0 | >F800–>F80F | 13 | 0 | 8 | D0 | DS10_0.DSK | VCON-derived system and merged compatible tools |
| C0 | same | 13 | 1 | 4 | D1 | DS10_1.DSK | User/SYSGEN space |
| C0 | same | 13 | 2 | 2 | D2 | DS10_2.DSK | User/SYSGEN space |
| C0 | same | 13 | 3 | 1 | D3 | DS10_3.DSK | User/SYSGEN space |
| C1 | >F820–>F82F | 12 | 0 | 8 | D4 | DS10_4.DSK | Backup system |
| C1 | same | 12 | 1 | 4 | D5 | DS10_5.DSK | User/SYSGEN space |
| C1 | same | 12 | 2 | 2 | D6 | DS10_6.DSK | User/SYSGEN space |
| C1 | same | 12 | 3 | 1 | D7 | DS10_7.DSK | User/SYSGEN space |

These are attachment identities, not established DX10 DS01–DS08 assignments. The new address/IRQ pair must be generated into the guest configuration; an existing single-disk VCON cannot discover it merely because host attachments exist. C1 uses a distinct IRQ to avoid introducing shared-IRQ aggregation semantics. Confirm IRQ12 is free in the chosen source configuration. >F810 remains unpopulated. >FF00 is boot-ROM space, NOT a second-controller alias.

DS300 geometry is **803 cylinders × 19 heads × 61 sectors × 256 payload bytes, no overhead**. This is Dave Pitts's `utils-1.5.2` `utils/simdsk.h` model definition, not a claim about the performance or usable capacity of original hardware. There are 930,677 sectors, 238,253,312 payload bytes per disk, or 238,253,328 bytes including the 16-byte big-endian container header. Eight payloads total 1,906,026,496 bytes; six user disks total 1,429,519,872 bytes, before filesystem overhead. File names retain `DS10_` for compatibility; the parsed header, not the name, identifies geometry.

## Implementation

### RP2040 / native core

- `ti990_mmu_add_io` registers independent, nonoverlapping banks in >F800–>FBFF. Empty-slot reads AND writes time out without modifying RAM. User-map addresses remain RAM; the boot-ROM overlay remains distinct.
- Each `ti990_ds10_t` owns its registers, backend context, geometry/readiness/write-protection for four local units, address, counters, and IRQ level. `ti990_ds10_configure(..., true)` selects reference-compatible one-hot unit encoding 8/4/2/1.
- **Compatibility boundary:** `ti990_ds10_init` alone retains the old binary 0/1/2/3 convention for existing harnesses/callers. Configured dual-controller firmware uses one-hot encoding. Do not mix conventions or silently treat zero-select as unit zero.
- CHS no longer uses hardcoded WD500 dimensions or wraps invalid cylinders to zero. STORE_REGS uses selected-drive geometry. For DS300 its three words are **>1E80 >3D00 >9B23**. Aligned, even-count transfers and physical-DMA bounds are checked before transfer. A range over the disk end is rejected before media I/O.
- Read/write transfers can cross sector, head, and cylinder boundaries. A 288-byte transfer here means 256 bytes from one DS300 sector and 32 from the next—not a 288-byte-sector disk.
- exFAT mounts eight files, parses and length-checks container headers, and binds file indices 0–3 and 4–7 to independent controller-local banks. 288-byte payload/96-byte overhead DS10 installers are explicitly rejected on this native path; they must be read through the reference host and installed/copied filesystem-aware.
- Headerless images retain the historical WD500 default. DS300 media must have an exact, validated container header; do not use headerless DS300 files with this auto-attachment path. Small headerless synthetic/legacy files remain bounded by their file length; their reported geometry is not inferred from size.
- Raw SD and flash fallbacks are a SINGLE primary medium, never eight aliases. Missing secondary media stay offline. Flash's existing bounded dirty cache is not a persistent disk implementation.
- `main_rp2040.c` wires the two banks and eight exFAT slots. The monitor's direct-storage helper still attaches to C0; it does not gain a secondary-controller boot command in this patch. The native `main_host --mon` also retains its old single mock-disk harness: use the reference simulator for file-backed dual-controller sessions.

### Reference host simulator

The reference already dispatched by controller address. The old D0–D3 naming and unit-mask construction prevented eight independently named attachments. D0–D7 now select `(8 >> (disk_number % 4))` on the explicitly supplied controller address. Attachment validation rejects out-of-range names, misaligned controller banks, duplicate controller/unit pairs, non-disk address conflicts, and inconsistent IRQs within a bank before replacing a disk. D0–D3 remain unchanged. A disk-unit lookup additionally requires device type DISK. The end-of-cylinder seek-error path now initializes its status words rather than OR-ing into uninitialized values.

No existing CRU/VDT or LP01 implementation was replaced. Reference-source headers, vendor attributions and licensing notices are preserved.

A subsequent native-media probe exposed an independent reference-host concurrency defect: clock/terminal workers and CPU dispatch shared a non-atomic interrupt request bitmap. A real-`simio.c` concurrent IRQ5/IRQ13 regression lost requests in 120/10,000 pre-fix rounds. C11 atomic bitmap set/clear updates reduced this to zero in three 10,000-round normal repeats and the strict ASan/UBSan run; the regression is now in the runner. This changes reference interrupt bookkeeping, not native firmware IRQ behavior, and does not certify other emulator fields as thread-safe. Pre-C11 Windows compilers are not validated. A guest-copy stall motivated this investigation, but that stall's cause and recovery require separate guest evidence.

## Reproduce tests

From `TMS99000/`:

```sh
python3 tests/run_dual_tiline.py
python3 tests/run_dual_tiline.py --sanitize --controllers-only
```

The runner compiles production MMU/controller/exFAT/CPU sources, runs the original native self-tests, compiles the reference simulator sources, exercises real attachment/gettiline/puttiline/dskdocmd paths, and runs the existing CRU regression. Build products and sparse synthetic images live only in temporary directories and are removed when the runner exits. The native fixture presents full DS300 logical lengths through a synthetic exFAT block backend; the reference fixture creates eight sparse files with exact DS300 lengths and synthetic contents. Neither contains any TI system software. Printed CHS/DMA transactions are reproducible, not a guest installer transcript.

Additional existing `run_lp01_baseline.py`, `run_lp01_candidate.py`, and `run_lp01_visibility.py` suites were run separately with scratch-only output directories. See the commit message and handoff for test totals, warnings, and actual scope.

**Pre-existing CPU sanitizer findings:** an initial full sanitized run reported signed left shifts of negative values in unchanged `src/tms99000.c:532` (branch displacement) and `:822` (DIVS high word). This patch leaves unrelated CPU code unchanged. The runner now sets UBSan to halt on its first finding rather than printing an overall PASS after recoverable UBSan diagnostics. The full `--sanitize` run therefore fails in the original native CPU self-tests; the explicitly scoped `--sanitize --controllers-only` run tests both new controller paths and the reference CRU regression without claiming that the entire CPU core is sanitizer-clean.

## Boundaries and pending work

- No Pico SDK or `arm-none-eabi-gcc` exists in this sandbox. No ARM target link, BSS measurement, flash, hardware DMA, or SD-card persistence test is claimed.
- Native FORMAT, READ_UNFMT, and WRITE_UNFMT now fail explicitly instead of silently reporting success for unimplemented operations. This candidate does **not** claim low-level native formatting or full controller fidelity. Use the reference host/native guest utilities for media preparation, then transfer validated prepared images to RP2040.
- Native aligned transfer handling is deliberately narrower than all reference rounding behavior. Reference byte-at-a-time DMA and partial-write behavior have not been redesigned. Neither path promises atomic multi-sector I/O. A backend failure can leave completed earlier sectors in RAM/on disk; the native fixture explicitly tests this.
- IRQ tests establish separate core pending bits and reference request levels, not electrical bus timing, level-sensitive reassertion fidelity, or shared-level arbitration.
- Compatible additional language/tool merging and application acceptance remain pending. Eight native filesystems, D300 generation, loader registration and host boots now have separate evidence. C1 software IPL is NOT proof of successful C1 archived-ROM reset entry or RP2040 recovery. Enlarging a WD500 image or editing its header is NOT DS300 filesystem expansion.
- DX10 runtime names depend on the boot medium. In the C0 preparation session SYSBACK was DS05; after C1-only software IPL it is **DS01 at >F820**, despite host D4 / exFAT DS10_4.DSK. Native CKD must use the measured runtime drive, not an assumed host-slot-to-DSxx identity. A DS05 check in the backup-only session did not complete; the correctly addressed DS01 check passed.
- Native IDT accepted 1989 and SDT verified it. Year 2026 returned 0202 PARAMETER OUT OF RANGE. No date-handling change was included. Native CSF was tested with 512K memory, 256-byte sectors and 240 initial roll ADUs; review those parameters for another target memory configuration.

## Native media checkpoint and reproducible boot checks

1. The user-supplied December 13 VCON source hash `a2be19ec87d0c17a2313ba92bc1fd73ed8f8d7460034bf8d2560d4550d7d05f1` matched the targeted preserved-source manifest. The upload remained unchanged; only a working copy was booted.
2. Native IDS rejected its >7C00 seek with 001D. Rather than masking that seek, unmodified Dave Pitts `mkdisk` 1.5.2 prepared virtual DS300s using its documented 0xA5 marker; native INV created their filesystems. Physical surface formatting is not claimed.
3. Native CD transferred the system between geometries, and native CSF created roll/crash/print files. Native MVI registered S$PROGA, S$OVLYA, S$LOADER and system image names. Native GEN990/ALGS/PGS/TGS/IGS created and selected D300 while retaining VCON fallback. No preserved-source selector was manually patched.
4. D300 retained four TI911 terminals, LP01 >0180 IRQ14 and SCI foreground 8; it added DS05–DS08 at >F820 IRQ12 alongside DS01–DS04 at >F800 IRQ13. Native INV/SVS exercised every unit; native CD copied SYS300 to distinct SYSBACK across banks. Native CKD reported zero multiply allocated ADUs on all eight, with no captured directory/allocation-error markers.
5. `tests/run_media_boot.py` builds the real reference emulator and clones a supplied private image into a temporary directory. It verifies input and ROM hashes, attaches only the selected disk, reaches SCI, verifies long SVS including actual runtime DS01/TILINE mapping, and executes CKD on that runtime boot disk. The original image is rehashed unchanged; the disposable clone is removed. Exact transmitted/received bytes are saved in compressed JSONL. No TI media or ROM is in this source patch.
6. Remaining gates: review compatible package/version/task/procedure/library conflicts before installing languages; investigate C1 archived-ROM entry without silently modifying the supplied ROM; add/validate the target boot-selection route; perform Pico target build and explicit user-approved deployment before hardware claims.

From `TMS99000/`, with a private image and the archived /10 ROM supplied separately:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_media_boot.py
python3 tests/run_media_boot.py \\
  --image /path/private/DS10_4.DSK.gz --expect-sha256 "$EXPECTED_SHA256" \\
  --rom /path/private/ti990-10.rom \\
  --boot-slot 4 --expect-volume SYSBACK --expect-system D300 \\
  --output-dir ../../boot-checks/my-backup-check
```

Use the compressed-file SHA256 from the private manifest when giving a `.gz` input. The output directory must not exist and must be outside CpuBoard. For the primary use slot 0 / SYS300. Adding `--rom-bootstrap` selects the existing USEDSKROM instruction path: C0 passes; **C1 currently fails before the banner**. Do not reinterpret the default reference C bootstrap helper as a ROM/hardware test. All runs used /10A with 512K; target hardware remains untested.

## Sources and acknowledgment

- Dave Pitts, *TI-990 Utilities*, version 1.5.2, `utils/simdsk.h` DS300 model entry and `utils/README.txt` §III.5: <https://www.cozx.com/dpitts/tarballs/ti990/utils-1.5.2.tar.gz>. Inspected read-only; no utility implementation was imported. Utility header is a simulator model precedent, not a new hardware specification.
- `fredcwbr/CpuBoard`, pinned base above: `TMS99000/src/ti990_ds10.c`, `ti990_mmu.c`, `ti990_exfat.c`, `main_rp2040.c`; reference `simio.c`, `simdsk.c`, `simdef.h`.
- Existing workspace language-onramp report and uploaded source/image metadata informed the media risks. No additional language package was installed. No historical images or ROM are included in this Git patch. Private derived media are separate user-workspace outputs, not a public distribution or a new license grant.

Prepared with **Academia Co-scientist / Academia.edu**, served by **GPT-6.1 Sol**, in a remote headless Linux x86-64 sandbox (GCC 15.2.0, Python 3.14.4, Git 2.53.0). This does not imply upstream endorsement, authorship of historical code, or hardware validation. Dave Pitts and all other original contributors retain their respective credits and rights; existing third-party licensing caveats remain in force.
