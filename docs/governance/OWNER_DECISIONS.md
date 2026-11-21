# Owner Decisions — 2026-11-20

| ID | Decision | Status |
|---|---|---|
| OD-1 | Install-to-first-interactive target 300 seconds; excludes Ollama model download | APPROVED |
| OD-2 | MVP capacity target 10,000 Decisions / 50,000 events / 5GB Vault; Phase 0 CAP-A1..A6 thresholds apply | APPROVED |
| OD-4 | Same-user malicious process, browser extensions, and root are MVP out-of-scope; Safari fallback requires PoC evidence and disclosure | APPROVED |
| OD-5 | User chooses Vault directory; default suggestion `~/Documents/Neral`; MVP is Home/Decision/Outcome/Settings | APPROVED |
| OD-6 | Public repo `skago/neral-local`; tap `skago/homebrew-tap`; Apache-2.0 | APPROVED |
| OD-3 | Deferred to PoC B; no real paid provider call at bootstrap | DEFERRED_TO_P0_B |
| PR-1 | Apple Developer ID/notary credentials | NOT_PROVIDED / JUST_IN_TIME |
| PR-2 | Real OpenAI-compatible test account/Key | NOT_PROVIDED / JUST_IN_TIME |
| PR-3 | arm64 CI runner entitlement | NOT_VERIFIED / JUST_IN_TIME |
| PR-4 | Public repository/tap creation and release permission | NOT_PROVIDED / JUST_IN_TIME |
| PR-5 | Clean arm64 Macs | NOT_PROVIDED / JUST_IN_TIME |
| OD-BOOT-GIT-01 | Corrective Git contract for LOCAL-BOOT-01-R1 (see below) | APPROVED |
| OD-BOOT-GIT-02 | R2 corrective Git contract (see below) | APPROVED |
| OD-BOOT-GIT-03 | Governance seal commit contract for LOCAL-BOOT-01-R2 (see below) | APPROVED |
| OD-P0-E-INIT-01 | Defer the complete production `neral init` contract from P0-E to P0-B after P0-C (see below) | APPROVED |

`LOCAL-GOV-00` is approved by Owner on 2026-11-20 according to the governance
document status. This file records decisions only; it contains no credentials or
private chat identifiers.

## OD-P0-E-INIT-01 — defer production init from E to B (2026-11-21)

Owner approved these exact seven clauses:

1. `LOCAL-P0-E` does not implement the production `neral init` command.
2. The complete `neral init` command is deferred to `LOCAL-P0-B`, where it is
   implemented together with BYOK, provider configuration, macOS Keychain, and
   installation experience, under the preceding security conclusions from
   `LOCAL-P0-C`.
3. `LOCAL-P0-E` may create synthetic test Vaults only through a POC-ONLY
   fixture that calls the accepted public D Vault APIs; that fixture may not
   enter production code.
4. During E, `neral start` against an uninitialized Vault exits `3`; it may not
   initialize implicitly and may not create an instance secret, provider
   configuration, or Keychain item.
5. During E, invoking `neral init` treats it as an unauthorized command and
   exits `2`; it must prove that no Core starts and no Vault write, secret,
   provider configuration, or Keychain item is created.
6. E-23 covers only the short-lived commands authorized in E. `init` is
   verified through the negative contract above and is not counted as an
   implemented command.
7. This is an explicit Owner-approved timing deviation from the Phase 0 §5.3
   initialization sequence. It does not change the final product requirement
   to provide the complete `neral init` command.

This decision only closes the LOCAL-P0-E task-packet preflight boundary. It is
not `G-E`, Phase 0 PASS, Owner acceptance of an implementation, permission to
start ZCode, or release authorization.

## OD-BOOT-GIT-01 — corrective Git contract (2026-11-21)

Owner approved the corrective Git contract for LOCAL-BOOT-01-R1:

- The Git audit chain is preserved as `1351503` → `5022666` → `c70f10d` plus
  exactly one new corrective commit on top of `c70f10d`.
- No amend, no rebase, no force-push, no deletion, relocation, or rebuild of
  the repository, and no remote creation.
- The corrective commit (`fix: align phase0 evidence contracts`) is the new
  candidate; the previous candidate `c70f10d` and its evidence run remain
  unchanged and on disk.
- A brand-new evidence run must be produced for the new candidate.

Explicit scope of this decision:

- This is NOT a REQUIRED-check waiver and NOT a review-pass judgment.
- This is a Git-process contract only: it authorizes the corrective commit
  shape, not its acceptance.
- The new candidate must re-accept the full LOCAL-BOOT-01 BOOT-01..BOOT-15
  check set with fresh evidence.
- This approval is not Gate PASS, Owner acceptance, Phase 0 PASS, or a public
  release authorization.

## OD-BOOT-GIT-02 — R2 corrective Git contract (2026-11-21)

Owner approved the R2 corrective Git contract for LOCAL-BOOT-01-R2:

- The four-commit history (`1351503` → `5022666` → `c70f10d` → `0df9e645`) is
  preserved; exactly one new corrective commit is added on top of
  `0df9e645`, with the SAME subject `fix: align phase0 evidence contracts`.
- No amend, no rebase, no force-push; `check_boundaries.py`'s subject
  allowlist is NOT modified and no other subject is added.
- The original BOOT evidence and the R1 evidence remain unchanged; the new
  commit is the new candidate and gets a brand-new R2 evidence run.
- A failed-evidence registry (`docs/governance/FAILED_EVIDENCE_REGISTRY.json`)
  keyed by exact path+SHA-256 may be added for the reviewed-failed R1
  evidence.
- This approval is not Gate PASS, Owner acceptance, Phase 0 PASS, or a
  release authorization.

## OD-BOOT-GIT-03 — governance seal commit contract (2026-11-21)

Owner approved the governance seal commit contract for
LOCAL-BOOT-01-R2-GOV-SEAL:

- The five-commit history up to
  `d07efe8d56afb0c1a5c5bd4154460d8a85e1a7a4` is preserved.
- Exactly one governance seal commit is added on top of it, and that commit
  modifies ONLY `docs/governance/PROGRAM_STATE.md`.
- The seal commit subject is exactly:
  `fix: align phase0 evidence contracts`.
- No amend, no rebase, no force-push, no deletion, relocation, or rebuild of
  the repository.
- `d07efe8d56afb0c1a5c5bd4154460d8a85e1a7a4` continues to serve as the
  engineering candidate bound to the R2 evidence.
- The R2 evidence is not modified and not regenerated.
- This approval is not LOCAL-BOOT-01 Gate PASS, Owner acceptance,
  Phase 0 PASS, or a public release authorization.
