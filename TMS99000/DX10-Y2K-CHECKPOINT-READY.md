# Stage19 — one-go checkpoint, internal backup, run-ready copy

The operator's December18 14:36/14:38UTC instructions authorize preparing one creation procedure through ready-to-run, not another read-only capacity gate. The14:41clarification makes **mapped devices authoritative**: `/dev/mapper/vgSDD-coSci` at `/home/fred/co-scientist-outputs`; changing physical `/dev/sdX` names are not acceptance pins. Operator runs the procedure on Alpha; cloud tests do not perform that deployment.

## Accepted starting state

Stage18 Alpha gate passed14:28:35UTC with6,538,338,304available bytes and the chosen leaf absent. Its nested140-record preservation report exactly matched accepted stage17 except UTC; canonical digest `aa35944e3b3720231da17bdcc5803f00c8cd34adadf31327d8f7aad4618d0018`. Candidate remains238,253,328bytes with SHA256 `2d38ebc8f4140098228dafc36de5a4d5a6a066fcedb129585066b37815a36276`. Old source/primary/candidate and all consumed tools/captures/private spools must retain their full fingerprints. No old source is repinned or changed.

## New implementation

`tests/prepare_y2k_checkpoint.py` exports as **SYS300-Y2K-STAGE19-checkpoint.py**, installed only in `~/co-scientist-outputs/projectPurge/`, mode0600. The two explicit modes are:

- `--prepare`: one continuous foreground operation to create, verify and freeze new preservation copies, plus stage a separate writable run-ready copy/config/private printer and completion receipt. No simulator or guest input.
- `--start-ready`: optional **new**, one-use interactive startup on that disposable copy only; fresh full checks, current-local-clock confirmation and another full prelaunch check. No automatic boot, SCI, maintenance, clock setting, monitor input, signal or replay. This is not a consumed launcher and never invokes one. No return-to-cloud review gate is inserted before the operator can choose this mode after preparation succeeds.

No argument/default mode performs an operation without one of these explicit choices. There are no force/target/hash/UID/resume/repin/restore/delete options.

## Fixed new layout

Under the operator-selected `SYS300-checkpoint-post-Y2K-Migration-20261218` direct child of the existing pristine root:

| Relative path | Role / initial protection |
|---|---|
| `system-after-Y2K-Migration.dsk` | New pristine checkpoint image,0400 |
| `backup/system-after-Y2K-Migration.dsk` | Separate full internal backup image,0400 |
| `run-ready/system.dsk` | Separate writable disposable run image,0600 |
| `run-ready/session.cfg` | Only that run image at >F800/IRQ13; private LP01 at >180/IRQ14;0400 |
| `run-ready/lp01.out` | New symlink to a newly created unique async tmspool target |
| `run-ready/RUN-READY.md` | Ready-to-run guarded command and limits,0400 |
| `CREATION-INTENT.json` | Precopy authority, roles, procedure/storage fingerprints,0400 |
| `INITIAL-SHA256SUMS.txt` | All three initial full-image hashes,0400 |
| `READY-RECEIPT.json` | Completion anchor written last; roles/fullFPs/provenance/full preservation snapshot,0400 |

Directories remain owned0700. File mode0400 is read-only, **not immutable/WORM media**. Internal backup remains intentionally same-filesystem local redundancy, not an independent physical backup. The run copy is not the primary runtime and is not attached until an optional explicit launch.

The third copy makes the ready-to-run budget **983,195,440bytes**:714,759,984image bytes plus256MiBheadroom. Existing6.09GiBavailable covers it; fresh capacity checks are integrated into this same operation.

## Exclusion, copying and failure semantics

- Load only the already installed, hash-sealed stage17/stage18 modules and original pure maintenance/async primitives. **Never chmod/redownload stage17**, whose ctime is in the accepted snapshot. No consumed preledger main/check/launcher executes.
- Hold exclusive advisory locks on existing pristine-root and candidate directories continuously through precheck, copying, final check and receipt. Call the stage17 `check(Environment)` directly under those locks—not its lock-owning `main`, nor a child whose locks release before copying.
- Fresh privileged holder/process checks,61-port listener/bind checks,140complete fingerprints, inventories/links/directories/spool policy and exact baseline comparison occur before and after copying. Close source read FDs before holder audits so the copier is not mistaken for an outside holder.
- Require the mapped coSci block device and containing writable ext4 mount to agree; preserve mapped mount identity/options during the operation. No physical-device-name gate, remount or flags change. Existing file/mount identity seals are not silently relaxed.
- Directory-FD-relative exclusive creation, canonical owned0700parents, no-follow files, O_EXCL, full sequential writes, short-write/EINTR handling, fsync, new-FD-only permission changes and independent full rereads. Three distinct new inodes; no hardlinks/reflinks/sparse-seek copy. Original candidate is read-only opened, never chmodded.
- Any existing target, changed state, partial write, hash/storage/idle/permission/receipt failure means **preserve all original and new partial objects**, no overwrite/rollback/cleanup/retry/resume. READY receipt is created last; mere destination/image existence is not completion. Cooperative locks do not block arbitrary noncooperating writers; pre/post audits are not physical immutability or power-cut assurance.

## Optional interactive startup

The staged config uses dedicated ports24416–24419 and only `run-ready/system.dsk`; a new private printer is on the established async tmspool mount. These are dedicated routes, not a claim of firewall/network isolation. Fresh checks validate the complete initial tree, three copies, assets, procedure receipt, config and empty printer. After explicit current-local-clock consent, the same checks run again before exclusive `capture-01`/`START-INTENT.json` creation.

The approved existing ELF/ROM run under `script --return --flush` with separate0600input/output/timing logs. It inherits the foreground terminal; **only operator input can reach the monitor/guest**. Captures include all typed keys, potentially secrets. No real child-FD/native identity/guest-clock/boot-health acceptance is inferred from staged configuration. Normal monitor `:q` closes; no automatic kill on error. A surviving capture is reported, not killed or replayed.

A zero exit triggers fresh original preservation and frozen-copy checks and a `CLOSED-RECEIPT.json` recording the now-mutable runtime and printer/log evidence. No automatic guest acceptance is asserted. START/capture existence permanently makes this one-use stage refuse reuse. The INITIAL manifest/READY receipt describe the prelaunch state; legitimate runtime writes need not keep the initial run-image hash. Frozen copies must remain unchanged.

## Validation and deployment boundary

**989tests PASS**:477preserved catalog/host-safety,443preserved models/runtime/readiness,69new copy/fault/lock/ready/consent/capture tests. Two new capture tests actually execute util-linux `script` with harmless dummy commands (zero/nonzero exits); no simulator. Explicit temporary filesystem/kernel/spool/sudo/Alpha fixtures are not live Alpha proof.

A separate full-size cloud proof uses the actual uploaded committed disk, creates all three full238,253,328-byte images with the exact production copy algorithm, verifies full rereads/distinct inodes/0400,0400,0600modes/allocation/fsync, and confirms source full fingerprint unchanged.714,759,984bytes copied; temporary new test copies disposed. No native/cloud or Alpha launch occurred.

Sealed stage16 17-file Python set, stage17/stage18 sources, prior delivery/input manifests and the safety project remain unchanged. Canonical work stays in the existing CpuBoard Git checkout. Operator-facing complete guarded commands, exact Git export, validation and checksums are in `co-scientist-outputs/Y2K date-format correction handover/`.

Credits: Frederico Carlos Wilhelms; Texas Instruments; Dave Pitts and original contributors. Assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux. No SD/flash, primary replacement, publication, restore or broader lifecycle/power-cut/independent-backup acceptance.
