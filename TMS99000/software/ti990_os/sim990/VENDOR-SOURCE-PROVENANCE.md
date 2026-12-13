# sim990 source-completeness import after committed LP01 work

The original vendor baseline is Dave Pitts's sim990 1.5.0, as supplied in
CpuBoardV1.0_RP2040.tar(2).gz. Original source/build documents and notices are
retained without rewriting. Existing committed TI911/CRU and LP01 changes are
preserved byte-for-byte; this import does not reapply or undo them.

The import tracks only reviewed missing source/build inputs and documentation.
No ROM, guest image, object, executable, capture or private email is imported.
Default and LP01-enabled host executables are built only in temporary storage;
the existing executable and live guest are not touched. Windows, RP2040 and
guest runtime are not newly validated by this source import.

Dave Pitts is credited for sim990; Peter Kuschnerus/Hercules for the floating-
point contribution; and SIMH/Robert M. Supnik for credited terminal routines.
Keep all original copyright/permission/warranty/name-use notices. No ownership
or licensing authority over third-party contributions is claimed, and no new
license is assigned to ibmfloat.c or any other affected third-party code.

The December 12-13, 2026 source audit established historical Hercules QPL 1.0
provenance and a later, separately scoped sim990 3.6.0 MIT notice. A historical
SIMH console permission/warranty/name-use notice is also preserved as a
reference. These findings are not a complete clearance of this adaptation.
See THIRD-PARTY-NOTICES.md and licensing-reference/ for scope and terms.

We are trying to reach the relevant authors to request clarification and
permission under terms they may or may not allow, and will act accordingly.
No extra permission is claimed as received. A simple concern email to
fredcw@gmail.com is sufficient to request exclusion under the voluntary
policy stated in the README/notices; the policy is not permission or a license.

Frederico Carlos Wilhelms: integration and local operation.
Academia Co-scientist / Academia.edu, GPT-6.1 Sol: guarded procedure, source
review, documentation and isolated host checks in headless Linux. The commit
message records checks actually run. No merge, push or deployment is performed.

QPL 1.0 section 3(a) is cited solely for preserving copyright notices. It is not
a GPL relicensing grant, a compatibility exception or temporary permission.
Direct authorization remains sought; disputed code will be excluded on request
without asserting an entitlement to retain another author's contribution.
