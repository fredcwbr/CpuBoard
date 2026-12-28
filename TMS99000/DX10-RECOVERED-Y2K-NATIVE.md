# Recovered SYS300 native rehearsal — stage12

**Later work:** the separate persistent coordinator is documented in
`DX10-RECOVERED-Y2K-PERSISTENT.md`. This stage-12 trial and its disposable
runner remain historical evidence, not the Alpha deployment command.

December17,2026. **Trial01 PASS on a disposable cloud clone of accepted post-BASIC/COBOL d8f0. Not an Alpha installer or completed persistent checkpoint.**

Private1024-byte ROM3a9e977c…58d13 supplied by the user now matches the accepted runtime. Compressed source2db54698…5718 expands to238253328bytes/d8f0bd72…58dab. Both inputs remain unchanged; no ROM/program binaries or corrected media are exported. Preparation source is commit00f80ce89e21bbec40f9f94d846eae6a39aaf263, extending host model6cce96b. Exact Python fingerprints/executable hash are in `SYS300-Y2K-STAGE12-native-trial-01.json` under the Y2K date-format correction handover folder. The runtime C sources were unchanged; reference GCC build succeeded with148legacy stderr warning/note lines, not a warning-free build.

## Native result

- **48MPI:**24forward code edits and24exact inverse edits; all four post-code streams match expected in-memory targets.
- **378MRF:**112ordinary-ledger initialization writes,129forward date groups,129inverse groups,4state-word writes,2refused controls and2old-fragment injection/repair writes. The two refusals are old-data and checksum; all376expected successful operations match their returned checksum.
- **11native identity phases**, all10post-code fresh IPLs independently initialize and verify the2026Jan1 test clock. No clock alteration on Alpha.
- **8closed snapshots:**PREPARED0,PREPARED122,PREPARED238,COMMITTED238,ROLLING_BACK238,ROLLING_BACK124,ROLLING_BACK0,ORIGINAL_CODE_RESTORED0converted dates. Forward restart therefore had122converted/116original; inverse restart124stillrevised/114restored. Resume is computed from actual closed bytes/ledger, with the same external source-bound coordinator plan; not an independent host-process restart test.
- E76R11 is natively created by CFREL/CC with forced-write FDR0428 and40ordinary logical seed records. Only the first7(1792bytes) are authoritative. Immutable body is written first, remaining record0 next, first16magic/state/epoch bytes last; the complete PREPARED payload is closed/read back before ANY date write. This publication order is not multi-record atomic/power-loss acceptance.
- COMMITTED ordinary native CC copy E76CP11 has FDR0420 and preserves all seven authoritative records exactly. Duplicate commit refuses without writes; a natively restored legacy-date fragment is detected by the committed-seal check, then explicitly repaired before rollback. This is coordinator detection, not OS interception.
- All four complete library streams match final date targets at COMMIT. After native date/code inverse they equal the recovered source streams byte-for-byte; all five original payload and relocation hashes pass again.

Native MPF output captured at COMMIT and decoded/validated after rollback:

| Library | Members | Native calendar dates | Logical rows |
|---|---:|---|---:|
| S$IMAGES |40|40×1976Jan1|52|
| S$PROGA |169|168×1976Jan1;1×1989Dec17|181|
| S$SDS$ |28|19×1976Jan1;7×1989Dec16;2×1989Dec12|40|
| S$SYSGEN.DXCMO.S$COMGEN |1|1×1976Jan1|13|

Native nested paths, explicithex MRF physical record numbers/BYTE offsets, old-data verification and XOR checks pass in this actual profile. No value was inferred solely from the host projection. Native maps verify exactly228floored unknowns and10calendar-preserving re-encodings.

## Input protection and cleanup

The verified form driver observed **956pre-submission field retypes** while testing faster character pacing. Each mismatch was cleared and retyped before Enter; the final visible field had to match exactly. These are not repeated completed writes or operations accepted with bad echo. Faster pacing is not thereby recommended for Alpha. The checked-in runner is a disposable test harness, NEVER a deployment command.

The emulator was exited through its monitor between phases. This is not a guest dismount/shutdown, independent host restart, torn-write or power-cut proof. Temporary clone, executable and private raw trace are discarded; evidence retains raw-trace hash, structured native results and decoded-map summaries. No private simulator/runner process or matching temporary directory remains.

Not whole-media rollback:seven private ordinary files(seed,ledger,ledgercopy,fourmaps) plus allocation/FDR/other native metadata remain until clone disposal. The exact inverse claim is the four original program streams/five code images+bitmaps, not raw image hash equivalence.

## Tests and deployment boundary

**211selected host tests pass:150preserved +43recovered model +18runner/form/map/ledger checks.** The260actual-profile group-cutoff models remain passing. Old original-media native proof,37-entry historical manifest,host-stage10/11 results and accepted BASIC/COBOL work are retained. Earlier438tests concerned copy preparation, not this native acceptance.

This trial does not turn E76R1101 into an OS/global import firewall or generic installer. Legitimate CPI/install/compile changes require reviewed seal lifecycle; remaining consumers includingLD, broader date boundaries/rollovers/locales, no-clock/invalid/2100 behavior, partial-code/cancel/damaged-body/power-loss recovery, native SYSBACK/independent backup boot and RP2040/SD remain gated.

Alpha still has the independent UNPATCHED d8f0 candidate; its pristine source and working primary were not accessed by cloud. Next deliverable is a separately guarded persistent candidate-maintenance procedure using the approved Alpha executable/ROM, fresh idle/source checks, unique async tmspool route and new capture/receipts. Do not replay consumed preparation/launch/cleanup tools, run this disposable harness on Alpha, repurpose the primary configuration or prematurely freeze/promote a final Y2K checkpoint. No extra HELLO2 gate; language acceptance stands, while Y2K-wide language-consumer acceptance is not inferred from byte preservation alone.

Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors. Assistance:Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux. No Alpha/native deployment, SD/flash, source publication, source-image surgery or historical binary distribution.
