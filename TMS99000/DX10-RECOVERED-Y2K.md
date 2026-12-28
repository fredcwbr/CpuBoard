# Recovered post-BASIC/COBOL SYS300 Y2K model — stage11

December17,2026. **Host/in-memory proof only. No new native run or modified medium.**

`tests/dx10_recovered_y2k.py` and `tests/test_dx10_recovered_y2k.py` extend the existing code project for the accepted recovered d8f0 image, not the original228-zero-only baseline. The compressed private upload is2142146bytes/SHA2562db5469830d2c7cc02fda7dd45c6c834b13b6a260359e9313bd07858da2d5718; expanded238253328bytes/SHA256d8f0bd7206450c7eb51f88fae615efc911b17782d5d17c69f52b731872f58dab. Source archive remains unchanged; plaintext test copies exist only in temporary directories and are discarded.

## Code and library boundaries

All five original payload/ID/origin/relocation pins pass, as do the existing incoming-reference/replacement guards. A fresh `FunctionType` namespace reuses the original base planner with exactly one different binding: the fixed recovered whole-PROGA source hash. This is NOT a global monkeypatch, arbitrary caller-supplied hash override or weakened original guard. Unit tests show the old original-only planner still rejects this recovered library. Existing original modules and historical evidence remain unchanged.

The unchanged24-edit transform yields code-only PROGA7b244e8a971514660efaf51b5c23871e54c3902c77feb3a207b40fcd2fcc356b. Full code inverse returns the exact recovered source PROGAd2d2bb6551d369c9b6e17b7d12c989cea9b1b0bf7e3293df6bbb52698c5260a5. No code/body bytes are written to a host image.

The existing read-only catalog reader is supplied as bytes and SHA256-pinned before execution. Whole-image identity and all four complete library streams are required. Catalog output equals the uploaded prepatch catalog exactly. Extra/missing allocated program libraries, wrong epoch, drift or repeated initial conversion refuse.

## Date and restart model

There are238words:228unknown0000 floor to0001/1976Jan1, and ten dates preserve1989Dec12/16/17 via B35A/B35E/B35F->1B5A/1B5E/1B5F. Only238descriptor bytes differ. All member payloads are unchanged by the date phase; other descriptor/code/bitmap/name/flag/padding bytes are protected by full-stream projection checks. Full binary clock/FDR formats stay unchanged.

Native MRF field proposals use full SYS300 paths, explicit >hex record numbers and BYTE offsets, first-image-record context, old data, XOR checksum and maximum47-character fields. No physical-record boundary is crossed. Groups per library:IMAGES22,PROGA90,SDS16,nestedCOMGEN1 =129. Forward and reverse resume derive remaining guarded windows from actual partial bytes, never replay completed writes blindly. All130cutoffs in each direction,260models total, reach exact targets/preimages.

These are host checks. New nested-path MRF behavior, physical old-data/checksum refusals, complete native maps and real clean-stop restarts have NOT been tested on this recovered system yet.

## Proposed ordinary-file ledger, not native acceptance

E76R1101 is a NEW proposed seven-record/1792-byte payload. It does not claim compatibility with the old three-slot E76CUT01 layout:

- Record0:magic/state, explicit1900/1976 epochs,238count,4library count,body length/bodySHA256,original d8f0 image hash; unused bytes zero.
- Records1–4:full library path,count,original/code-only/converted complete-stream hashes.
- Records5–6:all238exact original date words in source-bound member order, plus zero padding.

Record0 is the only state authority and binds the immutable body. PREPARED->COMMITTED->ROLLING_BACK->DATA_ROLLED_BACK->ORIGINAL_CODE_RESTORED is host-modeled with endpoint checks. No reserved DX10 flags, existing descriptors or disk-allocation slots are used for ledger storage. No native relative file has been created or copied in this stage. Native CFREL/CC/MRF behavior, forced-write0428 flags/durability and multi-record initialization/publication require proof before deployment. Partial code installation/inverse, damaged payloads, torn writes/power cuts and arbitrary cancellation remain unsupported. This frozen coordinator is NOT OS import/restore interception or whole-namespace protection.

## Checks and next gate

**193 selected tests pass:150 preserved regressions +43 new**, including actual d8f0 catalog/code/bitmap/profile checks and260actual-profile cutoff models. The new calendar test exhaustively checks every valid original-format date1900–2027 for preservation/floor behavior. No native test was attempted without the ROM.

The matching private `ti990-10.rom`, expected SHA2563a9e977cff665e8235f0b0de5bbd99c9837c23030cfcf514e17a6655fea58d13, is absent from this workspace, including retained ti990_src.tar. Upload it privately to permit native rehearsal. No substitute ROM, direct boot bypass, public download or binary extraction workaround was attempted. The simulator C sources and GCC are present; no new build output is retained.

No Alpha execution, runtime/LP01 configuration, source/primary replacement, SD/flash, publication or historical binary distribution. The Alpha candidate remains as the unbooted/unpatched copy confirmed at18:29UTC. Persistent Alpha helper directory remains `~/co-scientist-outputs/projectPurge/SYS300-Y2K-tools`, no date suffix. Original media, prior proofs and accepted BASIC/COBOL work remain protected; no HELLO2.

Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors. Academia Co-scientist/Academia.edu, GPT-6.1 Sol, remote headless Linux.
