# Stage21 — promote the operator-assessed postboot image

## Authority and observed outcome

Frederico reported December18 at17:40UTC that the stage19 disposable session booted locally, underwent usability interactions, returned normally, and is a valid assessed image. He explicitly authorizes using its NEW SHA256:

`18a076f0b6075cb27b3f2863ba343b336bb51de2b735bd1144ca1d0022623f75`

Source: `host-reference-pristine-SYS300/SYS300-checkpoint-post-Y2K-Migration-20261218/run-ready/system.dsk`,238253328bytes. Operator-pasted full-image hashes distinguish this assessed state from the frozen preboot checkpoint/internal backup/committed candidates (`2d38eb…`), while root main remains `d8f0bd…`. The assessed POSTBOOT image, **not a fresh preboot2d38 copy**, is now the authorized main-baseline source.

Actual stage20 invocation at17:50:25.987104UTC, returned by operator17:51: two matching procedure seals, STOP exit2, `Ready copy changed; no reset/restore: disposable_runtime`, switch-attempted=false/switched=false/complete=false/no simulator. This is an expected pre-staging refusal, **not a partial main installation**. The generic MAY-switched footer does not override those specific facts. Stage20 is preserved unchanged; stage21 is a new procedure, not a retry/repin of it.

## New one-go operation

`tests/promote_y2k_assessed_main.py`, exported as `SYS300-Y2K-STAGE21-promote-assessed-main.py`, loads only exact sealed stage19/pure dependencies. No stage20 installation dependency, consumed shell wrapper, prelaunch `ready_check()` call, guest input or launcher.

- Fresh original140-state authority and current exact assessed source hash/size/identity checks; mapped coSci authority, privileged idle/listener audits and continuous root/candidate/main-launcher locks.
- Keep accepted READY JSON/SHA746164… literal and both original0400 preboot2d38 copies/config/immutable assets unchanged. Explicitly allow the writable runtime's legitimate SHA/mtime/ctime and printer-content evolution. Original runtime device/inode/path/size/owner/mode/link identities must still match its preparation role.
- Verify any local START/CLOSED JSON and capture hashes for consistency. CLOSED is read on Alpha if present; no prior upload/cloud approval is required. If absent, the operator's explicit normal-return/usability assessment and exact18a SHA are sufficient authority; never fabricate a receipt. Contradictory existing evidence refuses rather than being ignored.
- Snapshot all actual session files/directories/exact LP01 link and full external printer fingerprint, including used captures, as a **new explicit current-session preservation record**, not a repin of the original immutable READY or old140 authority. Check that complete session state remains identical through staging/promotion.
- New private `baseline-promotion-assessed-Y2K-20261218/`: full0400 `assessed-postboot-system.dsk` from the assessed source, then a second full0600 incoming main copy. The new frozen assessed copy retains this completed process state for replay/backup when later main work writes to root. Budget:2×238253328+256MiB=744942112bytes. Existing original disk is archived by inode exchange, not copied a third time.
- Fresh checks again, atomic `renameat2(RENAME_EXCHANGE)` installs incoming main at root `system.dsk`, original main inode/content/mtime/owner/single link survive at `previous-main-system.dsk`, then intentionally0400. Path/ctime/mode archive changes are explicit. No missing-main gap, unlink/overwrite/hardlink fallback or rollback.
- Real postverification:139unaffected old full FPs+1authorized actual root transition, frozen2d38 originals, new frozen18a copy, original assessed18a source/printer/session evidence, historical structure and startup sources. Root CURRENT-BASELINE.json points to actual installed18a main/new frozen assessed copy/oldmain archive; final PROMOTION-RECEIPT.json written LAST.

Startup wrapper/helper/config remain byte-and-metadata identical because they already open root `system.dsk` dynamically without the historical disk hash. Existing spool/mapped/ELF/ROM guards remain; no launch readiness claim. Old stage17/19/20 check/start entrypoints describe historical states: preserve, do not repin or reuse. Optional stage21 `--check-main` describes only the as-promoted state before later guest writes.

No force/size/hash/host override, resume, cleanup, restore, retry, signal or automatic launch. Any failure preserves all state and accurately reports switch progress; never infer final slot roles without a completion receipt. Advisory locks are not a barrier against arbitrary noncooperating writers. The normal local main-baseline update remains authorized; no additional cloud-review gate is imposed.

## Validation and limits

**1076 tests PASS**:477preserved host/catalog safeguards +599Y2K tests (previous555+44new assessed-session cases). Tests include real used-tree/nonempty-printer/changed-runtime acceptance and actual atomic main exchange; frozen18a preservation copy; unchanged2d38 preservation; optional missing receipts; contradictory closure/log/runtime/printer state; source inode/hash changes; fresh-state drift after staging; existing/partial targets; no switch on preflight/copy/EXCHANGE failure; no rollback after exchange; receipt failure; readonly as-promoted verification; new three-lock checks and no native/reset/delete/repin policies.

Exact-source full-size rehearsal PASS26.78983s: real d8f0 old-main and2d38 preboot bytes; explicitly **synthetic** distinct full-size postboot source, production two-full-copy/atomic-exchange/freeze/139+1/session/marker/receipt/check algorithms. Full used-session state and uploaded inputs unchanged; old inode retained; frozen assessed/main/original source distinct; all temporary test objects disposed. UID1001/kernel/mapped mount/sudo/ports/spool/old volatile authority fixtures are explicit. The actual operator18a image bytes were not uploaded, **not cloud-tested/booted**; production requires that exact SHA on Alpha with no override.

Stage19's preparation-only historical result remains unchanged. User's later successful local assessment is recorded separately, not upgraded into independent cloud guest/clock/full-OS-health acceptance. No Alpha stage21 execution established yet; no SD/flash/publication/SYSBACK/power-cut/independent physical-backup claim. Local0400 copies do not protect against owner chmod or physical media loss.

Credits: Frederico Carlos Wilhelms; Texas Instruments; Dave Pitts and original contributors. Assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
