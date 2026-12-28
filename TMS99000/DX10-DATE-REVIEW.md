# DX10 dual-century review — checkpoint 08

December 13, 2026. **Native initial228-date cutover, ordinary ledger copy, clean-stop forward/reverse resume, all228native MPF dates and complete native data/code inverse PASS. Original streams/five images/bitmaps restored, input unchanged, clone discarded. This is not a live installer or full primary acceptance.**

## Checkpoint 08: native-maintenance initial cutover, ordinary-file ledger and recovery

`tests/dx10_cutover_candidate.py`, `run_dx10_cutover_candidate.py` and tests add a host-coordinated, native-written transaction to the unchanged checkpoint07 code profile. Only the pinned original three SYS300 root library streams are covered: `S$IMAGES`40, `S$PROGA`169 and `S$SDS$`19 active dates(119tasks/21procedures/88overlays), all zero. Explicit original-1900 source authority is mandatory. Dated/foreign replacements are refused. General dated imports, extra roots and lifecycle updates are not implemented.

Native MRF changes only reviewed installation words0000->0001(1976/day1), with first-image-record verification context, old data and XOR checksum; no host-image correction. Adjacent descriptors share bounded windows:123MRF groups/pass, even BYTE offsets despite the native FIRST WORD label,47-character integer-list limit, no physical-record crossing. Complete-byte projection guards preserve every other library-stream byte, including code/relocation, flags, inactive metadata and padding. The floor target differs in228 low bytes only.

Native CFREL+CC create ordinary logical records for forced-write relative `SYS300.E76STATE`; a raw allocated file with EOF0 is refused. Record0 is the authoritative256-byte `E76CUT01` header, explicit1900/1976 epochs, count228 and all3complete before/after stream hashes. The31-record seed tail is unused text, not authority. No reserved DX10 marker bit/descriptor field is allocated. Native flags at aligned FDR>10 are0428(relative0400/unblocked0020/forced0008); normal CC copy0420. States1PREPARED->2COMMITTED->4ROLLING_BACK->3DATA_ROLLED_BACK->5ORIGINAL_CODE_RESTORED. Actual closed snapshots determine remaining edits, including modeled partial groups; blind replay/double migration refused. `primary_use_approved` remains false in every state.

Trial04 PASS:48nativeMPI(24apply/24inverse),270MRF(including2refusal controls,16ledger-header writes,123forward/123inverse descriptor groups and state/injection/repair operations),11identity phases with all10post-patch clocks verified,8closed snapshots. Complete PREPARED ledger before data; clean stop/restart at116converted/112unchanged; exact228-date COMMITTED target; native binary ledger-header copy0428->0420; second migration refused without writes; natively restored legacy fragment detected then repaired. Rollback clean-stop checkpoint has118still revised/110restored; actual snapshot-derived reverse resume restores all228originalzero words. Native24MPI inverse and final ledger state5 verify all3entire original library streams plus5original images/bitmaps. Native MPF observations captured while committed are decoded after recovery:40/169/19members all1976Jan1,52/181/31logical80-column rows; encoded hashes match captured buffers. Zero field retries. Original compressed input unchanged and no private cutover clone remains. NOT whole-media restoration:6explicit private ordinary files and allocation/FDR/other native metadata existed until clone disposal.

150selected tests(37new cutover/field/clock/flag/decoder) and248actual-profile forward/rollback group-cutoff models pass. Three actual full-width native diagnostic maps decode52/181/31rows. Every post-patch freshIPL reinitializes/verifies the2026clock. Exact field echo is checked before CR; only an unsubmitted mismatched field is cleared/retyped, never a completed write.

Three incomplete attempts remain preserved, not upgraded: trial01 sourceefdfe9b(145tests), deliberately stopped after4MPI/noMRF for missing later-IPL clock setup review; trial02 source015e405(147tests),24MPI/2refusal controls then wrong expected ledger flag2801 refused before data/ledger edits; trial03 source7879ddb(148tests),228dates COMMITTED after116/112restart but native text observer failed before readback/copy/inverse acceptance. Its decoder tried to parse2/4unused nonzero full-buffer tail bytes as another fragment. Corrected parser ignores only that undersized full768-byte-buffer slack, still rejects complete malformed frames/truncated partial finals; regressions and independent native full-width controls added. Historical native JSON/148-test audit retain exact fingerprints of the preserved versions.

This is a frozen three-library coordinator seal, not an OS hook, global namespace patrol, security boundary or generic restore/import converter. Legitimate later CPI/install changes also invalidate its hashes. Known-zero preimages permit exact data rollback here; arbitrary earlier dates collapsed to the floor need their own preimages. Clean stops/IPL are not power-cut/torn-write acceptance; no automatic partial-code-profile recovery, arbitrary damaged-payload repair or midway-forward cancellation. Remaining consumers includingLD, no-clock/invalid/fresh2100/nonleap/two-digit/real rollover/locales, full-file/install/regeneration/reinstallation, working primary and SYSBACK/independent backup boot remain gated. Original/working media remain unconverted; no surviving converted medium is delivered.

No emulatorC/controller/alpha/live/SD/flash/fetch/push or historical binary/ROM/raw-capture export. LP01 integrated/no-op; C1ROM/F1 separate. Credits: Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors; Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux. See handover epoch-1976-cutover-review.md, protocol, native trial04 and150-test audit02 for current evidence, and01–03/148-test audit for retained failures.

## Checkpoint 07: actual MD/MAPDSC path and asymmetric FDR timestamps (historical)

Native S$PROC.MD bids MAPDSC>22, not FILMAP>38 (MPF). MAPDSC calls FDR formatter>2C06 at>2850/>29E6. FILMAP's similar>2642 helper has no direct reference found in the pinned member; it was not established as MD's active path and was not patched. TI939153-9701 printed4-43/44(PDF114/115) identifies FDR>36 as LAST UPDATE and>3C as CREATION. Checkpoint06 JSON had these two dictionary keys reversed; numeric decoding was correct and all8year/day pairs equal, so those bounded assertions stand. Interpret its creation dictionary as update and its update as creation, including seconds. Historical JSON remains unchanged; maintained helper offsets corrected and asymmetric regression added.

New tests/dx10_mapdsc_candidate.py, mapdsc_year_candidate.asm, run_dx10_mapdsc_candidate.py and tests add5nativeMPI edits to the prior19: same-footprint28-byte header/exit at>2B88..>2BA3, no-date status/branch/template, and>2C56 DIV@>2C00,R1 ->LI R3,4 (retain full FDR year R2). Explicit relocation, full original member/origin/bitmap, incoming entry/caller/status and column guards apply; no new storage/workspace/shared helper/marker. Short update starts61; long CREATED label53+8puts date61;20-character date/time ends80, no field shift required. Whole S$PROGA target SHA256 a143684ffc06ce12fc793bd333f4f1f1518982f920c51fcd6c74aabd2d303a5a.

Native24MPI/exact closed whole-library code+relocation target and fresh softwareIPL/SYS300-DS01-F800 identity pass. Native IDT/SDT/ordinaryMPF fixtures/MD short+long pass1976Jan1,1989Dec13,1999Dec13,2000Feb29,2026Jan1,2099Dec13. Correct header weekday/date and observed FDR year/day/seconds agree with closed binary timestamps. All cases at20:30exercise seconds-high bit; no-clock MD time-only header retained, not floor stamping. Another freshIPL/nativeMD rereads1976under2099; nativeMPF rewrite changes payload/update to2099Dec13 20:30:18 while preserving creation1976Jan1 20:30:06. Other5full fixtureFDRs/payloads unchanged.15dated maps plus no-clock header verified;22explicit private fixture/listing files. Program-library streams remain exact expected targets through these ordinary-file operations.

All24native inverse edits pass; exact entire original S$PROGA stream, other2original whole libraries and all5originaltaskimages/bitmaps restored. Unlike06, no program aliases/packed-descriptor writes occur here. **Not whole-media restoration or migration rollback:**22explicit private files and directory/allocation/other native metadata remain until clone disposal. No later date/listing command; original compressed input unchanged and private clone discarded.113selected tests pass(17new MD plus1prior-helper naming control), independent28-byte assembly, exact in-memory24-edit inverse,5task target hashes and historical-label audit. Native/runtime and host source fingerprints match the committed tools; native JSON records preparation HEADa00c07a plus exact tested fingerprints, not the later commit.

All228originalzero dates remain UNNORMALIZED. Native bulk floor stamping, persistent format identity/import/restore/recovery, no-clock installation and malformed/out-of-range refusal remain open. Othertools(includingLD), fresh2100/invalid/nonleap/2digit controls, real rollover/locales, regeneration/reinstallation/full filecopy-compare, primary/SYSBACKrefresh/independent backup boot remain gated. No emulatorC/controller/alpha/live/SD/flash/fetch/push/media or historical binary export. Compiler warnings remain; LP01 integrated/no-op, C1ROM/F1 separate. Credits: Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors; Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.

## Checkpoint 06: four-digit MPF output and corrected80-column layout

The maintained `dx10_filmap_candidate.py`, `filmap_year_candidate.asm`, `run_dx10_filmap_candidate.py` and tests extend checkpoint05. Header >25C4..>25DF is replaced with an independently assembled28-byte same-footprint routine: divide full year by100, use unchanged2-digit helper twice, retain space/comma/period/length, save remainder in R4 (unchanged common prologue/epilogue preserves it). No-date >2562 explicitly clears R0 and branches to new exit >25D8; dated path retains zero status from unchanged month/day helper. Template >24E4 becomes period. No new workspace/SVC block/helper allocation. SVC0A is an8-byte inline block, not the hypothetical destination-pointer interface; no register-pair SVC shortcut is used.

Installed-year >2394 reads decoded full-year buffer >1BAE rather than raw7bits; width >23A8 becomes4. The first16-edit trial failed its native listing-section guard: column79+width4 exceeds80. That exact source is preserved at fae5fee; failed evidence not relabeled. Corrected month/day/year columns at >1D14/16/18 are71/74/77, rather than73/76/79. These three words are the ONLY guest differences from failed trial01. The19-edit full S$PROGA target SHA256 is `7c42f70b3670eac40e61d82d8e4a5ce7b6e83e2b010cdfa0a3658f12c5513c56`.

Native trial02 passes19MPI/exact closed code+relocation target and fresh SYS300/DS01/F800 identity. Native SDT/CPI/MPF listing files at1976Jan1,1989Dec13,1999Dec13,2000Feb29,2026Jan1,2099Dec13 show correct full-year headers and installed fields, with closed descriptor words0001/1B5B/2F5B/303C/6401/F75B. All6complete copied code/bitmaps/descriptors verified; original full descriptors/payload unchanged by copying; other2whole libraries unchanged. Six listing-file FDR creation/update years/days match their guest dates (bounded, not full ordinary-file matrix). No-clock MPF retains time-only header behavior, NOT automatic floor stamping. Fresh softwareIPL/nativeMPF rereads all6dates together under2026header with entire library stream unchanged. The observer checks contiguous tokens in a guarded native compressed allocation, not general text decoding/all output devices or every field.

Ninety-five selected tests pass (17MPF tests including124supported years at both byte alignments in a semantic tail model), independent assembly, exact in-memory inverse and preserved failed-attempt fingerprints. All19native inverse edits also pass exact closed expected inverse equality and restore all4originaltaskimages/bitmaps. **CODE ONLY:**6revised-date aliases and8private listing files remain until clone disposal; not whole-original-library/media restoration or migration rollback. No further date/listing command after inverse; original compressed input unchanged and clone discarded. Trial02 records the fae5fee parent plus exact final tested source fingerprints; no historical result is retrospectively upgraded.

All228originalzero dates remain unnormalized(day0 is not the approved floor day1); no format identifier/unknown or malformed packed-date acceptance. FILMAP's similar helper remains two-digit; its active caller was not established (MD is MAPDSC; see checkpoint07 correction above). No-clock installation writer, other tools, invalid/2100fresh/two-digit/rollover/locale/restart/regeneration/reinstallation and backup/fullprimary gates remain. No emulatorC/controller/live/alpha/SD/flash/media export. Compiler warnings remain; LP01 no-op and C1ROM/F1 separate.

## Checkpoint 06a: MPF formatter attempt refused by native listing guard

A same-footprint28-byte header year/exit candidate and decoded installation-year/width edits pass94host tests, independent assembly and exact in-memory plan/inverse. Native16MPI edits match the exact closed full-library target, but the subsequent listing observer fails with `Missing complete MPF output sections`. Six IDT/SDT/CPI/map requests ran; the deferred copied-image/date and listing checks, restart and inverse were NOT completed. Disposable clone discarded, original input unchanged. This failed attempt is not reader/native creation acceptance. Exact tested source fingerprints accompany `epoch-1976-filmap-trial-01.json` and host checks in the handover folder.

Inspection identifies a concrete layout error: original year starts at column79; width4 would extend to82 in an80-column record. The installation month/day/year columns must move two places left before retry, with preceding-field clearance verified. No live changes or primary/backup acceptance. The next source commit will supersede this attempt, not overwrite its evidence.

## Checkpoint 05: native epoch encoder, floor display and code-only inverse

`tests/dx10_epoch_candidate.py` extends the prior seven MPI edits with three guarded nonrelocatable constants: TINFO >24FE 07B9->07B8 (floor display1976); PF$LIN >CDAC F894->F848 (subtract1976); FILMAP >2340 076C->07B8 (add1976). Four original task images/origins/bitmaps are pinned; no new storage, marker or descriptor conversion is introduced. Ten-edit S$PROGA target SHA256 `8e17831b69176d28f9a55b4aa9074d08b4aff130505a28cce49d6bbcb052488e`.

The maintained `tests/run_dx10_epoch_candidate.py` complete private-clone trial passes native ten-edit application, exact closed entire-library code/relocation target, fresh software IPL/SYS300-DS01-F800 identity, and native IDT/SDT plus CPI at1976Jan1,1989Dec13,2000Feb29,2026Jan1,2099Dec13. Closed new date words are0001,1B5B,303C,6401,F75B respectively. Complete copied code/bitmaps and all16 descriptor bytes match expected source fields except new record/date. Original active descriptors and original payload records (code/bitmap/padding) are unchanged by copying; other two whole libraries unchanged. January1,1976 SDT correctly shows Thursday/day1. This proves actual native 1976-based creation rather than only arithmetic modelling.

Native SPI confirms FILMAP decoder words C02600060990022007B8C8001BAE. **Its literal-century listing formatter remains uncorrected; readback is not formatted-output acceptance.** No original228zero-date field was bulk-normalized, no unknown/no-clock branch is newly claimed to floor automatically, and no format identifier was allocated.

A guarded ten-edit inverse exactly matches the independently planned closed inverse stream; all four original task images/bitmaps restored. **CODE ONLY:** private revised-date aliases remain until clone disposal. This is neither original whole-library restoration nor migration rollback. No further date/listing command is requested after the inverse; clone discarded. Original compressed input unchanged. Seventy-eight selected tests pass (11new epoch-plan/inverse/refusal cases). Evidence uses pre-commit parent plus exact tested tool fingerprints. No emulator C, live/alpha/SD, backup refresh, published payload or full primary acceptance.

The remaining gates include native bulk floor stamping/format identification, FILMAP/other full-year formatters,1999native new-writer case, ordinary files, complete invalid/two-digit/rollover/locale/restart/install coverage and refreshed independent SYSBACK. Earlier2100refusal remains prior evidence, not a fresh probe here.

## Current migration policy — approved December 13, 2026, 17:47 UTC

The user no longer requires historical preservation below the selected floor. **Valid dates after January1,1976 retain their actual calendar date; earlier or unknown dates are stamped January1,1976.** Dates on the boundary remain the same. This supersedes unknown/pre1976 preservation in the earlier review, but does not authorize misinterpreting later dates under the wrong epoch. Source format remains explicit; malformed/>2099 inputs are refused.

`apply_date_floor` and `plan_floor_migration` in `tests/dx10_packed_date_review.py` model that rule without file/descriptor writes. The older strict `plan_date_conversion` remains solely a codec/inverse control, not the default migration policy. All228 original zero fields are planned as revised **>0001** (1976/day1). Full-year clock/FDR encoding is unchanged. No conversion had run at this pure policy checkpoint; checkpoint08 later tests the zero-only native compact-date cutover without changing the FDR representation.

**67 selected tests passed at this policy checkpoint**, adding seven policy tests covering every46,751 original-format valid date and all45,291 revised supported dates, unknown stamping, boundary/idempotence, explicit epochs and invalid/>2099 refusals. Checkpoint04 inventory/native evidence remains tied to its exact d0c6989-era source, not reclassified as new-policy acceptance. Existing inventory/codec/native-probe functions are unchanged except the strict conversion helper's clarifying docstring. CPI at an arbitrary current date still does not implement the floor rule. Native conversion/stamping was still unimplemented at that policy checkpoint. Checkpoint08 adds only the sealed initial-zero profile; general mixed-format/lifecycle handling remains open. Lossless unknown/pre1976 preservation is no longer a gate.

## Checkpoint 04: original packed-date inventory and native copy behavior (historical test scope)

The user selected January 1, 1976 as the revised compact installation-date base. The new `tests/dx10_packed_date_review.py` provides pure explicitly selected original/revised integer models plus a pinned, read-only inventory CLI. It has no media/descriptor correction API or automatic epoch inference. Its CLI supports only the three original SYS300 root program libraries and their observed 256-ID task/procedure/overlay layout; it verifies whole-library hashes, maps/flags, names and nonoverlapping image extents. No marker is allocated.

The original primary has **228 active date-bearing descriptors, all >0000**: S$IMAGES 3 tasks/1 procedure/36 overlays; S$PROGA 114/20/35; S$SDS$ 2/0/17. Reviewed unused flag/header bytes are zero, which does not make them approved extension storage. This inventory excludes user/SYSGEN volumes, imported media, nested libraries and inactive entries.

A complete `tests/run_dx10_copy_date_probe.py` trial on a fresh original private clone proved that native CPI **restamps installation dates**: original undated IDT -> EPOCH89 at 1989 day347 yields >B35B; EPOCH89 -> EPOCH99 at 1999 day347 yields >C75B, not the source's 1989 date. Both complete copied images match IDT; checked original segment images/descriptor fields and both other complete library streams remain unchanged. This probe does not assert copied bitmap equality or every uninspected descriptor field, and does not execute the aliases. Original compressed input unchanged, clone discarded. This is old-format historical task-copy evidence, not revised-format migration acceptance.

The first two bounded attempts are retained as failed/incomplete: an unanswered actual 3.7 CPI task-extension form left no accepted copy result; the closed segment-set guard refused acceptance. The complete repeat explicitly answered NO/NO for associated overlays/procedures. Do not assume an older manual's conditional-form rule matches the actual 3.7 session.

**Plain CPI is not a historical-date-preserving migration tool**: it replaces even an unknown date with a new installation date. Its normal copy semantics are not a defect. A native conversion route and explicit format identity are still required; all-zero originals simplify only a guarded initial cutover, not imported/restore compatibility.

Twenty-six new unit/synthetic/CLI-refusal tests pass; total selected inspector/candidate/renderer/date tests **60**. Model coverage includes all 45,291 supported revised-format dates and forward/inverse conversion of all 18,993 shared historical dates. Epoch ambiguity, unknown zero, invalid calendar dates, unsupported pre1976 migration, reverse-overflow, and physical-but-unsupported2100..2103 are tested. Native epoch conversion remains unimplemented.

An aligned AI +/-1900 scan across all 228 images yields 11 leads, not a complete callgraph. Besides PF$LIN/FILMAP and known TINFO, it catches IDT and BD/RD/CD/VC/VB input conversions, a LINKER listing conversion, and TM$SBD's byte-year load/shift-eight at >C4BA..>C4CC. These are not interchangeable representations. CPI contains no such arithmetic match but demonstrably writes dates. Never globally replace all1900 constants.

Additional visually reviewed references: System Design Document PDF95–104 / printed4-24–4-33 (including procedure and overlay +6 date fields); Operations Guide revisionD PDF215–216 / printed8-85–8-86, CPI forms/options, SHA256 `c5f97947a785b55e063887fa9dde90f9a66aaaf5a97e710f8f7841de9cff3ab3`. Operations URL: <https://www.mirrorservice.org/sites/www.bitsavers.org/pdf/ti/990/dx10/0946250-9702D_DX10_Vol2_OperationsGuide_Sep82.pdf>.

No emulator C/controller changes, media-format marker, native date migration, live/alpha action, backup refresh or new date-format acceptance occurred in this checkpoint.

## Checkpoint 03 result: same-footprint full-year conversion

`tests/tinfo_year_candidate.asm` replaces exactly the existing **78 bytes at native >258A..>25D7**. It uses documented SVC >0A to convert the actual full year, copies four decimal digits, restores the Julian-day conversion block, and derives the output length from pointers. It neither selects a century nor subtracts an epoch. The original shared two-digit helper and template remain untouched. The existing early no-date branch at >2500 is retargeted from >259E to >25AA. IDT's four-digit upper bound alone changes from 1999 to 2099; its original two-digit 76..99 path is unchanged.

The apparent spare zeros at **>25F6..>2615 are the formatter's 16-word active register workspace**: the BLWP vector at >24C6 names WP >25F6 and PC >24CA. They are not free patch space. The candidate uses no new workspace, task length, descriptor field, FDR date or added payload.

Whole-member inspection found no word-valued pointers from outside into the replacement interval, and the only incoming relative-branch candidate is the reviewed >2500 JL. This is static evidence for these exact pinned bytes, not a general proof for arbitrary task versions. Explicit YES/NO relocation is supplied for **every** replacement word, including address-valued LI/CI operands; branch/opcode words are not relocated.

The maintained experimental runner `tests/run_dx10_date_candidate.py` always works on a private disposable clone. Its complete second trial passed:

1. Wrong-checksum MPI control rejected; closed entire S$PROGA stream unchanged.
2. Seven native MPI edits applied; after closing the host, the **entire S$PROGA stream**, including both task images, relocation maps, descriptors and all other records, exactly matched the independently generated in-memory target. No host-image correction writes were used.
3. A fresh software IPL verified SYS300 / DS01 / >F800 and correct SDT year, weekday and day-of-year for 1989, 1999, 2000, 2026 and 2099 (December 13), February 29, 2000, and January 1, 2026. Native IDT rejected 2100.
4. After another complete-library guard and fresh private IPL, seven inverse native MPI edits restored the **exact complete original program library and relocation metadata**. The original compressed input hash remained unchanged.

Original program-file SHA256: `ad021936081a69196d2a238b914d937dcb5cb8eb0dda8657509d32b4ad8f4222`.
Candidate program-file SHA256: `fde7b9ea63e84840c91595c736c374a9d3fdfd2c3fdba5e6aa74006b21eb1791`.
Candidate TINFO image SHA256: `d164f9771ca75e3cad16655740f64f77673349909d171db4ab8e4826a3b2137b`.

The first run observed the same seven correct dates but hit the outer 300-second limit during inverse maintenance. It is retained as **incomplete**, not counted as a complete trial. The repeat finished application, closed readback, dates, rejection and exact rollback. Private traffic, ROM and guest binaries are not deliverables. Host tests total **34** (18 inspector, 10 candidate/metadata, six renderer); xas99 3.6.5 independently produced exactly the maintained 78-byte new-code sequence. That cross-assembler is an audit reference, not a required scratch dependency of the maintained runner.

### New full-range blocker: compact program-member dates

**The successful clock/display result does not establish correct installation dates.** The original PF$LIN encoder loads the full year, subtracts 1900, shifts left nine bits into a 16-bit word and adds the day of year. Original FILMAP shifts the field right nine and adds 1900. This is a **seven-bit year / nine-bit day** encoding, separately documented in the task descriptor format.

- 2027 is the last representable year with the original epoch.
- Encoding 2028 silently loses the high year bit and decodes as 1900.
- Encoding 2099 decodes as 1971, potentially hidden by other old-date guards.

These are arithmetic counterexamples grounded in the actual original encoder/decoder, **not a native installation-failure experiment**. No new program was installed at those dates in this checkpoint. The fixed-2000 publisher change merely changes the interpretation and is not a historical-preserving solution.

Ordinary FDR update/creation timestamps are a **different representation**: full binary year; a word containing day-of-year times two plus the high seconds bit; and the low 16 seconds bits. Their creation/update fields are at >36 and >3C. The documented representation can hold the requested years, but native create/update/copy/compare tests on current 3.7 media remain pending. The original reviewed system file has zero-year timestamps; those were not treated as calendar evidence or rewritten.

Full 2099 tool acceptance is therefore blocked pending a reviewed backward-compatible compact-date extension or explicit native migration/versioning strategy. **Update, December 13, 2026, 16:58 UTC: the user selected January 1, 1976 as the revised compact installation-date base.** The seven-bit field then has physical range 1976–2103, but supported years remain 1976–2099; reject 2100 and later. Keep one-based day-of-year and leave the documented full-year clock/FDR formats unchanged. Within that supported interval, `(year_offset & 3) == 0` identifies leap years; it must not be generalized through 2100.

This is a design decision, not an implemented conversion. No format-identification marker, reserved-bit use or native descriptor migration has been selected. Original displacement 89 means 1989; under base1976 the unchanged word would mean2065, whereas correctly migrated1989 requires displacement13. For dates after the floor, calendar meaning must remain correct; under the later17:47policy, earlier/unknown dates are intentionally stamped1976-01-01 instead of preserved. Compatibility readers/writers and program-copy/install paths must be inventoried before choosing the transition mechanism. No media was modified for this decision, and checkpoint-03 tests do not validate it. A display-only patch must not be presented as completing the user's ten-tool requirement.

### Remaining acceptance boundaries

Checkpoint03 modified only IDT/TINFO; checkpoint05 adds the PF$LIN/FILMAP epoch operands and TINFO1976 threshold. Eight other full-consumer acceptances remain open, including the partially patched encoder/decoder utilities. Packed-date compatibility, two-digit native behavior, invalid/non-leap controls, real midnight rollover, ordinary-file date operations, actual locales, warmstart/regeneration, installation/reinstallation and independent refreshed SYSBACK remain open. Fresh software IPL is demonstrated, not all restart classes. Multi-command MPI is **not claimed transactional or safe for active/live deployment**; a partial or unexpected private result must be discarded. The rehearsed inverse is guarded to this exact candidate library, not a generic rollback stream. No alpha instructions or corrected-media download is issued yet.

## Maintained inspection and native probe

- `tests/dx10_image.py` is a bounded, read-only inspector for the retained DS300 / 256-byte-record S$PROGA format. It verifies caller-supplied complete image hashes, label/header/geometry, allocation bounds, overlapping extents, descriptor bounds and optional complete task hashes. It has no write/executable-export CLI. It is not a general DX10 filesystem driver or an independent proof of every format field.
- `tests/test_dx10_image.py`: 18 synthetic guard/inspection tests; no historical payload required.
- `tests/run_dx10_native_probe.py`: compiles the current reference host, creates a disposable primary-only clone, verifies native SYS300/DS01/>F800 identity, compares bounded native SPI output against independently inspected task words, optionally attempts an intentionally mismatched MPI verification, closes only its own isolated child, then verifies the whole S$PROGA record stream and both complete task hashes unchanged. Original compressed input is hashed before/after. Private raw traffic, guest clone and host executable are temporary; exported JSON contains bounded evidence only.

This is cloud software evidence, not alpha, ARM or hardware acceptance. Existing compiler warnings persist. Use only private authorized input media and pinned ROM; no payload is distributed. Never run probe forms on a live guest. The negative replacement >0833 is a rejected control, NOT a correction or installer.

## Established address mapping

The program-file task descriptor word at byte +8 supplies the observed link origin. Two independent native SPI readbacks agree with the inspected member bytes:

| Task | Task ID | Complete length | Link origin | Inspected task offset | Native SPI address |
|---|---|---|---|---|---|
| IDT | >19 | 2724 bytes | >10E0 | >0846 | >1926 |
| TINFO | >83 | 10414 bytes | >1220 | >1374 | >2594 |

IDT's upper year-limit **operand**, task offset >084E, is therefore native address >192E, not >084E. TINFO's subtraction operand >137A maps to >259A. These mappings apply to the exact hashed original members, not arbitrary versions. No inference is made about other tasks, relocated runtime instances or overlays.

Original IDT SHA256: `e8d4f372cc668f6ed1bc84206a621a78c376ee3e4e2726415f3aaf33cb3b7008`.
Original TINFO SHA256: `a88a2c94196d5ee819deb27003f8ee967b6aee4a7860a810b863dfe05956688e`.

## Representation and formatter findings

TI Volume III §8.6.1 documents SVC >03 returning five binary 16-bit words: **full year**, day of year, hour, minute, second. Example year 1977 is >07B9, not a two-digit year or year-since-1900. The actual current guest return buffer has not yet been independently sampled for the modern-date matrix; the service's documented representation must not be generalized to FDR dates.

Bounded original-member inspection shows:

- IDT admits four-digit 1976..1999; its separate two-digit path admits 76..99 and adds 1900. No sliding pivot is present in this code. Current native two-digit form/procedure behavior still needs execution tests.
- IDT builds service >3B and uses a modulo-4 February adjustment. Retaining 2100 rejection is essential unless the complete calendar implementation is separately reviewed.
- TINFO uses service >03, loads the full year, subtracts 1900 (>F894), and calls a two-digit conversion helper. Its date template contains literal `19`. A fixed `20` plus subtraction 2000 reproduces the known historical-date corruption; it is not dual-century support.
- TINFO's helper at task offset >13B8 multiplies by 256, divides by **2560 (>0A00)**, merges decimal digits with >3030, outputs two digits and a template separator. It is shared with time/day formatting. Extending it blindly risks these other callers.
- TINFO also compares the year against 1977 before date formatting; that differs from IDT's 1976 lower limit. Do not silently broaden either contract.

At checkpoint 02 no same-footprint replacement had been proven. Checkpoint 03 above supersedes that code-space status: an experimental same-footprint candidate has now passed bounded native tests. The zero bytes after the helper are confirmed active workspace, not free space. No raw disk correction or historical-date rewrite was made.

## Native MPI guard findings

The retained manual defines checksum as XOR of new words and relocation as YES/NO **per data word**. Blank relocation must not be assumed to preserve existing relocation bits. Cross-edit transactionality is unproven.

On disposable original-primary clones:

1. An exploratory request with verification >FFFF but new/current data both >07CF reported **MODIFICATION ALREADY APPLIED**. That output does not prove the old-word verification matched, and is not a whole-member version guard.
2. The maintained negative probe instead uses verification >FFFF and a **distinct** new word >0833, checksum >0833, relocation NO, at >192E. Native output is **0004 VERIFICATION ERROR**. Closing and rereading the clone confirms both complete original task hashes and the whole S$PROGA record stream unchanged.

At checkpoint 02 wrong-checksum refusal, positive write/readback, relocation preservation and rollback were untested; checkpoint 03 now exercises those for the exact IDT/TINFO candidate. No full-system acceptance follows from the earlier negative control. The early exploratory harness had a cleanup-order exception after completing reads; it was replaced by the maintained nested-finally cleanup. A subsequent occupied-port refusal was excluded from successful evidence. No user/live process was contacted or terminated.

## Reference provenance

TI *Model 990 Computer, DX10 Operating System, Volume III: Application Programming Guide*, 0946250-9703F, January 1985 (scanned change pages included):

<https://www.mirrorservice.org/sites/www.bitsavers.org/pdf/ti/990/dx10/0946250-9703F_DX10_Vol3_ApplicationPgmgGuide_Jan85.pdf>

Downloaded PDF SHA256 `04c4de4ffb1960965903eda3131402e9425a8579051af6fd2b66692fa7c03068`.

- PDF 204 / printed 8-31: SVC >03 date/time representation and example.
- PDF 313–314 / printed 11-14–11-15: SPI fields, memory-image address and word count.
- PDF 322–323 / printed 11-19–11-20: MPI fields, XOR checksum and per-word relocation.

Page images were read directly; no OCR inference. PDF is privately obtainable from the cited source, not bundled. The earlier retained Volume II §8.110/§8.112 distinguishes MPI from raw-relative-file modification.

## Additional reference: compact dates, FDRs and conversion service

TI *DX10 Operating System Release 3.5 System Design Document*, 939153-9701 revision D, September 1, 1982:

<https://www.mirrorservice.org/sites/www.bitsavers.org/pdf/ti/990/dx10/0939153-9701D_3.5_SystemDesignDocument_Sep82.pdf>

PDF SHA256 `832a949a539bbd27ee5659693d6ae01ccf384d6e189b63a275262abe2cf2f16c`.

- PDF 99 / printed 4-28: relocation bitmap begins at the first word after a program image.
- PDF 101 / printed 4-30: task descriptor, including seven-bit year displacement and nine-bit Julian date.
- PDF 114–115 / printed 4-43–4-44: three-word ordinary FDR update and creation timestamps.
- Volume III above, PDF 200 / printed 8-27: SVC >0A, signed R0 input, five ASCII decimal places, right-justified with leading blanks. Years 1976..2099 fit its positive signed range.

The older 3.5 layout is corroborated by the bounded original 3.7 encoder/decoder and relocation checks where used. Other fields are not generalized across revisions without evidence.

## Remaining gates

Resolve the compact installation-date compatibility blocker, finish all ten consumer ABIs, and execute native FDR/date operations. Extend strict wrong-version/volume/partial-update controls; then test the complete historical/modern and two-digit matrix, invalid/non-leap controls, real midnight/leap rollover, tools, native files/comparisons, actual locales and restart/persistence. Only after primary acceptance may SYSBACK be refreshed and independently software-booted with primary absent. Preserve originals and old recovery manifests. C1 ROM bootstrap failure and LP01 F1/foreground diagnosis remain separate.

LP01 is already integrated in the supplied alpha main checkpoint: no reapplication or new merge is appropriate. This checkpoint performs no fetch, push, live SCI, SD write, flash or alpha changes. Future integration requires fresh user-executed state checks.

Frederico Carlos Wilhelms; Dave Pitts, Texas Instruments and original contributors. Assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux. Original notices/rights remain; no redistribution authorization or endorsement is inferred.
