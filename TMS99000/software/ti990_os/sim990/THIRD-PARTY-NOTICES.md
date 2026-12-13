# sim990 third-party notices and licensing status

Status: December 13, 2026. This is a provenance/status record, not a new license,
legal clearance, or a claim that every file in this directory has the same terms.
Frederico Carlos Wilhelms claims no ownership, authorship, relicensing power,
or other authority whatsoever over the identified third-party contributions.
No new license is assigned to ibmfloat.c or other affected third-party code.
The original rights holders retain their rights; applicable upstream conditions,
notices, credits, and disclaimers must be preserved.

## Preservation rules

- Retain all original source headers, copyright notices, author credits, comments,
  vendor README/build documents and any applicable license/disclaimer texts.
- Preserve the existing `README.txt` byte-for-byte; use this separate document for
  project-added explanations. Do not insert guessed SPDX license identifiers.
- Do not replace the vendor licensing status with GPLv3, MIT, or a blanket QPL
  declaration. A repository-wide label cannot grant another author's rights.
- Keep local changes identifiable in Git commits/diffs. These records do not
  themselves satisfy all QPL distribution conditions.
- Keep ROMs, guest disks, executables, object files, logs, private correspondence
  and captures outside the source-baseline import.

## 1. Dave Pitts — sim990

Upstream: https://www.cozx.com/dpitts/ti990.html

The supplied baseline's `README.txt` identifies version 1.5.0, dated April 13,
2005. All 23 regular files in the preserved upstream 1.5.0 archive matched the
corresponding supplied baseline files in the December 12 audit. Subsequent
project modifications must be distinguished from that original baseline; this
is not a claim that corrected/current working files still all match upstream.

Preserved release:
https://www.mirrorservice.org/sites/www.bitsavers.org/bits/TI/990/www.cozx.com/dpitts/sim990-1.5.0.tar.gz

Release archive SHA-256:
`b1bc86f1ef1bdd9458b2f055ef21895a10ff86ef64018c4a3258c6f7d5fa88db`.

No standalone license or explicit license grant was found in the inspected
historical release's source/readme/build text. Dave's recorded reply permits
mirroring his site with attribution; it is not an express blanket GPLv3 or
third-party relicensing permission. Original correspondence remains private;
no email has been sent by the preparation of this document.

### Later MIT notice — reference only

Current upstream archive:
https://www.cozx.com/dpitts/tarballs/ti990/sim990-3.6.0.tar.gz

Archive SHA-256:
`e8e2a9d3a4561909f2c00451159e36c48a1e764af084d96778e03e8c3de3c65b`.

That archive contains `sim990/LICENSE.txt`: MIT License, Copyright (c) 2024
David G. Pitts. A verbatim reference copy is retained as
[`licensing-reference/sim990-3.6.0-MIT-reference.txt`](licensing-reference/sim990-3.6.0-MIT-reference.txt).
It records a notice found in **3.6.0**, not a newly supplied license for all
1.5.0 files. Its applicability to Dave's earlier contributions and the basis
for third-party borrowed material are being clarified.

## 2. Peter Kuschnerus / Hercules — ibmfloat.c

The original file states:

```text
/* IBMFLOAT.C   (c) Copyright Peter Kuschnerus, 2000-2003            */
/*              ESA/390 Hex Floatingpoint Instructions               */
/*              Borrowed from Hercules for TI990                     */
```

Original supplied/upstream-1.5.0 `ibmfloat.c` SHA-256:
`f37bb0beac1727aee45401c3bda2f4ea8c2305b6f998ce6fd7ff858cf5f706dd`.

Historical Hercules release 3.00, commit
`2f0fd9040fb55210ecaf7375c35c9b4a88d32b4d`, contains the corresponding
Kuschnerus floating-point source, a package-level Q Public License 1.0 grant,
and the complete license text:

- Source: https://github.com/rbowler/spinhawk/blob/2f0fd9040fb55210ecaf7375c35c9b4a88d32b4d/float.c
- Copyright: https://raw.githubusercontent.com/rbowler/spinhawk/2f0fd9040fb55210ecaf7375c35c9b4a88d32b4d/COPYRIGHT
- License: https://raw.githubusercontent.com/rbowler/spinhawk/2f0fd9040fb55210ecaf7375c35c9b4a88d32b4d/html/herclic.html

The audit found byte-identical `get_sf` and `normal_sf` function bodies. This
supports code ancestry; it does not identify the exact imported commit or the
rights holder of every line. The historical source also credits Jan Jaeger
and R. Bowler for additions; their inclusion in this record is not a claim that
every such addition survives in the TI adaptation.

The modern upstream file explicitly identifies QPL terms:
https://github.com/SDL-Hercules-390/hyperion/blob/b9dfc2b942779202cadda4f122622292aa36fe33/float.c

Reference copies beside this document:

- [`licensing-reference/Hercules-3.00-COPYRIGHT.txt`](licensing-reference/Hercules-3.00-COPYRIGHT.txt) — verbatim historical package copyright/license-selection notice.
- [`licensing-reference/QPL-1.0-Hercules.txt`](licensing-reference/QPL-1.0-Hercules.txt) — full historical license wording extracted from its HTML body; markup removed.

These documents preserve upstream evidence and terms; their inclusion is not a
claim that this adapted source tree is a fully compliant upstream package, or
that every other simulator file is QPL-licensed. QPL/GPL compatibility and the
license basis for distributing the adaptation remain unresolved here. No special
MIT/GPL dual-license, permission, or exception was found in the inspected evidence.

### QPL §3(a): preservation, not GPL relicensing

> Modifications must not alter or remove any copyright notices in the Software.

We cite this provision to explain preservation of upstream notices. It is not
permission to relicense the Hercules-derived portions under GPLv3, not a
finding that combining/distributing them under the proposed GPL project is
permitted, and not a temporary exception while author contact is pending.
Section 3's separate-modification distribution condition and any applicable
sections 4 and 6 obligations also require consideration; compliance is not
established merely by retaining a copyright line. Direct clarification and
additional authorization remain actively sought, and all other applicable
license conditions remain in force.

## 3. SIMH terminal borrowing notice

The historical `simio.c` states:

```text
** Terminal routines borrowed from Bub Supnik's simh
```

The spelling above is preserved verbatim, not silently corrected. SIMH's
archived console source credits Robert M. (Bob) Supnik. This terminal borrowing
must not be confused with the separate Kuschnerus/Hercules origin of ibmfloat.c.

A contemporaneous SIMH archive was inspected on December 13, 2026:
https://simh.trailing-edge.com/sources/archive/simhv33-2.zip

Archive SHA-256:
`be92ed9a1654d138c4a1e2975d0eba84bfe7a531c555c3b5afd7e679941597d6`.
Member `sim_console.c` SHA-256:
`486ab3febfd2893faa27cf5e70f18353d3e18d68f1d146c4aea6a0c06fa621d2`.

Its copyright and complete permission/warranty/name-use notice, with CRLF line
endings normalized to LF and source history/code omitted, are retained in
[`licensing-reference/SIMH-3.3-2-console-license-reference.txt`](licensing-reference/SIMH-3.3-2-console-license-reference.txt).
The notice reads Copyright (c) 1993-2004, Robert M Supnik and includes an
explicit restriction on use of his name in advertising or promotion without
prior written authorization. This additional condition is retained, not
silently replaced by a generic MIT template.

This is a scope-labeled historical license reference, not a claim that the
exact borrowed SIMH revision or all contributors to the adapted routines have
been conclusively identified. Preserve the applicable notice; seek further
clarification where needed. No new license is assigned by including it.

## 4. Later release's additional Hercules dependency

Upstream sim990 3.6.0 `decimal.c` says:

```text
*   01/09/07   DGP   Original. Hacked from Hercules decimal.c
```

This is a finding about **3.6.0**, not an assertion that `decimal.c` occurs in
the supplied 1.5.0 tree. Upgrading wholesale to 3.6.0 is not demonstrated to
resolve the third-party licensing question.

## 5. Permission status and release boundary

- Verified: historical attribution and Hercules QPL provenance; later sim990 MIT notice.
- Recorded: Dave's site-mirroring permission with attribution.
- In progress: locating/contact preparation for Dave, Peter Kuschnerus, and any
  other relevant rights holders. We are seeking clarification and permission
  under whatever licenses/conditions they may choose to allow, or respecting
  their decision not to authorize the proposed use. We will act accordingly.
  No message or additional permission is represented as sent/received by the
  preparation of this notice.
- Not established: a blanket GPLv3 grant for this combined historical adaptation,
  a private exception/assignment, or complete QPL redistribution compliance.
- Current project decision: preserve this import and notices in local Git while
  deferring new public publication of the unresolved vendor import and combined
  artifacts pending a reviewed licensing route. Local history tracking is not a
  legal clearance; a README disclaimer does not grant missing permissions.

If an older `VENDOR-SOURCE-PROVENANCE.md` says the historical Hercules terms were
not established, that statement describes the earlier review. The December 12
follow-up established QPL source provenance; the remaining issue is the basis
and conditions for the adaptation's redistribution and combination.

### Voluntary email-notification and exclusion policy

A simple email to **fredcw@gmail.com**, identifying the file/code and the
concern, is sufficient to request exclusion. No formal legal notice is required
under this project policy. On notification, the maintainer will suspend further
distribution of the disputed material and exclude the affected code from the
maintained repository pending clarification, without asserting ownership,
relicensing authority, or an entitlement to retain the disputed contribution
against the request. We will continue to seek direct authorization independently
and respect the terms or refusal actually received. There is no claim that a
citation to QPL §3(a), or notice of this policy, cures missing permission or
limits legal rights/remedies.
Removing code from the current tree does not erase existing Git history,
clones, forks, or prior downloads. Any necessary history/publication cleanup
must be assessed and handled separately rather than promised as automatic.

Do not publish personal correspondence, private contact details, or claimed
permissions without verifying scope and obtaining consent where appropriate.
Record replies as pending/received accurately; silence is not authorization.
ROMs, guest operating systems, compilers, and disk contents are outside this
notice's scope and require separate treatment.

## Reference-copy checksums

SHA-256 of the companion files:

```text
13a968c7243d2ef777efb5076ce220d0c409b26bc9dc76c6822c891556d7f8b6  licensing-reference/Hercules-3.00-COPYRIGHT.txt
29110c0c559e936494dde57a141f2eead3ce688956cacff1749b3613c990c09c  licensing-reference/QPL-1.0-Hercules.txt
76df598435a6c98c49b4f081d8cf3f4460aa3ee6a45aa98f6de72dc15807b5af  licensing-reference/sim990-3.6.0-MIT-reference.txt
46a6dd7c6fb7b768fa1c02f70da5c6d1e77da37d424ddb0316791c4b759b82e4  licensing-reference/SIMH-3.3-2-console-license-reference.txt
```

## Project acknowledgment

Frederico Carlos Wilhelms: project integration and local operation. Dave Pitts:
sim990. Peter Kuschnerus and the Hercules contributors: credited upstream
floating-point work. Texas Instruments: TI-990 architecture. Academia
Co-scientist / Academia.edu, GPT-6.1 Sol: provenance research and documentation
assistance in a headless Linux environment. This acknowledgment implies no
endorsement by or new permission from any named contributor.
