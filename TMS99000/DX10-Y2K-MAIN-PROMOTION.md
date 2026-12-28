# Stage20 — actual main-baseline promotion, not a designation

Frederico clarified December18,2026 at15:35UTC that every completed process retains frozen checkpoints for **replay and backup**, while the main `TI990 regen` baseline advances to the completed result for the next process. The15:26recorded designation did **not** deploy the root working image; presenting that as the intended promotion was an interpretation error. This separate operation implements the explicitly authorized main installation, with no automatic boot.

## Fixed transition

Under `/home/fred/co-scientist-outputs/TI990 regen/host-reference-pristine-SYS300`:

- **Root `system.dsk`:** replace old d8f0bd7206450c7eb51f88fae615efc911b17782d5d17c69f52b731872f58dab with a new independent writable0600copy of the frozen stage19 post-Y2K source, SHA256 `2d38ebc8f4140098228dafc36de5a4d5a6a066fcedb129585066b37815a36276`. Both are238,253,328bytes.
- **Previous root image:** retain its original inode/content/mtime/owner/one link at new `baseline-promotion-post-Y2K-20261218/previous-main-system.dsk`, then freeze0400. Path/ctime/mode changes are explicit authorized archive transitions, not falsely claimed identical original metadata.
- **Current-reference marker:** new root `CURRENT-BASELINE.json`,0400, identifies the installed main image, frozen source/backup and previous-main archive. Completion requires the final promotion receipt.
- **Evidence:** new private0700promotion directory with intent, staged-image evidence and final `PROMOTION-RECEIPT.json` written last.
- **Unchanged:** all frozen checkpoints, stage19 internal backup/run-ready copy/config/printer/evidence, committed candidate, historical manifests, startup source/config and old helpers/captures/private spools. The139unaffected original file fingerprints remain exact; only the original main path transitions.

Mapped coSci mount/device is authoritative, never a physical `/dev/sdX` name. Additional image budget:238,253,328bytes plus256MiBheadroom, **506,688,784bytes** integrated into the same operation. No standalone capacity round trip or physical-disk requirement.

## Implementation

`tests/promote_y2k_main.py` exports as `SYS300-Y2K-STAGE20-promote-main.py`, installed only in projectPurge. Explicit `--promote` performs the actual installation. Optional `--check-main` verifies the completed as-promoted state without copying or starting anything; no second check/output-review phase is required before the promotion itself.

Load the exact installed stage19 source (`f78873…`), which loads original sealed pure stage17/stage18/fingerprint/async modules; do not invoke any consumed native maintenance entrypoint. The accepted stage19 READY receipt is pinned to `746164b79fe36dbae8fc3b38c142e38d84ee51180d0da276567ba81faa93f3a3`. Fresh checks verify the original140-record state and complete unused stage19 tree before and after staging.

Hold all known relevant cooperative exclusions continuously: existing root/candidate directory flocks **and the existing main launcher's `.lp01-restart.lock`**. If absent, only promotion may exclusively create this0600lock; check mode never creates it. No parent chmod. Privileged idle checks,61ports, mapped mount, helper/file identities and inventories remain enforced. Advisory locks do not block arbitrary noncooperating writers.

Create the incoming full-size image exclusively in the private promotion directory, stream every byte from the frozen checkpoint, fsync and independently reread/hash. Linux `renameat2(RENAME_EXCHANGE)` atomically exchanges that staged inode and the root primary inode: no missing-primary interval, old inode loss, hardlink phase, unlink or overwrite fallback. Both files must already exist. No libc/filesystem support means refusal, not a destructive workaround.

Before exchange, the slot named `previous-main-system.dsk` temporarily holds the staged **new** image. Only successful exchange/complete receipt establishes its final previous-main role. A failure preserves that slot in whichever phase it reached. Progress explicitly reports switch-attempted/switched/complete; there is **no rollback/retry/resume/cleanup**.

After exchange, fsync both directories, verify new/old identity invariants, freeze only the now-archived old primary, then verify actual current state. The new verifier directly checks139old full fingerprints plus the real new root fingerprint, every retained stage19 object/receipt, historical directory/link inventories, printer policies, mapped mount, privileged idle/listener state and helper seals. It does not disguise the new primary as the old one or claim the old140-state digest is current. Write marker, verify again and write final completion receipt.

## Startup reconciliation

Audit confirms the existing root `LP01-start-pristine.sh` (SHA1b5d1085…) invokes the sealed `LP01-restart-isolated-spool.py` (SHAaa163938…), whose approved config SHA7f56a34b… attaches **root `system.dsk`** at >F800/IRQ13. That helper validates a writable independent fixed-size working image but does not pin the historical d8f0hash. Therefore **no startup-source/config edit or repin is necessary**: installing the new image at that exact path advances what the existing startup opens. Source fingerprints are checked unchanged before/after deployment.

This static path reconciliation is not a claim that current LP01 is empty or that a boot test passed. Existing spool/mapped-device/ELF/ROM guards remain active; promotion never writes/truncates a printer or invokes any launcher. Do not loosen those guards to force a later start.

After the authorized root transition, old stage17/stage19 full-state checks and stage19 `--start-ready` are historical and will correctly reject the changed primary. Preserve them; **do not repin or rerun them**. The stage20 checker describes as-deployed state only, not general health after subsequent legitimate guest writes.

## Validation

**1,032tests PASS**:477preserved host/catalog safety +555Y2K tests (the previous512plus43new main-promotion cases). New tests exercise actual atomic exchange, complete small-file deployment/marker/receipts/readonly postcheck,140real-file identity fixtures, three-lock exclusion, wrong/existing/dangling targets, source/archive/marker/receipt/inventory changes, interrupted phases, fsync/EXCHANGE/copy/marker/final-receipt failures, startup-source reconciliation and no-launch/no-delete/no-force policies.

Exact-source full-size proof uses actual d8f0bytes from the preserved prepatch gzip and actual2d38uploaded bytes, production full-size copy/atomic exchange/freeze/postverification/marker/final receipt/as-promoted checker. Old inode preserved0400; new main0600; frozen stage19 checkpoint/backup/run copy full fingerprints and both uploads preserved. All temporary rehearsal objects disposed. UID/mapped-storage/sudo/port/spool/volatile snapshot-authority fixtures are explicit; no simulator or actual Alpha deployment occurred in cloud.

Previous17stage16 Python seals, stage17/18/19 sources and prior sealed deliveries remain unchanged. Work stays in the existing canonical CpuBoard Git project. Operator's operational promotion is **prepared, not yet run on Alpha**.

Credits: Frederico Carlos Wilhelms; Texas Instruments; Dave Pitts/original contributors. Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux. No automatic native input/boot, SD/flash/publication or broader boot/health/independent-backup/power-cut acceptance.
