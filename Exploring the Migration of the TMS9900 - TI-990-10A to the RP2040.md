# Exploring the Migration of the TMS9900 / TI-990/10A to the RP2040

**Frederico Carlos Wilhelms**  
Independent researcher, Brazil  
**Technical work-in-progress**  
December 10, 2026

## Abstract

This paper describes myTI990, an alpha-stage effort to bring a usable TI-990-oriented computing environment to an RP2040-based board through software emulation. The objective is practical access to a historical machine: operating its console, using its terminals, and eventually completing programming sessions in COBOL, BASIC, and FORTRAN. The implementation combines a C instruction interpreter with memory mapping, disk-controller emulation, and a USB-multiplexed workstation interface. Inspection of the current source snapshot identifies a 192 KiB internal guest-memory buffer and optional microSD-backed paging, with 64 KiB pinned and 128 KiB used as a page cache. The author reports operation on physical RP2040 hardware and a DX10 boot. Separately, an archived host baseline records successful bundled synthetic self-tests but no DOCS diagnostic execution: the stock host stopped at storage attachment, and inspection identified disk-container geometry incompatible with naive raw attachment. Language-media inspection recovered BASIC and COBOL installation evidence without demonstrating installation or execution. These findings support continued integration work, not a claim of complete instruction-set coverage, cycle accuracy, or validated TI-990/10A equivalence. The paper presents the implementation boundaries, current evidence, and acceptance criteria for progressing from a reported boot to repeatable historical-computing sessions.

**Keywords:** myTI990; TMS9900; TMS99000; TI-990/10A; RP2040; software emulation; retrocomputing; DX10

## 1. Introduction

The motivation for myTI990 is personal and operational. The project continues a long-standing ambition to own and use a minicomputer, informed by professional experience with earlier computing systems. Its purpose is not to compete with modern systems on productivity or execution speed. It is to make the experience of operating a historical machine available on hardware that can be assembled, studied, and extended within an individual project.

That objective changes the definition of success. An instruction interpreter that executes a small demonstration is useful, but it does not establish that an operating environment is ready. A recognizable console prompt is another milestone, not the endpoint. The intended outcome is a machine on which an operator can work through a complete session, including terminal interaction, access to working storage, and execution of a small program using the intended language environment.

The present implementation is called **myTI990**. The name distinguishes this port from upstream emulator projects and does not imply their endorsement. The work acknowledges Dave Pitts’s TI-990 emulator work and the SIMH community; the exact source and patch lineage still requires an item-level attribution record. The author does not claim cycle accuracy or complete emulation.

myTI990 belongs to the broader **CpuBoard** project, whose public repository is available at [https://github.com/fredcwbr/CpuBoard](https://github.com/fredcwbr/CpuBoard) [9]. Other CPUs and processors remain on the roadmap for the same migration and integration process. The original development plan centered on a **Z80/IMSAI-oriented implementation**. Dave Pitts’s substantial contribution to TI-990 preservation and emulation, and the source material and adapted work it made available to this project, prompted the author to give **TI-990 the highest implementation priority**. The Z80/IMSAI work was therefore deferred to a future phase, not abandoned. This change reflects the author’s development priorities and does not imply Pitts’s participation in or endorsement of myTI990.

The title describes the project’s architectural scope rather than identifying interchangeable processors. The inspected source directory is named `TMS99000`, and its README describes a TMS99000-oriented core, naming TMS99105A and TMS99110A while associating the system target with TI-990/10A. Those labels are retained as project terminology, not treated as proof that the implementation reproduces every property of each named device [1].

In this paper, migration means implementing the guest execution and device environment on a different host. It does not mean recompiling the historical operating system as native RP2040 software or reproducing the original processor electrically. The paper describes the current implementation, separates available evidence by source, and defines the work needed to establish practical usability.

## 2. Scope and evidence

The implementation examined here is the snapshot in `CpuBoardV1.0_RP2040.tar(2).gz`, supplied by the author as the active work in progress. Earlier archives are not used as evidence of current defects. The principal sources are the C implementation and Python workstation tools in its `TMS99000/` tree [1–4].

Three kinds of evidence are kept separate. First, source inspection establishes that code paths and interfaces exist; it does not establish their behavior on hardware. Second, retained host-test reports and their console transcript establish bounded observations in a native-host configuration [5]. Third, the author’s project record supplies first-hand reports of RP2040 operation and a DX10 boot [7]. No new emulator execution, firmware build, or hardware test was performed while preparing this manuscript.

The host baseline used the unmodified archived implementation and synthetic test fixtures. It did not execute DOCS. A later read-only inspection examined the selected DX10, BASIC, and COBOL disk containers and recovered installation material, but did not run the operating system, an installer, or a language program [6]. These limitations define what can presently be concluded.

This is an implementation case study, not a literature review or a performance comparison. Its references identify the project materials actually used. The public CpuBoard repository provides a project reference [9], but no correspondence between a specific repository commit and the inspected archive is asserted. Exact manual editions and sections remain necessary for architectural conformance claims; unverified historical citations are not substituted for that work.

## 3. Implementation architecture

### 3.1 Instruction interpreter and host separation

The core is implemented in C. Its public CPU structure contains the program counter, workspace pointer, and status register, together with execution state and pending-interrupt information. Workspace-register access is exposed through memory helpers rather than represented solely by an independent array of sixteen host registers. The implementation’s word-access interface uses big-endian guest byte order [1].

Memory and Communications Register Unit (CRU) operations are connected through callbacks. This boundary lets instruction execution use a flat memory buffer or a mapped backend without embedding each storage device in the instruction decoder. Additional callbacks connect mapping-related instructions and clock-control behavior to platform components.

The snapshot includes native-host and RP2040 entry points. The host path supports focused checks and a monitor, while the RP2040 entry point initializes the board-facing services [1,2]. These are different configurations, not interchangeable demonstrations of the same complete machine. In particular, a host self-test pass cannot establish USB-terminal behavior or microSD operation on the board.

The README describes broad instruction coverage, including TMS99000-related extensions. This paper treats that description as implementation intent. Selected arithmetic and control-flow checks exist, but no exhaustive instruction-by-instruction conformance result is available. The inspected Pico CMake configuration selects C11; the recorded native baseline uses C99 compiler flags. Neither setting by itself establishes portability or processor fidelity.

### 3.2 Memory mapping and host-side paging

The RP2040 runtime allocates a 192 KiB byte array for the emulated machine’s resident memory. The MMU structure contains three map files, each with three limit/bias pairs, and provides callbacks for CPU accesses and direct physical accesses used by disk transfers [2]. The source also includes a boot-ROM overlay and a memory-mapped controller window.

Guest mapping must be distinguished from the mechanism used to store guest physical memory on the host. The first translates a guest logical address into an emulated physical address. The second determines whether the corresponding byte is resident in internal SRAM or must be obtained through the microSD-backed pager.

The pager divides the 192 KiB buffer into a permanently resident 64 KiB region and a 128 KiB cache. Its cache has sixty-four 2 KiB slots arranged as sixteen four-way sets. The implementation uses recency metadata to select a victim within a set, writes dirty pages to backing storage, and supplies zero-filled pages when a page has not previously been written during the current pager state [2].

The startup path searches for named contiguous backing files. In this snapshot it selects either 512 KiB or 960 KiB of total emulated physical memory. The latter is used even for filenames suggesting 1 MiB: the startup code deliberately caps those candidates below its designated upper I/O area. Larger constants in the pager header do not demonstrate that larger configurations are enabled or validated.

The author separately reported a “1 MB” mapped configuration with approximately 860 KB of extended memory [7]. That report has not been reconciled with the inspected 512/960 KiB startup choices. No exact equality between these descriptions is assumed here.

Paging is an implementation compromise for capacity, not a timing-equivalent replacement for resident memory. This snapshot has no published paging-latency measurements. Error handling also remains a validation concern: the inspected pager retries failed block operations and can print error messages, but those paths do not establish that execution stops before inconsistent data can become visible. Storage-failure injection is therefore part of the proposed validation work, not a demonstrated recovery capability.

### 3.3 Disk-controller and storage integration

The RP2040 entry point connects a DS10/TILINE-oriented controller model to the MMU and selects among storage backends. The preferred path mounts exFAT and associates named image files with as many as four emulated units. Other paths use raw microSD access or a configured flash-address fallback [2,3].

These alternatives are code paths, not universally available hardware capabilities. In particular, the configured flash window assumes a compatible board memory layout; its presence does not establish that every RP2040 board has the required flash capacity.

The disk controller transfers data through the emulated physical-memory interface. The existing host tests exercise selected controller operations and mock-disk read/write behavior. They do not establish complete controller compatibility or correct interpretation of every historical disk container [5]. The distinction becomes important when a container includes metadata and sector overhead that the selected backend does not understand.

### 3.4 Timing services

The RP2040 initialization installs a repeating timer with an 8,333-microsecond interval, intended to supply an approximately 120 Hz clock service, and includes a DS1307 probe [2]. These services are part of operating-system integration. The timer configuration is not evidence of original-machine cycle timing, interrupt-latency equivalence, or clock-diagnostic conformance. None of those properties was measured in the retained hardware evidence.

## 4. Console and workstation interfaces

The workstation interface is part of the usable machine. The RP2040 exchanges multiplexed device traffic over a USB serial connection. The Python `ti990_mux.py` process owns that connection and exposes separate pseudoterminal endpoints. Terminal clients and the panel interface connect downstream of the mux; `tmux` can arrange those clients but does not perform USB channel demultiplexing [4].

The framing scheme uses `0x1D` as an escape byte. An escape followed by an ASCII channel digit selects a channel; a doubled escape represents one literal escape byte. Current constants define ten channels, although some comments still describe an earlier four-channel configuration. The firmware and workstation parsers must therefore be checked against executable behavior and active settings, not introductory comments alone.

The host applications have distinct responsibilities. `ti990_term.py` is the project’s TI terminal client/emulator, with TI-911-oriented key mappings in the inspected source. `ti990_panel.py` provides the TI-990/10A panel controller/interface. Neither is simply another name for the USB mux. The project’s broader description of the terminal as its VTD component is retained without claiming validation of every historical terminal behavior.

This separation matters when interpreting a transcript. Optional workstation translation can turn guest terminal output into virtual-framebuffer updates and VT102 output. Consequently, PTY bytes need not be identical to raw USB bytes or to an uninterpreted guest device stream. A useful test record must identify where it was captured and which transformations were enabled.

A separate offline channel-session analyzer has been developed for the proposed mirror-capture format. Its delivered demonstrations use synthetic traffic; they establish neither a working live recorder nor successful RP2040 sessions [8]. Captures from the actual system remain necessary before that tool can support hardware-session claims.

## 5. Current results

### 5.1 Reported board operation

The author reports that myTI990 runs on physical RP2040 hardware and that a Bitsavers DX10 image boots. The same project record describes REGEN work to enable TTY terminals [7]. These are first-hand development reports, not independently reproduced results in this paper. A complete boot transcript, exact board configuration, firmware identity, and disk-image identity are still needed for a reproducible hardware result.

A boot report is relevant evidence of integration, but it cannot by itself establish usable terminal behavior or installed language tools. The project therefore retains those as separate acceptance milestones.

### 5.2 Recorded host self-tests

The December 9 host baseline records successful compilation with GCC 15.2.0 using `-std=c99 -O2 -Wall -Wextra -Werror`. Its transcript contains the bundled self-test success message and an exit status of zero [5]. The tests cover a demonstration/UART path and selected arithmetic, branch, privilege-trap, MMU, mock-disk, mock-exFAT, and clock-interrupt behavior.

This is a positive but bounded result. The fixtures use selected inputs and synthetic storage. Their success does not establish complete instruction coverage, a DOCS pass, or hardware operation. The tests were not rerun for this manuscript; the statement refers to the retained baseline and its transcript.

### 5.3 DOCS blocked before execution

The same baseline attempted to reach a DOCS boot through the stock host monitor. It stopped before diagnostic execution. The host entry point did not provide a disk-image attachment option and did not connect storage to the monitor’s separate attachment interface. The monitor reported `No storage attached.` The attempted boot did not enter DOCS [5].

A fixture also showed that reading the selected DOCS container as raw native DS10 sectors produces the wrong logical data. The native controller constants describe 150 cylinders, four heads, thirty-two sectors per track, and 256-byte sectors. The inspected DOCS container describes 408 cylinders, two heads, twenty sectors per track, 288-byte sector payloads, and 96 bytes of overhead per sector, following a 16-byte header.

For that container, the payload offset is:

`container_offset(LBA) = 16 + LBA × (288 + 96)`

The raw backend instead uses `LBA × 256`. Removing only the initial header cannot reconcile those formats. A separate fixture successfully transferred raw container bytes through the controller/MMU interface, but that observation did not constitute a decoded DOCS-sector transfer or guest diagnostic execution.

The correct outcome is therefore **blocked before boot, with zero DOCS diagnostic tests executed**. It is neither a DOCS pass nor a failure reported by DOCS. A container-aware backend and compatible controller/bootstrap path are prerequisites for the next diagnostic attempt.

### 5.4 Language-media inspection

The later language-onramp inspection recovered BASIC 3.1 installation material and COBOL 3.2.1 compiler/runtime installation material from the supplied archive [6]. It established a basis for preparing sessions, not successful installation.

The BASIC and COBOL containers share the 288-byte payload and 96-byte overhead layout described above. The selected DX10 3.7.0 container instead has 256-byte sectors without per-sector overhead, following its header. The RP2040 exFAT backend’s 16-byte-skip heuristic matches the measured DX10 payload offsets but does not correctly decode either language container. At LBA 1, the correct language-container offset is 400; that backend selects 272.

This finding prevents a misleading shortcut: renaming all images as `DS10_n.DSK` does not make them interchangeable. Correct media interpretation must precede installation. Neither a language menu label nor the presence of an installer in the archive proves that the language is installed and runnable. No complete BASIC, COBOL, or FORTRAN Hello World session is established by the reviewed evidence.

### 5.5 Evidence summary

| Claim or milestone | Present evidence | Permitted conclusion |
|---|---|---|
| Integrated RP2040 platform code | Current source inspection | Integration paths exist |
| RP2040 operation and DX10 boot | Author’s first-hand report | Reported hardware milestone |
| Bundled native self-tests | Retained baseline and transcript | Selected synthetic checks passed |
| Stock-host DOCS boot | Attachment failure in baseline | Blocked before DOCS execution |
| DOCS diagnostic conformance | No executed DOCS tests | Not established |
| BASIC/COBOL installation path | Read-only media inspection | Installation evidence recovered |
| Complete language sessions | No captured completed sessions | Not established |
| Cycle accuracy or full model fidelity | No supporting validation | Not claimed |

## 6. Validation toward practical usability

The next phase should connect small, repeatable tests to the operator’s intended workflow. The immediate requirement is reliable system and installation-media access. Each backend needs explicit container semantics, supported geometry, and a demonstrated correspondence between requested guest sectors and returned payload bytes. Installation work should use disposable copies, with initial and final image hashes retained.

CPU validation should extend the selected bundled checks to boundary cases and to identified architectural requirements. Each result should record its input state and expected output, including status bits and memory effects where relevant. Diagnostic programs can then add evidence at a different level, provided their own version and device requirements are documented. Passing one diagnostic must not be generalized to untested devices or timing behavior.

Terminal acceptance requires interactive evidence rather than a screenshot of a prompt. A session should demonstrate the intended keyboard mappings, cursor and field behavior, and a return to usable command input after an operation. TTY validation is a separate requirement where the guest uses a different device path. The role of each channel must be confirmed in the running configuration rather than inferred solely from a filename or comment.

The author’s practical readiness criterion includes complete Hello World sessions in **COBOL, BASIC, and FORTRAN**. For each language, the record should identify the tool version, show how the source is made available, retain the build or interpreter interaction, and show the resulting output and return to the command environment. Where preparation occurs through cross-development, that preparation must be distinguished from guest-side execution. The current media inspection supports preparation for BASIC and COBOL only; it does not establish a FORTRAN installation path.

Passive bidirectional capture can preserve evidence without introducing another USB reader. The existing mux should remain the connection owner. Raw stream records should retain direction, byte offsets, and capture metadata, with a separate decoded view for interpretation. A host write accepted by the operating system is not a device acknowledgment, and a file-rotation boundary is not proof that an interaction completed. Synthetic analyzer tests cannot replace a live capture [8].

For each published milestone, the minimum record should include the source identity, build configuration, board and storage configuration, initial media identities, exact procedure, and unabridged relevant output. Failure and blocked states should remain in the record. A reproducible blocked stage is more useful than a success label that hides an unmet prerequisite.

## 7. Discussion and limitations

The current evidence points to system integration as a major part of this migration. CPU execution, storage interpretation, and workstation interaction meet at boundaries where a plausible local result can be misleading. Successful raw-byte DMA does not establish correct disk-sector interpretation. A functioning PTY does not establish historical terminal semantics. A boot does not establish that a compiler or interpreter can complete a useful session.

These distinctions also explain why the native and RP2040 paths must be evaluated separately. The stock host’s storage-attachment blocker does not disprove the author’s reported board boot: the RP2040 entry point has storage initialization absent from that host monitor path. Conversely, a reported hardware boot does not remove the demonstrated host limitation or establish that other container formats are supported.

The internal-memory/pager boundary is another deliberate tradeoff. It provides a route to a larger emulated physical-memory space while preserving a resident region. Its effect on responsiveness and its behavior under storage failures remain unmeasured. No speedup, original-machine performance equivalence, or quantitative usability claim is made.

The inspected runtime uses internal SRAM and optional SD-backed paging. This paper does not claim that external SRAM through a CPLD, a complete shared CPUBOARD bus, or a multiprocessor operating environment is integrated into this TI implementation. Those broader project directions are outside the demonstrated scope.

The evidence is also snapshot-specific. Source inspection and the retained host baseline support statements about the archived version, not unrecorded later changes. The reported board configuration requires reconciliation with the snapshot’s memory accounting. Timing fidelity and architectural model identification require more precise references and tests before stronger claims are appropriate.

## 8. Attribution and release considerations

The project acknowledges Dave Pitts’s TI-990 emulator work and the SIMH community. The author reports adapting source material and patches. Pitts’s contribution also influenced the project’s sequencing: TI-990 was advanced ahead of the original Z80/IMSAI phase, while other processor targets remained on the CpuBoard roadmap. Comments in the disk-controller code explicitly refer to `sim990/simdsk.c`, corroborating a technical connection without establishing the provenance of every component [3,7]. The public project reference is the CpuBoard GitHub repository [9].

For that reason, the README’s “clean-room” description is not adopted as a finding of this paper. Before public release, the source should identify what was written for myTI990, what was adapted, and the applicable notices and licenses. Attribution, naming permission, and redistribution rights are separate questions.

The author has expressed an intention to release project contributions under GPLv3, subject to upstream obligations [7]. That intention does not establish a right to relicense all bundled material. ROMs, disk images, manuals, and third-party source need separate review. A public repository can document acquisition and verified identities without necessarily redistributing those materials.

## 9. Conclusion

myTI990 is an alpha-stage exploration of an RP2040-hosted TI-990-oriented environment. The current snapshot contains an integrated CPU, mapping, storage, and workstation-interface implementation. The author reports physical-board operation and a DX10 boot; the retained native baseline independently records passing selected synthetic tests.

The evidence does not yet establish diagnostic conformance or complete language sessions. The DOCS baseline stopped before boot, and inspection exposed media-format requirements that also affect BASIC and COBOL installation. The next useful advance is therefore a reproducible path through correct media access, terminal operation, and complete programming sessions. That standard follows the purpose of the project: to use a historical machine, not merely to observe that an interpreter starts.

## References and project evidence

All references below are project artifacts or an explicitly identified author report. No unverified external publication is presented as an architectural authority. Paths within `TMS99000/` refer to the current archive, not standalone files distributed with this manuscript.

**[1]** Wilhelms, F. C. *myTI990 implementation snapshot*. `uploads/CpuBoardV1.0_RP2040.tar(2).gz`. Materials examined: `TMS99000/README.md`, `include/tms99000.h`, `src/main_host.c`, and `CMakeLists.txt`. Active author-supplied snapshot; inspected December 10, 2026.

**[2]** Same snapshot. RP2040 platform and memory implementation: `src/main_rp2040.c`, `include/ti990_mmu.h`, `src/ti990_mmu.c`, `include/ti990_pager.h`, and `src/ti990_pager.c`.

**[3]** Same snapshot. Storage implementation: `src/ti990_ds10.c`, `include/ti990_ds10.h`, `src/ti990_sd.c`, and `src/ti990_exfat.c`. Media-layout findings are documented in [5] and [6].

**[4]** Same snapshot. Device and workstation interfaces: `include/ti990_mux.h`, `src/ti990_mux.c`, `tools/ti990_mux.py`, `tools/ti990_term.py`, and `tools/ti990_panel.py`.

**[5]** Academia Co-scientist. *myTI990 DOCS host baseline*. December 9, 2026. Workspace record: `co-scientist-outputs/Run DOCS diagnostics on myTI990/myti990-docs-baseline/`. Evidence includes `report.md`, `transcript.txt`, `run_baseline.py`, and `docs_probe.c`. The manuscript’s host-test statements refer to this retained run; no rerun was performed during drafting.

**[6]** Academia Co-scientist. *DX10 BASIC and COBOL installation path*. December 10, 2026. Workspace record: `co-scientist-outputs/myti990-language-onramp/report.md`, with its media/command evidence workbook. Read-only analysis; no emulator or language execution.

**[7]** Wilhelms, F. C. Author’s project communications, December 8–9, 2026, as retained in `co-scientist-outputs/Drafting a note to David Pitt/Inspection notes.md` and subsequent project clarifications. Source of reported RP2040 operation, DX10 boot, naming and attribution statements, and intended release direction. Not an independently reproduced hardware result.

**[8]** Academia Co-scientist. *TI-990 USB mirror channel-session analyzer*. Workspace record: `co-scientist-outputs/Decode USB mirror captures into TI-990 channel sessions/README.md`. Offline analyzer with synthetic test evidence; not evidence of live capture or guest readiness.

**[9]** Wilhelms, F. C. *CpuBoard: multiple retro adapted/customized CPUBOARD emulations on RP2040*. GitHub repository. [https://github.com/fredcwbr/CpuBoard](https://github.com/fredcwbr/CpuBoard). Accessed December 10, 2026. Public project reference; no particular commit is identified as equivalent to the archived snapshot examined here.

## Appendix A. Snapshot identification and reproducibility

The host-baseline and language-media reports identify the active archive by SHA-256:

`6b9cb89caa9c01bb97f6be47da91719b5b7d557e3e3288ca0c7e865d73fb015e`

The public project repository is [https://github.com/fredcwbr/CpuBoard](https://github.com/fredcwbr/CpuBoard) [9]. The hash above identifies the archive used for the reported inspections; the repository’s current state must not be assumed to match it. Workspace paths in [5–8] identify retained development records, not publicly accessible supplementary material. Those records are not bundled with this manuscript. A commit-level source mapping and a source/patch attribution inventory remain reproducibility and release tasks. Exact architectural manual editions and sections are required before asserting processor/model conformance.

**Preparation disclosure.** Academia Co-scientist assisted with source inspection and manuscript drafting. This manuscript reports work in progress and does not claim peer review.
