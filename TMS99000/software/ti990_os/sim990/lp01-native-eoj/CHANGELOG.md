# Change log

## 0.1.0-offline — December 20, 2026

- Added relocation-driven RORG worker/LP extension sources and default-disabled, hash/old-byte-guarded VCONC and D300C review packets.
- Added explicit EOF-reason state, independent PAGE EJECT handling, input-close error latching, selected-printer gates, one-attempt end request, and cleanup after marker failure.
- Added LP Write EOF-only dispatch change: LF fence followed by six FFs and LF. Existing Rewind/Close-with-EOF/CLOSE behavior remains unchanged.
- Added native CPU-assisted supervisor/buffer-handoff tests and wrappers around the unchanged actual lprip parser. Pinned all referenced source/fixture identities.
- Checked actual BCA masks: errors/control union `>3700`, active `>0800`, completion `>4000`; PAGE EJECT remains `>0040`.
- Discovered pre-existing signed negative-branch shift UB in the referenced CpuBoard core. Added an explicitly documented test-adapter branch workaround, with exhaustive status/branch/displacement checks. Did not edit that maintained source.
- Validation: 38 unittest methods pass normally and under strict UBSan (same suite repeated); 12 independent xas99 v3.6.5 RORG-object/link comparisons pass.
- Native allocation/linking, host framing/close-tail policy, other selected-printer EOF callers, real concurrency, and coupled activation remain deployment gates. No guest boot, media change, alpha connection, host collector change, installer, or live acceptance.

Project: Frederico Carlos Wilhelms. Assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux. TI native code; Dave Pitts/SIM990 historical context; Ralph Benzinger/xdt99 tooling. Existing contributors retain their notices.
