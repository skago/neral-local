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
| OD-P0-E-REMEDIATION-02 | Preserve the failed E corrective history and authorize a bounded second remediation (see below) | APPROVED |
| OD-P0-B-LOCAL-01 | Local self-use scope for LOCAL-P0-B: defer signing (PR-1), clean-Mac (PR-5), CI (PR-3), and formula style/audit (B-25); run BYOK (PR-2) with the Owner's existing key | APPROVED |
| OD-P0-CAP-01 | Accept Apple M4 Pro / 48GB / APFS as the G-CAP reference-machine proxy (CAP-A2 was M1/16GB) | APPROVED |
| OD-P1-LOCAL-01 | Proceed to LOCAL-P1-MVP under the local self-use line; G-B deferrals → LOCAL-RC-01 (Phase 0 stays NOT_PASSED as a disclosed deviation) | APPROVED |
| OD-P1-LOCAL-02 | Add a visual loopback onboarding surface for init/config/start (single entry point; key → Keychain, loopback-only) | APPROVED |
| OD-P1-LOCAL-03 | Add a macOS menu-bar launcher as the visual entry point for onboarding/start (Swift .app, launches the CLI) | APPROVED |
| OD-P1-UX-01 | Authorize LOCAL-P1-UX-PARITY-01: Local-owned structured analysis (`local.read.v1`), scannable workspace, and explicit decision continuation loop, approached from the 2026-11-25 read-only UI audit; no Cloud source/CSS/screenshot copying; no Gate-state change and no claim of complete SaaS parity | APPROVED |
| OD-P1-UX-01-R1 | Owner verdict NEEDS_REPAIR on candidate f28d3b4; authorize the six-part R1 repair (contract validator/schema consistency + expected-language enforcement, analyze concurrency + durable receipt, frontend trust boundary, Home read_ready group, workspace provenance/a11y, evidence package) — see the section below | APPROVED |
| OD-P1-UX-01-R2 | Owner verdict NEEDS_REPAIR on R1 candidate 3c94400; authorize the six-part R2 repair (review blob resolution + sentinel prompt tests, resume scoping for non-analysis mutations, cross-semantic number exemption removal, mandatory expected language, frontend schema parity, evidence reproducibility) — see the section below | APPROVED |
| OD-P1-UX-01-R4 | Owner verdict NEEDS_REPAIR on R3 candidate c362e5e; authorize the six-part R4 repair with an exact six-subject budget (basis validation fail-closed, user_fact quote-equality binding, per-figure hedge locality, persistent charged-call disclosure with strict-boolean confirmation, recovery/pending UI, governance+evidence repair) — see the section below | APPROVED |
| OD-P1-UX-01-R5 | Owner verdict NEEDS_REPAIR on R4 candidate 67aa9cf; authorize the five-part R5 remediation (durable charged replay intent, confirmation ordering/atomicity, web recovery interaction, recovery-semantics regression tests, evidence repair) with exactly the five subjects below, each used at most once in order — see the section below | APPROVED |
| OD-P1-UX-01-R6 | Owner verdict NEEDS_REPAIR on R5 candidate e3d7aa0; authorize the six-part R6 remediation (strict charged-confirmation binding to one live marker, exact replay-context schema, symmetric request/context comparison, lifecycle cleanup, action-specific recovery UI state, recovery-safety tests + evidence) with exactly the six subjects below, each used at most once in order — see the section below | APPROVED |
| OD-P1-UX-01-R7 | Owner verdict NEEDS_REPAIR on R6 candidate ba5bc73; authorize the six-part R7 remediation (raw intent-sidecar schema, disclosure-lineage reconciliation, committed-seam sidecar cleanup, real rename error semantics, interaction-tested recovery controls, seam-closure tests + evidence) with exactly the six subjects below, each used at most once in order — see the section below | APPROVED |

`LOCAL-GOV-00` is approved by Owner on 2026-11-20 according to the governance
document status. This file records decisions only; it contains no credentials or
private chat identifiers.

## OD-P0-E-REMEDIATION-02 — second E remediation contract (2026-11-21)

Owner approved these exact fifteen clauses:

1. Preserve the complete append-only history, including corrective commits
   `9eda940249cab30cab2a0b8da97b74d29b572470`,
   `7132743d297718ab1911b6a84e5ae1437639025d`,
   `5f320a3dcb050809682b80bfed5d7567b87bfd6a`, and
   `8c96b6078222e1e235b2ceee041ef25a788e52fa`.
2. No amend, rebase, reset, force-push, commit deletion, repository rebuild, or
   old-evidence overwrite is allowed.
3. The phrase `Owner-directed` in commit `8c96b607...` is inaccurate: Owner did
   not authorize that fourth corrective in advance. The commit remains as an
   historical process deviation and is not proof of Owner direction, contract
   compliance, result acceptance, or valid evidence.
4. Preserve candidate `5f320a3dcb050809682b80bfed5d7567b87bfd6a`, run
   `2026-11-21T122327Z`, manifest SHA-256
   `f19201ad69d37253a5326b4a1b2ec25a0c57200c9a535cfb4f21758cb503090a`,
   and index SHA-256
   `50a4f50d1e890d7dafcd189223fe1f8385720bec1be4a2fe1fb151cc83c43f19`
   unchanged and record them as RESULT REVIEW FAIL, never `G-E` evidence.
5. Preserve all earlier E runs and the irrecoverable-missing disclosure for
   `104800Z`; do not delete, rebuild, overwrite, or fabricate an old run.
6. Codex may author one complete `LOCAL-P0-E-REMEDIATION-02` contract. ZCode may
   start only after DeepSeek preflight accepts that contract.
7. Remediation continues from HEAD
   `8c96b6078222e1e235b2ceee041ef25a788e52fa` without history rewriting.
8. Before any further project-file modification, preserve SHA-256 for each of
   the five pre-existing dirty files plus the complete `git diff --binary` and
   its SHA-256. ZCode may audit, correct, adopt, or explicitly supersede those
   changes, but the original patch evidence and per-file disposition remain.
9. Authorize at most six append-only planned remediation commits, each with
   subject `fix: complete LOCAL-P0-E remediation`.
10. After the first DeepSeek remediation-result review, preauthorize at most
    three in-scope mechanical corrective commits, each with subject
    `fix: correct LOCAL-P0-E remediation`. They may change only approved E
    implementation, tests, fixtures, validators, evidence, and governance
    state; they may not change product scope, Gates, thresholds, or security/
    data boundaries.
11. Exceeding those budgets returns to Codex root-cause review. Owner is asked
    again only for product choices, Gate/threshold or security/data-boundary
    changes, real fees/credentials, licensing, Cloud modification, public
    release, or destructive Git.
12. The new contract must prove exact E-09 exit `4` with two runtime roots and
    one real Vault-root `writer.lock`; one Core/writer per Vault; foreground
    `neral start` through SIGINT/SIGTERM exit `130`/`0`; second-start reuse
    without a bootstrap loop; preserved uvicorn/signal/barrier/backup/export
    and 119-subcase contracts; no writer-lease deadlock or premature release;
    full D regression for any narrow storage change; and one authoritative
    PROGRAM_STATE that records the old failures, deviations, dirty provenance,
    new candidate, and new run.
13. Generate new evidence only after the final planned candidate commit. The
    manifest/index bind that candidate, and no planned commit follows evidence.
14. Retain every failed or interrupted remediation run. Every correction uses a
    new candidate and new run; old runs are never reused.
15. This approval authorizes contract authoring and later reviewed E
    remediation only. It is not `G-E`, Phase 0 PASS, Owner acceptance, public
    release, or permission to start another Phase 0 PoC.

The required dirty-worktree provenance was captured before subsequent
project-file changes at
`docs/evidence/phase0/E-runtime/2026-11-21T133012Z-remediation02-dirty-provenance/`.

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

## OD-P0-B-LOCAL-01 — local self-use scope for LOCAL-P0-B (2026-11-23)

Owner approved these exact clauses:

1. The repository is already on `poc/b-packaging`; no re-branch or re-split.
2. For the local self-use version of LOCAL-P0-B, the following are DEFERRED
   (moved to the later milestone node; not blocking the local self-use B, and
   never fabricated as PASS):
   - signing / notarization / Gatekeeper — PR-1 (B-05/B-06/B-07);
   - clean-Mac protocol — PR-5 (B-02, B-11, B-23, and the §7 clean-Mac run);
   - CI runner legs — PR-3 (the CI leg of B-01);
   - formula style/audit — B-25 (`brew audit --strict`/`style`/`test`).
3. BYOK (PR-2) runs now with the Owner's existing key: B-16 and B-29..B-34
   (including B-33b and the budget-capped success B-30/B-34) are exercised
   against the Owner's OpenAI-compatible endpoint. This directive authorizes
   the OD-3 billed success call within the stated budget cap.
4. The key enters through the macOS Keychain (service `com.neral.local`) only,
   never argv/env/files/logs; the zero-leak contract (B-27/B-33) is unchanged.

This decision re-scopes LOCAL-P0-B for the Owner's local self-use only. It is
not G-B PASS, not Phase 0 PASS, not Owner product acceptance, and not release
authorization. G-B and the deferred items remain for the later milestone node.

## OD-P0-CAP-01 — G-CAP reference-machine proxy (2026-11-23)

Owner approved these exact clauses:

1. Accept `Apple M4 Pro / 48GB / APFS` as the G-CAP reference-machine proxy,
   superseding the CAP-A2 default (`Apple Silicon M1 / 16GB / APFS`) for the
   Phase 0 G-CAP measurement.
2. The M4 Pro measurements (`docs/evidence/phase0/CAP/20261123T150726Z/`) are
   the authoritative G-CAP evidence. The near-threshold checks (CAP-06 backup
   53.3s/120s, CAP-10 100MB write 228ms, CAP-02 S2 cold start 1.69s/3s) are
   accepted as measured on the proxy and must be re-verified on the release
   hardware at RC-01.
3. This is a Phase 0 measurement-scope decision only — not G-X PASS, not
   Phase 0 PASS, not Owner product acceptance, and not release authorization.

## OD-P1-LOCAL-01 — local self-use line into Phase 1 (2026-11-23)

Owner approved these exact clauses:

1. Proceed to `LOCAL-P1-MVP` (Phase 1) under the local self-use line without
   waiting for G-B. G-B's four deferred groups (signing PR-1, clean-Mac PR-5,
   CI PR-3, formula style B-25) remain deferred to `LOCAL-RC-01`
   (release-hardware re-verification).
2. Phase 0 stays `NOT_PASSED` (G-B outstanding). Proceeding to Phase 1 is a
   disclosed process deviation from the Phase 0 §9.3 gate rule (Phase 0 PASS
   before writing the Phase 1 plan), authorized by the Owner for the local
   self-use scope only; it sets no precedent.
3. Phase 1 scope is OD-5 (Home / Decision / Outcome / Settings). The EXCLUDE
   list (History full surface, Feedback tickets, Pattern/Meaning Phase 2)
   stays out of MVP.
4. This is not Phase 0 PASS, not G-B PASS, not Owner product acceptance, and
   not release authorization.

## OD-P1-LOCAL-02 — visual onboarding (init/config/start) (2026-11-24)

Owner approved these exact clauses:

1. Add a visual onboarding surface to the local self-use MVP: initialize the
   Vault, configure the BYOK provider (key → macOS Keychain), and start —
   through a loopback web page instead of three separate CLI commands.
2. The entry point is a single command that opens the browser to the
   onboarding page when the Vault is uninitialized or the provider is
   unconfigured, then transitions to the main app (Home/Decision/Outcome/
   Settings).
3. Key entry through the onboarding page must be loopback-only,
   CSRF/Host/Origin-guarded (C defaults), never logged/echoed, and stored
   straight to the macOS Keychain (`com.neral.local`); the zero-leak contract
   (B-27/B-33) is unchanged.
4. This adds MVP slice S6 (onboarding); it is not a release requirement and
   not a Gate change.

## OD-P1-LOCAL-03 — menu-bar launcher (2026-11-24)

Owner approved these exact clauses:

1. Add a macOS menu-bar launcher as the visual entry point for the
   onboarding / start flow (a menu-bar icon; the Owner does not need the CLI
   command).
2. The launcher is a packaging/launch artifact: a Swift `.app` built with
   swiftc (no new Python dependency). "Setup / Start" launches the existing
   no-subcommand `neral`; "Open" opens the Core page; "Quit" stops the Core.
3. This adds MVP slice S7 (menu-bar launcher); it is not a release requirement
   and not a Gate change.

## OD-P1-UX-01 — LOCAL-P1-UX-PARITY-01 UI parity work scope (2026-11-25)

Owner authorized this task with these exact boundaries:

1. Input audit: `docs/evidence/runs/2026-11-25-ui-parity/QA_REPORT.md`
   (read-only browser audit, bound to candidate
   `a45e1bb4b084c85c23ed9311a928ca493c727e1b`). The Cloud/SaaS product was
   used only as a read-only behavioral reference; no Cloud source, CSS,
   screenshots, build artifacts, or private configuration may be copied.
2. Implement Local-owned structured analysis (versioned `local.read.v1`
   contract), a scannable decision workspace, and an explicit decision
   continuation loop in `apps/core`, `apps/web`, and `packages/contracts`.
   `packages/product-ui` is not modified (ownership transfer has not
   happened).
3. One billed provider call per analysis action (existing BudgetLedger
   cap), fake providers only in tests; malformed JSON or schema failure
   returns a typed error with zero partial persistence and no retry.
4. Every history analysis is retained append-only; old free-text summaries
   stay readable marked `legacy=true` and are never batch-rewritten. No
   automatic memory writes, decision changes, or AI-state advances.
5. This task does NOT change any Gate state and does not claim complete
   SaaS parity; About Me / long-term-understanding surfaces remain
   LOCAL-P1-UX-PARITY-02.
6. Evidence goes to `docs/evidence/runs/` bound to a real candidate commit;
   append-only git; no push, release, tag, remote, or deploy.

## OD-P1-UX-01-R1 — LOCAL-P1-UX-PARITY-01 R1 repair contract (2026-11-25)

Owner reviewed candidate `f28d3b476ee53822cb39243a660afb832f9622ad` and
ruled NEEDS_REPAIR. The R1 repair is authorized in this exact order,
append-only on the R1 baseline, with the same standing boundaries
(no amend/rebase, fake providers only, no product-ui modification, no
push/release/deploy, no Gate change):

1. local.read.v1 validator/schema consistency: no KeyError on missing or
   null `cautions`/`language`; null required arrays rejected; Python
   validator and JSON Schema aligned field-by-field; expected language
   passed by the pipeline and enforced; precision-guard test classes
   completed; user-sourced figures stay legal; the delivery statement
   must be NARROWED to what the validator actually enforces — precision
   patterns are a hard guarantee only for their matched classes, not a
   blanket ban on all invented numbers.
2. Analyze concurrency and billing durability: concurrent analyze must
   never call the provider twice and persist one result; the full
   check-revision → billed boundary → receipt → validation → commit
   flow must be serialized and durable (coordinator provider receipt or
   an equivalent); crash-after-provider must recover the result or
   explicitly disclose a possible billed-but-unsaved call; storage
   errors (IdempotencyConflict etc.) become stable typed PipelineErrors.
3. Frontend trust boundary: toStructuredRead validates the full shape;
   invalid reads degrade to an explicit legacy/corrupt-result UI; no
   guessing enums.
4. Home lifecycle: a dedicated read_ready group; analysis_ready leaves
   "continue thinking"; copy parity in zh-CN/zh-TW/en with order tests.
5. Workspace explainability/a11y: unique heading ids per revision; real
   angle display; based_on_supplement_sequence linked to its supplement;
   DOM test asserts no duplicate ids.
6. Evidence package R1: driver, dependencies, versions, driver SHA256,
   full commands and exit codes inside the run dir (never /tmp-only);
   exact persisted decision.choice/rationale assertions; set-aside
   confirmation screenshot; screenshot counts must match actual files;
   PROGRAM_STATE updated (stale "evidence pending"/"no commit follows"
   claims removed).

## OD-P1-UX-01-R2 — LOCAL-P1-UX-PARITY-01 R2 repair contract (2026-11-25)

Owner reviewed R1 candidate `3c94400af1712d31b3bbe1f54e3c2c41911efaa6`
and ruled NEEDS_REPAIR. The R2 repair is authorized in this exact order,
append-only on the R1 baseline, with the same standing boundaries:

1. review() must resolve analysis.structured payloads through
   `_resolve_analysis_payload` before building the prompt; the prompt
   must carry the latest structured judgment/premise/
   recommendation_summary (three-unique-sentinel assertion); R0 inline
   payloads and legacy analysis.ready compatibility preserved.
2. Non-analysis journal recovery (supplement/pause/decision/outcome)
   must NOT swallow an analyze action: resume only short-circuits when
   it actually recovered an analysis.structured result; otherwise the
   analyze proceeds; provider-call and revision counts asserted; tests
   cover supplement and the other non-analysis types.
3. Bare-number cross-semantic exemption removed: user "34 岁" no longer
   legalizes "34%" or "访谈 34 人"; exact-figure exemption is confined
   to known_basis kind=user_fact (recommended rule); prose restatement
   of user numbers must be hedged; hard-guarantee statements updated to
   match the code.
4. expected_language makes the language field REQUIRED and matching in
   the pipeline validation context (missing/null/mismatch → typed
   analysis.schema_invalid), with pipeline and HTTP tests; the general
   schema keeps language optional and the context rule is documented.
5. Frontend toStructuredRead parity: exact top-level and basis-item
   keys, all maxLengths/maxItems, language pattern+maxLength, provenance
   exact keys, usage must be a non-null non-array object; any failure
   degrades the whole read to the corrupt view; field-by-field parity
   tests read the canonical JSON Schema.
6. Evidence reproducibility: repo-root executable commands, explicit
   `cd apps/web && npm ci && npm run build` before browser QA, absolute
   driver path, recorded server PID and exit codes, server shut down at
   the end, commands.txt holds only final valid commands (failures
   marked diagnostic), QA re-run bound to the new final candidate SHA.

## OD-P1-UX-01-R4 — LOCAL-P1-UX-PARITY-01 R4 repair contract (2026-11-25)

Owner reviewed R3 candidate
`c362e5ebc8e10877d82e78045403f836e031e4f2` and ruled NEEDS_REPAIR.
Inherited process deviations being repaired alongside (recorded here so
no non-existent OD is ever cited): the R3 commit landed WITHOUT an OD
record and WITHOUT allowlisting its subject, so `make check` failed at
the R3 baseline; clause 1 authorizes the exact retroactive allowlist
entry for that one historical subject.

R4 authorization, append-only on c362e5e, fake providers only, no
product-ui modification, no push/tag/release/deploy, no Gate change:

1. Governance repair + budget: the R3 subject enters the allowlist
   verbatim (never reused), and the R4 budget is EXACTLY the following
   six subjects, each used at most once:
   `fix: correct LOCAL-P1-UX-PARITY-01-R4 basis validation`;
   `fix: correct LOCAL-P1-UX-PARITY-01-R4 user_fact quote binding`;
   `fix: correct LOCAL-P1-UX-PARITY-01-R4 hedge locality`;
   `fix: correct LOCAL-P1-UX-PARITY-01-R4 disclosure persistence`;
   `feat: add LOCAL-P1-UX-PARITY-01-R4 recovery UI`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R4 evidence candidate`.
2. `_basis_errors` must verify required keys (text/kind) BEFORE any
   field access; missing text, missing kind, empty objects, null,
   arrays, wrong types, and extra fields all return stable validation
   errors; provider JSON can never produce KeyError/TypeError; pipeline
   and HTTP map to typed `analysis.schema_invalid` with zero analysis
   events; validator/pipeline/HTTP parametrized tests.
3. user_fact binding is quote-equality: `user_fact.text` must equal the
   normalized `source_quote`, the quote must exist verbatim in the
   referenced problem/angle/confirmed supplement (correct sequence), all
   figures and units in the text must be covered by the quote verbatim,
   wrong source_kind/sequence is rejected, and unprovable claims must be
   model_inference/unverified. No semantic inference.
4. Hedges bind per figure by PROXIMITY and direction: each precision
   match is judged independently; a hedge clears only the figure it
   directly modifies (adjacent, no clause punctuation or other figure in
   between); one hedged figure never legalizes another.
5. Charged-call disclosure becomes a PERSISTENT confirmation-required
   marker: every unconfirmed analyze returns the same stable 409 with
   provider calls unchanged; only a strict JSON boolean `true` confirms
   (`"true"`/`"false"`/1/`{}`/`[]`/null are typed 422); confirmation
   atomically consumes the marker and performs exactly one new call;
   the marker survives Core restart; concurrent confirmations produce
   one call. UI: persistent pending_request/recovered_from_receipt/
   disclosure surfaces with explicit confirm/decline/resume buttons and
   no automatic retries or costs.
6. Evidence: final R4 candidate committed BEFORE verification; `make
   check` must genuinely exit 0; a NEW R4 evidence run with R4-titled
   DEPENDENCIES.md, actual SHA-256s, full stdout/stderr, PID, health,
   numeric exit codes, shutdown probe; commands.txt only from the actual
   candidate; no commit after evidence.

Budget bookkeeping (recorded truthfully at commit time): the
basis-validation subject was consumed by the governance repair commit
`f082a7a` (which carried the OD/allowlist healing). The clause-2 basis
code therefore lands in the next commit under the user_fact subject
together with the clause-3 user_fact code; the six-subject cap is
unchanged and no subject is reused.

## OD-P1-UX-01-R5 — LOCAL-P1-UX-PARITY-01 R5 remediation contract (2026-11-25)

Owner reviewed R4 candidate
`67aa9cf5b5a2671c9079cf15835d1decd3cfc949` and ruled NEEDS_REPAIR,
because charged recovery (1) loses the interrupted re-analysis context
(the marker does not durably preserve the angle/supplement request), and
(2) consumes the disclosure marker BEFORE a new call is authorized, so a
4xx validation failure silently destroys the recovery state.

Standing boundaries: append-only on c362e5e's descendant 67aa9cf; fake
providers only; no real Provider/Ollama calls or cost; no
packages/product-ui modification; no push/tag/release/deploy/remote; no
Gate change; no claim of complete SaaS parity or Owner acceptance.

1. Historical accuracy (recorded, never rewritten): R4's OD asserted a
   six-subject budget "each used at most once", but subject
   `fix: correct LOCAL-P1-UX-PARITY-01-R4 user_fact quote binding` was
   used TWICE (`5364a50` — an accidental empty commit — and `0a91190`).
   The Owner ACCEPTS `5364a50` explicitly ONLY as a one-time,
   non-precedent historical process deviation; R4 must not be described
   as having obeyed "each subject at most once". This record corrects
   the inaccurate R4 assertion without hiding or rewriting history.
2. R5 is authorized with EXACTLY the following five subjects, each used
   at most once, in this order:
   `chore: authorize LOCAL-P1-UX-PARITY-01-R5 remediation`;
   `fix: preserve LOCAL-P1-UX-PARITY-01-R5 charged replay intent`;
   `fix: correct LOCAL-P1-UX-PARITY-01-R5 recovery interaction`;
   `test: prove LOCAL-P1-UX-PARITY-01-R5 recovery semantics`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R5 evidence candidate`.
3. Charged markers must durably preserve validated replay context
   (contract version, angle, supplement sequence, initial-vs-re-analysis,
   mutation identity) across restart; unprovable markers get a stable
   typed error with zero calls and stay visible; receipt-recovery
   `pending_request` and charged-but-unsaved requests remain distinct
   and neither is silently discarded.
4. Confirmation ordering: replay context and re-analysis reason are
   validated BEFORE consumption; cancellation/pre-call refusals and
   boundary-entry failures never consume the marker; only entry into the
   possibly-chargeable boundary may consume it; one confirmation
   authorizes at most one call; the stored revision retains the original
   angle/supplement reference; no automatic retry on load, restart,
   polling, or GET.
5. Web: the disclosure carries the safe replay context; confirmation
   sends that context with a literal JSON boolean true; a failed
   confirmation re-enables the confirm button (parent-controlled busy or
   awaited finally) and shows an actionable typed error without hiding
   the disclosure.
6. Twelve recovery-semantics regression tests that fail on the R4
   candidate, realistic browser QA (existing revision + crashed charged
   re-analysis created through the pipeline, not a hand-written draft
   marker), and an R5 evidence run with actual per-command
   stdout/stderr/exit files, PID, health, shutdown status, SHA-256s,
   screenshot inventory, and final clean worktree; diagnostics kept in a
   separately labelled place; final R5 candidate committed BEFORE final
   verification; no commit after evidence.

## OD-P1-UX-01-R6 — LOCAL-P1-UX-PARITY-01 R6 remediation contract (2026-11-26)

Owner reviewed R5 candidate
`e3d7aa03e5844a1ffff9399dc6cc36f09a1a9806` and ruled NEEDS_REPAIR:
a confirmation was not bound to the specific charged marker being
accepted (any confirm consumed all charged markers; a stale/unknown
identity was indistinguishable from a live one), replay contexts were
not schema-validated (malformed values could reach the prompt or crash
the Web layer), request/context comparison was asymmetric (saved-null
vs supplied passed), lifecycle cleanup left intent sidecars behind, and
the recovery progress message was driven by the global busy flag.

Standing boundaries: append-only; fake providers only; no real
Provider/Ollama calls or cost; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance; all existing history
preserved.

1. R6 is authorized with EXACTLY the following six subjects, each used
   at most once, in this order:
   `chore: authorize LOCAL-P1-UX-PARITY-01-R6 remediation`;
   `fix: bind LOCAL-P1-UX-PARITY-01-R6 charged confirmation`;
   `fix: validate LOCAL-P1-UX-PARITY-01-R6 replay context`;
   `fix: correct LOCAL-P1-UX-PARITY-01-R6 recovery UI state`;
   `test: prove LOCAL-P1-UX-PARITY-01-R6 recovery safety`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R6 evidence candidate`.
2. Confirmation identity: a strict `confirmation_marker` field must
   match the live loaded marker set; missing/unknown/reused/malformed/
   path-like identities and `confirm_possibly_charged=true` without a
   live marker return typed `recovery.confirmation_stale` (409) with
   zero Provider calls; only the selected marker is consumed; a failed
   `_consume_marker` stops typed with zero calls; concurrent and
   sequential duplicates get at most one call/revision and a typed
   stale/already-consumed response — never relying only on the React
   busy flag or the in-process lock.
3. Exact replay-context schema enforced on both the intent sidecar and
   the materialized marker (exact fields, strict types, no booleans-as-
   integers, no extra fields, idempotency key consistent with
   decision/revision, revision consistent with persisted history);
   invalid contexts surface as an explicitly corrupt/absent context,
   return typed `recovery.no_safe_replay_context` on confirmation with
   zero calls, keep the marker visible, and never stringify malformed
   values; the Web layer validates defensively and never casts raw
   marker payloads.
4. Symmetric optional-field comparison (saved-null vs supplied, saved
   vs missing, saved vs different — all mismatches are typed 422 with
   zero calls); after validation the server-persisted context is the
   sole prompt authority.
5. Lifecycle cleanup: receipt roll-forward and successful analyses
   remove their matching intent sidecars; crash-before-receipt keeps
   the intent; boundary-entry failures keep the marker; post-claim
   failures recreate one honest disclosure without duplicating
   unrelated markers.
6. Recovery UI state is action-specific (`recovery-confirm` /
   `recovery-resume` / ordinary actions); only a charged confirmation
   shows `recovery.confirming`; failed confirmations re-enable the
   button; rapid double-clicks are suppressed client-side while server
   binding stays authoritative; malformed context renders a safe
   generic message.
7. Fifteen recovery-safety regression tests that fail on the R5
   candidate, realistic browser QA including a two-tab/double-confirm
   loser, and an R6 evidence run under
   `docs/evidence/runs/2026-11-26-ui-parity-01-R6/` with separate
   stdout/stderr/numeric-exit files for every command, separate numeric
   files for server start/PID/health/kill/wait/final-pgrep (pgrep codes
   never labeled as the server process exit code), final git status
   files, SHA-256s, screenshot inventory, and the candidate SHA;
   commands.txt only the successful final run; diagnostics separate;
   the final candidate committed BEFORE verification; no commit after
   evidence.

## OD-P1-UX-01-R7 — LOCAL-P1-UX-PARITY-01 R7 remediation contract (2026-11-26)

Owner reviewed R6 candidate
`ba5bc7300c901bfa9d0bfb6fd19f2af1bee426c1` and ruled NEEDS_REPAIR:
the raw intent sidecar was normalized rather than schema-validated
(`.get()` defaults and `is True` could mask missing/false fields;
deleting `supplement_sequence` could silently turn an angle+supplement
replay into angle-only), disclosure lineage was not reconciled by
request identity (a failed consumption followed by resume could leave
two live disclosures for one interrupted request), intent sidecars were
not cleaned at every committed seam, real `os.rename` error semantics
were collapsed into one monkeypatch-shaped code, and the recovery
progress/controls were driven by the global busy flag with a click
guard released before the async request settled.

Standing boundaries: append-only; fake providers only; no real
Provider/Ollama calls or cost; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance; all existing history
preserved.

1. R6 is followed by R7 with EXACTLY the following six subjects, each
   used at most once, in this order:
   `chore: authorize LOCAL-P1-UX-PARITY-01-R7 remediation`;
   `fix: enforce LOCAL-P1-UX-PARITY-01-R7 intent schema`;
   `fix: reconcile LOCAL-P1-UX-PARITY-01-R7 disclosure lineage`;
   `fix: correct LOCAL-P1-UX-PARITY-01-R7 recovery controls`;
   `test: prove LOCAL-P1-UX-PARITY-01-R7 seam closure`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R7 evidence candidate`.
   The finalize commit carries governance/finalization documentation
   ONLY — no production code or tests may first land under it.
2. One dedicated validator for the RAW `analysis_request_intent`
   sidecar: exact raw key set (code, schema, angle,
   supplement_sequence, revision, initial, idempotency_key,
   created_at — both missing and extra keys rejected); `code` exact;
   `created_at` a non-empty string; raw `initial` passed into
   validation (no `is True` normalization); no `.get()` defaults for
   required fields; strict per-field types; idempotency key exact for
   decision/revision. Invalid sidecar → context null → confirmation
   returns typed `recovery.no_safe_replay_context`, zero calls, marker
   retained. Parametrized delete-each-key and wrong-type tests.
3. Disclosure lineage reconciled by the persisted request identity
   (idempotency key), never by message text or array order: at most one
   live charged disclosure per interrupted request; a failed
   consumption followed by resume must not add a second; pre-existing
   duplicates reconcile provider-free; successful completion removes
   every stale duplicate bound to the completed request; context-null
   markers are never merged with unrelated requests; unrelated charged
   requests are preserved.
4. Intent sidecars removed at EVERY committed seam (after_committed,
   before_done, receipt-ready recovery, normal success) while
   uncommitted possibly-charged intents are retained for disclosure
   reconstruction.
5. Real storage error semantics documented and tested at the actual
   `os.rename` seam: FileNotFoundError → `recovery.confirmation_stale`
   (already consumed); other rename failures surface the documented
   typed interrupted-commit error with zero calls.
6. Recovery controls: disabled when `busy || activeAction !== null`;
   `recovery.confirming` only for a charged confirmation; onConfirm/
   onResume return Promises and the synchronous click guard stays
   claimed until the Promise settles; ordinary mutations never show
   charged progress; failure re-enables; two-tab protection remains
   server-authoritative. Interaction tests must actually invoke click
   handlers.
7. Fifteen seam-closure regression tests that fail on the R6 candidate,
   browser QA with a two-tab/double-confirm loser, and an R6-style
   evidence run under `docs/evidence/runs/2026-11-26-ui-parity-01-R7/`
   whose commands.txt contains exactly one final server PID, one
   health result, one driver invocation/exit, one kill result, one
   NUMERIC wait exit (never a word), one final pgrep result — with
   git status stdout/stderr/exit, per-command stdout/stderr/exit,
   SHA-256s, screenshot inventory, candidate SHA, diagnostics
   separate, final candidate committed BEFORE verification, no commit
   after evidence.

## OD-P1-UX-01-R8 — LOCAL-P1-UX-PARITY-01 R8 remediation contract (2026-11-26)

Owner reviewed R7 candidate
`d7ff0c8814c9c6d280fee9467a4dc3eb2f6f0d42` and ruled NEEDS_REPAIR:
committed-seam intent-sidecar cleanup was wrapped in
`except OSError: pass` with comments claiming a next-cycle retry that
did not actually exist (the rolled-forward journal never reappears, so
a failed cleanup lingered forever); disclosure reconciliation and the
completion sweep could silently fail on non-ENOENT storage errors while
still presenting at most one marker; and a stale charged marker bound
to an ALREADY-COMMITTED revision could still render as a paid-
confirmation recovery request.

Also recorded: the Owner ACCEPTS the R7 finalize/test commit-order
deviation ONLY as a one-time, non-precedent historical process
deviation; it must not be read as prior approval, and history is not
rewritten.

Standing boundaries: append-only on d7ff0c8; fake providers only; no
real Provider/Ollama calls or cost; no packages/product-ui
modification; no push/tag/release/deploy/remote; no Gate change; no
claim of complete SaaS parity or Owner product acceptance.

1. R8 is authorized with EXACTLY the following five subjects, each used
   at most once, in this order:
   `chore: authorize LOCAL-P1-UX-PARITY-01-R8 remediation`;
   `fix: make LOCAL-P1-UX-PARITY-01-R8 cleanup retryable`;
   `test: prove LOCAL-P1-UX-PARITY-01-R8 cleanup convergence`;
   `docs: correct LOCAL-P1-UX-PARITY-01-R8 evidence replay`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R8 evidence candidate`.
   The finalize commit carries governance/finalization documentation
   ONLY.
2. Committed-seam sidecar cleanup must be durably retryable: a
   transient (non-ENOENT) failure persists a durable cleanup entry
   (on disk, never process-state only); the next safe analyze/read/
   recovery cycle completes the cleanup provider-free; cleanup
   failures never trigger Provider calls or re-billing; transient
   cleanup failure must not lose the request intent.
3. Disclosure lineage under transient failures: reconciliation and the
   completion sweep persist retryable entries instead of silently
   claiming completion; a stale charged marker bound to an already-
   committed revision is excluded from the paid-confirmation recovery
   presentation; after storage recovers, subsequent cycles converge to
   zero stale same-request markers; context-null, corrupt-context, and
   unrelated markers are never merged or dropped.
4. Regression tests (failing on the R7 candidate, passing on R8) must
   cover the ten directive scenarios, with at least one transient
   failure injected at the REAL file rename seam (e.g. directory
   permissions) rather than only monkeypatching the outermost method.
5. Evidence: a NEW R8 run whose commands.txt contains exactly one
   final server start/PID, one health result, one driver invocation
   and exit, one kill, one numeric wait exit, one final pgrep, final
   git-status stdout/stderr/exit, candidate SHA, SHA-256s, screenshot
   inventory, and per-command stdout/stderr/exit files; diagnostics
   separate; the final candidate committed BEFORE verification; no
   commit after evidence; the final worktree clean.

## OD-P1-UX-01-R9 — LOCAL-P1-UX-PARITY-01 R9 remediation contract (2026-11-26)

Owner reviewed R8 candidate
`3d8209b29cf39f892e48034ead78a3545f0454b8` and ruled NEEDS_REPAIR:
the committed-lineage check used revision <= structured_count instead
of verifying actual committed events, corrupt markers (invalid
revision, key mismatch) could be silently removed by the cleanup scan,
and the marker consume rename→unlink intermediate state left
`.consumed-*` tombstones that `_read_markers` treated as live.

Standing boundaries: append-only; fake providers only; no real
Provider/Ollama calls or cost; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance.

1. R9 is authorized with EXACTLY the following six subjects, each used
   at most once, in this order:
   `chore: authorize LOCAL-P1-UX-PARITY-01-R9 remediation`;
   `fix: validate LOCAL-P1-UX-PARITY-01-R9 recovery lineage`;
   `fix: make LOCAL-P1-UX-PARITY-01-R9 marker consumption recoverable`;
   `test: prove LOCAL-P1-UX-PARITY-01-R9 paid recovery safety`;
   `docs: correct LOCAL-P1-UX-PARITY-01-R9 evidence lifecycle`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R9 evidence candidate`.
2. A single, server-authoritative marker classifier must be used by
   cleanup, pending_disclosures, the analyze 409 gate, confirm
   selection, and duplicate reconciliation. A marker is stale-satisfied
   only when: its context passes full `_validate_replay_context`, the
   idempotency key matches decision/revision exactly, AND there is a
   corresponding committed analysis.structured event (verified by
   actual committed lineage, not just revision <= count).
3. Corrupt, missing-field, extra-field, revision/key-mismatch, and
   wrong-type contexts must not be cleaned up, hidden, or merged.
   Confirmation must return `recovery.no_safe_replay_context`, zero
   calls, marker retained. Even if stale-satisfied marker deletion
   temporarily fails, the UI and gate must use the same classifier.
4. Marker consume: rename success = atomic claim acquired; tombstone
   unlink failure does not undo the claim; `.consumed-*` tombstones
   never appear as pending disclosures, confirmation markers, duplicate
   markers, or 409 gate inputs; tombstone cleanup is provider-free and
   retried every cycle; non-ENOENT rename failure still returns the
   typed interrupted-commit error; FileNotFoundError still means stale
   loser; crash-after-rename is recovered by the durable journal.
5. Fifteen regression tests that fail on the R8 candidate, including
   at least one test injecting a transient failure at the REAL file
   rename/unlink seam.
6. Evidence: a NEW R9 run whose commands.txt contains actual,
   copy-executable commands (not summaries), one final server PID/
   health/driver/kill/wait/pgrep lifecycle, per-command
   stdout/stderr/exit files, git status three files, SHA-256s,
   screenshot inventory, and the candidate SHA; diagnostics separate;
   final candidate committed BEFORE verification; no commit after
   evidence; final worktree clean.

## OD-P1-UX-01-R10 — LOCAL-P1-UX-PARITY-01 R10 remediation contract (2026-11-26)

Owner reviewed R9 candidate
`9bd1e9715c1c11085ab2bff1c0040f4d33399023` and ruled NEEDS_REPAIR.
The Owner also ACCEPTS the R9 deviation (subjects 2+3 combined into
one commit, subject 2 omitted) ONLY as a one-time, non-precedent
historical process deviation; history is preserved, not rewritten.

Standing boundaries: append-only; fake providers only; no real
Provider/Ollama calls or cost; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance.

1. R10 is authorized with EXACTLY the following six subjects, each used
   at most once, in this order (no combining, no reordering):
   `chore: authorize LOCAL-P1-UX-PARITY-01-R10 remediation`;
   `fix: unify LOCAL-P1-UX-PARITY-01-R10 marker classification`;
   `fix: bind LOCAL-P1-UX-PARITY-01-R10 committed identity`;
   `test: prove LOCAL-P1-UX-PARITY-01-R10 recovery isolation`;
   `docs: correct LOCAL-P1-UX-PARITY-01-R10 evidence record`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R10 evidence candidate`.
2. Unified marker classifier: cleanup, pending_disclosures, 409 gate,
   confirm selection, incoming disclosure reconciliation, and duplicate
   reconciliation must ALL use the same classifier result. No path may
   make merge/delete/hide/stale decisions from unverified
   context.idempotency_key, context.revision, array order, or filename
   ordering alone.
3. Precise committed identity: `_committed_analysis_lineage` must
   return actual committed identity records (decision_id, revision,
   event idempotency_key, resolved payload revision, provider_call_id
   when present) rather than bare set[int]. stale_satisfied requires
   ALL identity fields to match exactly. Corrupt sidecars whose
   revision numerically matches must NOT be deleted by cleanup.
4. Confirmation path: remove unused pseudo-parsing (e.g. wrapping the
   marker as an inline payload without using the result). Confirm
   selects only from classifier-verified active markers.
5. Sixteen recovery-isolation regression tests that fail on the R9
   candidate, realistic browser QA, and an R10 evidence run under
   `docs/evidence/runs/2026-11-26-ui-parity-01-R10/` with the R10
   reproduction format (actual commands, per-command files, numeric
   exits, diagnostics separate), final candidate committed BEFORE
   verification, no commit after evidence, final worktree clean.

## OD-P1-UX-01-R11 — LOCAL-P1-UX-PARITY-01 R11 remediation contract (2026-11-26)

Owner reviewed R10 candidate
`75c8404217f3f62ee7af02dc8277cf71fc21554c` and ruled NEEDS_REPAIR.

The Owner also ACCEPTS the R10 deviation — commits `d90c5cd` AND
`f0b395e` both used the subject `fix: bind
LOCAL-P1-UX-PARITY-01-R10 committed identity` (the six-subject budget
was exceeded; seven commits landed) — ONLY as a one-time,
non-precedent historical process deviation. History is preserved, not
rewritten. EVIDENCE TRUTH CORRECTION (recorded here because the R10
RUN_RECORD omitted it): the R10 commit range
`9bd1e9715c1c11085ab2bff1c0040f4d33399023..75c8404217f3f62ee7af02dc8277cf71fc21554c`
contains SEVEN commits, and the R10 RUN_RECORD's commit list named
only six, omitting `f0b395e39f42267e26df7baaf22f161308c8e90d`. R11
must record this correction durably (this record, the R11 evidence
record, and docs/evidence/README.md) — three consecutive rounds
(R8–R10) had evidence-record errors, so R11 adds an automated evidence
validator (clause E) instead of relying on manual claims.

Standing boundaries: append-only; fake providers only; no real
Provider/Ollama calls or cost; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance.

1. R11 is authorized with EXACTLY the following six subjects, each
   used EXACTLY once, in this order (no combining, no reordering, no
   duplicates):
   `chore: authorize LOCAL-P1-UX-PARITY-01-R11 remediation`;
   `fix: bind LOCAL-P1-UX-PARITY-01-R11 exact analysis identity`;
   `fix: complete LOCAL-P1-UX-PARITY-01-R11 recovery classification`;
   `test: prove LOCAL-P1-UX-PARITY-01-R11 recovery reachability`;
   `docs: correct LOCAL-P1-UX-PARITY-01-R11 evidence truth`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R11 evidence candidate`.
   Production code may land ONLY in subjects 2 and 3; the test subject
   contains ONLY tests; docs/finalize contain NO production code and
   NO tests. Subject allocation note: subject 1 carries the OD record,
   the subject allowlist entries, AND the new governance evidence
   validator `tools/governance/check_evidence.py` (governance tooling,
   not product behavior); subject 4 carries ALL new tests, including
   the validator's own rule tests.
2. Exact committed identity (clause A): the set[int] committed-lineage
   design is DELETED. A single identity structure binds decision_id,
   resolved revision, event envelope idempotency_key, and payload
   provider_call_id (when present). A committed identity is formed
   ONLY when: the resolved revision is a strictly positive int
   (bool/float/string rejected); the envelope key EXACTLY equals
   `<decision_id>-analysis-structured-<revision>`; a present payload
   provider_call_id EXACTLY equals the envelope key; and the payload
   and envelope belong to the SAME analysis.structured event. The
   classifier, cleanup, confirm, completion sweep, and intent cleanup
   all consume this identity — no bare set[int] may be passed or
   compared anywhere. An intent sidecar is deleted ONLY when it fully
   passes `_validate_raw_intent_sidecar` AND its key/revision, the
   event envelope key, the resolved revision, and the provider_call_id
   (when present) are ALL consistent.
3. Complete classification coverage (clause B): incoming disclosure
   reconciliation, duplicate reconciliation, cleanup,
   pending_disclosures, the analyze 409 gate, confirm selection, and
   the successful completion sweep ALL call the same classifier; the
   completion sweep must NOT compare raw context.idempotency_key.
   corrupt/context_null are never deleted, hidden, or merged; only
   actives with EXACTLY the same validated identity dedup;
   stale_satisfied comes ONLY from an exact committed identity;
   corrupt/context_null confirm → recovery.no_safe_replay_context;
   stale_satisfied confirm → recovery.confirmation_stale; only active
   markers enter next-revision/angle/supplement validation; the
   confirm path branches on the classifier FIRST; after completion
   only markers the classifier re-judges stale_satisfied are cleaned.
4. Real UI recovery reachability (clause C): when active and
   corrupt/context_null markers coexist, a real user must be able to
   see and confirm the ACTIVE disclosure. The frontend explicitly
   selects the disclosure carrying a valid replay context as THE
   confirmable banner (corrupt/context_null render only after the
   active one is handled). A real React click test with input order
   corrupt → context_null → active must show that the visible confirm
   button sends the ACTIVE marker, and the fake provider is called
   exactly once (end-to-end in browser QA). Tests must not merely
   call the API to hand-pick the active marker.
5. Sixteen regression tests (clause D) that fail on the R10 candidate
   and pass on R11, covering: same revision/different event key; same
   event key/different resolved revision; provider_call_id ≠ event
   key; bool/float/string resolved revisions; no misjudged stale for
   any of those; no analyze bypass past the confirmation gate; corrupt
   intent sidecars not deleted on coincidental single-field matches;
   completion sweep retaining same-raw-key corrupt markers;
   active+corrupt+context_null coexistence with corrupt sorting
   first; real React click sending the active marker; corrupt/
   context_null retention after a successful active confirm; stale →
   confirmation_stale; corrupt → no_safe; active confirm → exactly
   one call; two-tab concurrent confirm → exactly one call; tombstone
   guarantees preserved from R10.
6. Automated evidence validation (clause E): R8–R10 had three
   consecutive evidence-record errors, so this round adds
   `tools/governance/check_evidence.py` with tests fixing the rules:
   commands.txt must contain the ACTUAL command strings (git diff
   --check, make check, pytest -q, npm test, npm run typecheck, npm
   ci, npm run build, server start, health, driver, kill, wait, pgrep,
   git status) — summary-only lines like `[pytest] exit=0` fail; all
   stdout/stderr/exit files must exist; driver.exit,
   qa_server.kill.exit, qa_server.wait.exit, qa_server.pgrep.exit are
   mandatory; every exit file is purely numeric; wait must be a real
   child-process wait (expected 143 on SIGTERM); the final git-status
   exit is 0 with empty stdout/stderr; candidate SHA, SHA-256 file,
   screenshot inventory, and QA result must agree. The R11
   commands.txt carries copy-pasteable shell commands (real redirects
   and exit capture), never result summaries posing as commands. The
   candidate is committed BEFORE verification; NO commit after
   evidence; the final worktree is clean. The delivery report lists
   `git log --format='%H %s' 75c8404..HEAD` verbatim.

## OD-P1-UX-01-R12 — LOCAL-P1-UX-PARITY-01 R12 remediation contract (2026-11-27)

Owner reviewed R11 candidate
`35e257eb1fe853326c117b8ff435fdf300059bf4` and ruled NEEDS_REPAIR.

GOVERNANCE TRUTH about R11's 7th commit, recorded durably here as the
Owner directs:

1. The Owner ACCEPTS the R11 7th commit `fix: correct
   LOCAL-P1-UX-PARITY-01-R11 reachability test typing` ONLY as a
   one-time, non-precedent historical process deviation. History is
   preserved, not rewritten.
2. CORRECTION OF THE R11 NARRATIVE: the R11 commit message and RUN_RECORD
   described the allowlist entry as a "pre-add". It was NOT: the
   allowlist entry for the 7th subject was added IN the same commit as
   the fix it authorizes, i.e. the subject was allowlisted at its own
   landing time, NOT before use. That is not a pre-registration and must
   not be described as one. R12 restores true pre-registration: every
   R12 subject below is allowlisted in this governance commit BEFORE any
   of them is used.
3. EVIDENCE-NARRATIVE DEFECT: the R11 RUN_RECORD states server
   `PID 74189` while the raw recorded artifact `logs/qa_server.pid`
   contains `74167` — the narrative did not match the recorded evidence.
   The R11 evidence validator did NOT detect this, because it validated
   structure and raw files but never cross-checked the narrative.
   R12 extends the validator to read the candidate SHA, PID, health,
   kill, wait, and pgrep OUT of RUN_RECORD.md and compare them
   item-by-item against the raw files; any mismatch is a failure. The
   extended validator must FAIL on the R11 evidence directory (reason
   includes the PID mismatch) and PASS on the R12 evidence directory.

Standing boundaries: append-only; fake providers only; no real
Provider/Ollama calls or cost; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance.

1. R12 is authorized with EXACTLY the following five subjects, each used
   EXACTLY once, in this order (no combining, no reordering, no
   duplicates, NO additional commit):
   `chore: authorize LOCAL-P1-UX-PARITY-01-R12 remediation`;
   `fix: preserve LOCAL-P1-UX-PARITY-01-R12 blob provider identity`;
   `test: prove LOCAL-P1-UX-PARITY-01-R12 production identity binding`;
   `docs: correct LOCAL-P1-UX-PARITY-01-R12 evidence narrative`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R12 evidence candidate`.
   Production code may land ONLY in subject 2; subject 3 carries ONLY
   tests and evidence-validator rule tests; subjects 4/5 carry NO
   production code and NO tests. Subject allocation note (R11
   precedent): subject 1 carries the OD record, the pre-registered
   allowlist entries, AND the extension of the governance evidence
   validator `tools/governance/check_evidence.py` (governance tooling,
   not product behavior); subject 3 carries ALL new tests, including
   the extended validator's rule tests.
2. Real blob-reference identity (clause A): `_committed_identities()`
   must read, from the SAME analysis.structured event, the event
   envelope idempotency_key, the RAW event reference payload's
   provider_call_id, the resolved blob result revision, and
   decision_id. provider_call_id must NOT be read from
   `_resolve_analysis_payload()`'s return value, because the real
   provider_call_id lives on the OUTER reference payload. For
   `event.payload.kind == "analysis_result"`: provider_call_id must
   exist and be a non-empty string; must EXACTLY equal the envelope
   key; the envelope key must EXACTLY equal
   `<decision_id>-analysis-structured-<resolved revision>`; the
   resolved revision must be a strictly positive int (bool/float/
   string rejected); the blob must pass the existing hash/integrity
   checks; ANY failure means NO committed identity. Legacy inline
   events keep an explicit compatibility branch: a present
   provider_call_id must equal the envelope key; absence is the
   documented legacy inline contract (R0-era inline events carry
   none) and is pinned by tests; the lenient blob-reference rule is
   never applied to production events.
3. Twelve regression tests (clause B) that fail on the R11 candidate
   and pass on R12: a real coordinator/provider-flow blob-reference
   fixture (not synthetic-only); the formed identity's
   provider_call_id equals the outer event key, not None; hash-valid
   blob + correct revision/key with a wrong outer provider_call_id
   forms NO identity; its charged marker stays active;
   thread_state() neither deletes nor hides it; a plain analyze is
   409-gated with zero new fake-provider calls; confirm with the
   correct marker follows the original contract (typed refusal with
   zero calls in the corrupted-history scenario; exactly-one-call
   success in the honest lifecycle); blob-reference events missing
   provider_call_id or carrying null/array/number/empty-string form
   NO identity; the legacy inline with/without matrix; blob digest
   mismatch keeps returning the existing integrity typed error.
4. R12 evidence (clause D): a brand-new evidence directory whose
   commands.txt is executable as one continuous script; web commands
   run in SUBSHELLS (`(cd apps/web && npm test) >...`) — never a bare
   `cd apps/web ...; cd ..` that strands the main shell on failure;
   actual commands with redirects/exit capture; per-command
   stdout/stderr/exit; driver.exit; numeric kill/wait/pgrep files; a
   same-shell real wait (143 on SIGTERM); RUN_RECORD narrative values
   (candidate SHA, PID, health, kill, wait, pgrep) EXACTLY equal to
   the raw files; candidate SHA, SHA-256, QA result, and screenshot
   inventory agreeing; diagnostics separate. Final execution: the
   R11-evidence NEGATIVE validator run (must fail, reason containing
   the PID mismatch), the R12 validator (must pass), git diff
   --check, make check, full pytest, vitest, typecheck, npm ci,
   build, fake-provider browser QA. Candidate committed BEFORE
   verification; NO commit after evidence; final worktree clean. The
   delivery report outputs `git log --format='%H %s' 35e257e..HEAD`
   verbatim.

## OD-P1-UX-01-R13 — LOCAL-P1-UX-PARITY-01 R13 remediation contract (2026-11-27)

Owner reviewed the R12 candidate
`9e854248141012b93040495883c740b2dbf7ab1a` and ruled its EVIDENCE
AUDITABILITY NEEDS_REPAIR. Three defects, none of them product
behavior:

1. NARRATIVE-ONLY RED/GREEN PROOF: the R12 RUN_RECORD's "Fail-on-R11
   proof" section claims `tests/runtime/test_p1_ux_parity_r12.py`
   fails on the R11 candidate `35e257e` with 12 failed / 2 passed, and
   passes on R12 with 14/14 — but NO raw artifacts (command, stdout,
   stderr, exit) of either run exist in the R12 evidence directory.
   The claim is exactly the narrative-only evidence class the R12
   validator was built to eliminate.
2. NON-RE-RUNNABLE EVIDENCE FLOW: the R12 RUN_RECORD's mechanical
   values (candidate SHA, PID, health, kill, wait, pgrep) were
   hand-written prose that the validator could only check against raw
   files AFTER the fact. The R12 DEPENDENCIES.md and diagnostics.txt
   disclose the consequence: a fresh execution records a NEW server
   PID while the frozen narrative keeps the OLD one, so the recorded
   flow cannot be re-executed from zero to a validator PASS. The
   R11 PID mismatch (74189 vs 74167) was born exactly this way.
3. UNTESTED RECEIPT-RECOVERY IDENTITY: the §5.5 resume path commits
   blob-reference events FROM THE RECEIPT (coordinator.resume,
   `recovered_from_receipt: True`), but no test pins that the
   recovered identity's provider_call_id equals the SAME event's
   envelope key, nor that a wrong or null receipt provider_call_id
   forms NO committed identity.

Standing boundaries for R13: append-only; NO production code changes
in any subject (this round repairs evidence auditability only); fake
providers only; no real Provider/Ollama calls or cost; no external
system tests; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; no claim of complete
SaaS parity or Owner product acceptance.

1. R13 is authorized with EXACTLY the following five subjects, each
   used EXACTLY once, in this order (no combining, no reordering, no
   duplicates, NO additional commit):
   `chore: authorize LOCAL-P1-UX-PARITY-01-R13 remediation`;
   `chore: mechanize LOCAL-P1-UX-PARITY-01-R13 evidence flow`;
   `test: prove LOCAL-P1-UX-PARITY-01-R13 receipt recovery identity`;
   `docs: index LOCAL-P1-UX-PARITY-01-R13 evidence format`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R13 evidence candidate`.
   TRUE pre-registration: these entries are allowlisted in THIS
   governance commit (docs/governance/OWNER_DECISIONS.md and
   tools/governance/check_boundaries.py) BEFORE any subject is used.
   Allocation: subject 1 carries the OD record and the allowlist
   pre-add only; subject 2 carries the governance tooling
   (tools/governance/run_evidence_r13.py, the
   tools/governance/check_evidence.py --require-red-green extension)
   AND its rule tests ATOMICALLY — a deliberate difference from the
   R12 allocation, whose tests-only-in-subject-3 rule forced the
   disclosed RED intermediate commit b0b434c; this round EVERY commit
   is green; subject 3 carries ONLY the receipt-recovery identity
   regression tests; subjects 4/5 carry NO code. NO subject carries
   production code.
2. RED/GREEN RAW LOGS (clause A): the R13 evidence flow MUST execute
   `tests/runtime/test_p1_ux_parity_r12.py` (the candidate's
   committed copy, byte-unmodified) on a DETACHED WORKTREE of the R11
   candidate `35e257eb1fe853326c117b8ff435fdf300059bf4`, recording the
   actual command, stdout, stderr, and exit as raw artifacts
   (pytest_r11_red.*). The flow MUST assert the result is EXACTLY
   `12 failed, 2 passed` with exit 1 — any other result ABORTS the
   evidence run. The same file on the R13 candidate is recorded as
   pytest_green.* and MUST be EXACTLY `14 passed` with exit 0.
3. FLOW REFACTOR (clause B): tools/governance/run_evidence_r13.py
   executes the WHOLE evidence flow from zero in one continuous run:
   refuses a dirty HEAD; captures per-command stdout/stderr/exit;
   runs the server lifecycle in ONE shell with THIS run's PID written
   to logs/qa_server.pid, and kill/wait/pgrep read THAT FILE (never a
   stale or inherited PID); REGENERATES RUN_RECORD.md FROM the raw
   files (candidate SHA from git rev-parse; lifecycle values from
   logs/qa_server.*; red/green counts parsed from the raw pytest
   logs; suite counts parsed from the raw logs) BEFORE validation;
   ends with the evidence validator PASS. Re-running the flow from
   zero MUST converge to PASS with the new run's own PID — the
   R11/R12 hand-written-narrative dependency is abolished.
4. VALIDATOR EXTENSION (clause C): check_evidence.py gains a
   --require-red-green mode that REQUIRES the raw red/green artifacts
   and command lines (the worktree add, the R11 candidate SHA literal,
   the test file path), enforces the exact counts and exits from the
   RAW logs (12 failed / 2 passed exit 1; 14 passed exit 0), and
   cross-checks the RUN_RECORD red/green tokens against those raw
   logs — narrative-only red/green claims can never validate again.
   The mode is flag-gated: without it the R11 and R12 evidence
   directories keep validating unchanged. Its rule tests land WITH
   the extension in subject 2.
5. RECEIPT-RECOVERY IDENTITY TESTS (clause D): a real crash-after-
   receipt fixture (§5.5): the recovered blob-reference event's
   committed identity MUST carry provider_call_id EXACTLY equal to
   that same event's envelope key, with zero new provider calls; a
   receipt tampered to a wrong provider_call_id and a receipt with a
   null provider_call_id each commit their recovered event but form
   NO committed identity; the follow-up plain analyze stays
   typed-gated with zero provider calls.
6. R13 evidence (clause E): everything in OD-P1-UX-01-R12 clause D
   PLUS the red/green raw artifacts and the flow-of-clause-B
   properties. Final execution order: git diff --check, make check,
   full pytest, vitest, typecheck, npm ci, build, the red/green
   pytest runs, fake-provider browser QA (server start/health/driver/
   kill/wait/pgrep in ONE shell, PID from this run), RUN_RECORD
   regenerated from raw files, evidence validator PASS (flagged),
   flagged validator NEGATIVE on the R12 directory (must fail —
   missing red/green artifacts), unflagged validator NEGATIVE on the
   R11 directory (must fail — the PID mismatch), final git status
   clean. Candidate committed BEFORE verification; NO commit after
   evidence; final worktree clean. The delivery report outputs
   `git log --format='%H %s' 9e854248141012b93040495883c740b2dbf7ab1a..HEAD`
   verbatim.
7. DISCLOSURE: a passing engineering test run is NOT product
   acceptance. The Owner-pending items from R12 carry forward
   unchanged: Real-Provider acceptance (fake only, zero real calls,
   zero cost) and product-experience acceptance of the recovery
   surfaces.

## OD-P1-UX-01-R14 — LOCAL-P1-UX-PARITY-01 R14 remediation contract (2026-11-27)

Owner independently re-reviewed the R13 candidate
`9161c5f39abe3db0ba711a60f3e35956cbb10121` and ruled its EVIDENCE AND
GOVERNANCE TRUTH NEEDS_REPAIR. R14 repairs evidence and governance
truth ONLY; NO product code changes in any subject.

RATIFICATION of the R13 sixth and seventh commits, recorded durably
as the Owner directs (history preserved, nothing rewritten):

1. The Owner ratifies BOTH R13 one-time commits — `1dc3329` (lifecycle
   repair) and `9161c5f` (commands.txt ordering repair) — which were
   authorized LIVE during the R13 session (asked and answered each
   time) AFTER the five pre-registered subjects were exhausted. Both
   are governance-tooling-only; their allowlist entries landed IN
   their own commits: landing-time allowlisting, NOT pre-registration
   — the same non-precedent pattern as R11's 7th commit. They must
   never be cited as a budget self-service precedent.
2. CORRECTION: PROGRAM_STATE's R13 record states R13 was "append-only
   with five exact subjects, each exactly once". That describes the
   pre-registration, NOT the final commit set: R13 ultimately
   comprises SEVEN commits (the five pre-registered subjects plus the
   two ratified one-time repairs above). R14 commit 1 appends a
   correction note to PROGRAM_STATE; the original sentence is kept,
   not rewritten.

R14 EVIDENCE-TRUTH DEFECTS being repaired (owner findings on R13):

A. SERVER LIFECYCLE NOT PID-BOUND: the R13 lifecycle killed a bash
   SUBSHELL while the actual server (`uv run` + python) survived as
   an orphan; the residue proof then needed a GLOBAL
   `pkill -f qa_server.py` — a pattern that could kill OTHER tasks'
   servers. R14: the pid file MUST bind the ACTUAL managed server
   process (exec pattern so $! IS the server); kill and wait MUST
   target that process; NO global pkill anywhere; the no-residue
   proof MUST be scoped to this round's unique identity (the run
   directory path in the server's own argv); wait 143 is recorded
   only when actually waiting THIS round's server (re-proven
   empirically: SIGTERM to the exec'd real server → wait 143,
   process reaped, no orphan).
B. VITEST COUNTS AMBIGUOUS: RUN_RECORD said "101 passed (10 files)"
   prose. R14: the RUN_RECORD MUST state "101 tests / 10 files"; the
   validator MUST parse BOTH raw lines (`Test Files  N passed (M)`,
   `Tests  X passed (Y)`) from vitest.stdout and cross-check the
   RUN_RECORD tokens; failing-capable rule tests required.
C. COMMANDS.TXT OVERCLAIM: R13 called commands.txt "executable as ONE
   continuous script from the repo root" — it is NOT independently
   from-zero executable (it cannot regenerate RUN_RECORD,
   DEPENDENCIES, diagnostics, receipts, or run the validator
   battery). R14: commands.txt is reclassified as the AUDIT TRAIL of
   actually-executed commands; the CANONICAL reproduction entry
   point is `tools/governance/run_evidence_r14.py`.
D. CONVERGENCE CLAIM WITHOUT DURABLE RECEIPTS: the R13 delivery
   reported two from-zero runs by chat PIDs only. If R14 claims
   from-zero convergence, EACH successful run MUST persist an
   immutable receipt (never overwritten by any later run) recording
   candidate, PID, start/end times, total exit code, validator
   results, and artifact summary hashes.

Standing boundaries: append-only; NO product code changes; fake
providers only; no real Provider/Ollama calls or cost; no external
system tests; no packages/product-ui modification; no
push/tag/release/deploy/remote; no Gate change; engineering pass is
NOT Owner product acceptance.

1. R14 is authorized with EXACTLY the following four subjects, each
   used EXACTLY once, in this order (no combining, no reordering, no
   duplicates, NO additional commit; any real-execution tool defect
   returns to the Owner for fresh authorization):
   `chore: authorize LOCAL-P1-UX-PARITY-01-R14 remediation`;
   `chore: mechanize LOCAL-P1-UX-PARITY-01-R14 evidence receipts`;
   `docs: correct LOCAL-P1-UX-PARITY-01-R14 evidence claims`;
   `chore: finalize LOCAL-P1-UX-PARITY-01-R14 evidence candidate`.
   TRUE pre-registration: these entries are allowlisted in THIS
   governance commit (OWNER_DECISIONS.md and
   tools/governance/check_boundaries.py) BEFORE any subject is used.
   Allocation: subject 1 carries the OD record, the PROGRAM_STATE
   correction, and the allowlist pre-add (docs + governance tooling
   allowlist only); subject 2 carries the governance tooling
   (tools/governance/run_evidence_r14.py, the check_evidence.py
   flagged-mode extension) AND its rule tests ATOMICALLY (the R13
   allocation pattern that keeps every commit green); subject 3
   carries docs only; subject 4 carries the finalize record only.
   NO subject carries product code.
2. R14 evidence (clause A): a brand-new evidence directory executed
   by run_evidence_r14.py containing: the R11 red raw logs (EXACTLY
   12 failed / 2 passed, exit 1, on a detached 35e257e worktree with
   the candidate's committed copy of the R12 test file); the
   candidate green raw logs (EXACTLY 14 passed, exit 0); full pytest;
   vitest Files+Tests raw lines; typecheck; build; the PID-BOUND
   server lifecycle (defect A); the flagged validator positive run
   and the existing negatives (R12-flagged and R11-unflagged); the
   final clean tree; and the accurate commit list in RUN_RECORD.
3. Two consecutive from-zero executions of the canonical runner are
   REQUIRED for the convergence claim; each success persists its
   immutable receipt under receipts/ (defect D), and the delivery
   report cites BOTH receipts.
4. DISCLOSURE: a passing engineering run is NOT Owner product
   acceptance; all Owner-pending items carry forward unchanged.

## OD-P1-UX-01-R14 amendment — one-time 5th commit (2026-11-27)

The Owner APPROVED a one-time 5th R14 commit, subject dictated
VERBATIM:
`fix: scope LOCAL-P1-UX-PARITY-01-R14 receipt verification to current run`

Scope: governance tools, rule tests, and governance/evidence docs
ONLY — no product code. NON-PRECEDENT; its allowlist entry lands IN
this same commit (landing-time allowlisting, the disclosed pattern).

THE R14 FAILURE FACTS, recorded durably here (not only in chat or
ignored evidence):

1. The R14 candidate d098cc0's first canonical-runner execution
   (server PID 63064) PASSED completely — battery, red 12 failed /
   2 passed exit 1, green 14 passed, 349 pytest, 101 tests / 10
   files, QA 52/52, PID-bound lifecycle wait 143 — and persisted
   receipts/run-20261127T063831Z-63064.json.
2. The SECOND from-zero execution honestly FAILED at the flagged
   battery step: the preserved pre-repair receipt's artifact_sha256
   no longer matched the regenerated artifacts (e.g. RUN_RECORD.md
   recorded e26de81f…, actual 72aeb3f4…). Root cause: my validator
   design applied FULL disk-hash verification to EVERY receipt,
   which structurally conflicts with preserving receipts across
   from-zero re-runs — the exact conflict, nothing massaged.
3. While that second execution was interrupted, its partially
   regenerated RUN_RECORD.md claimed flagged/final PASS rows that
   the actual logs contradicted (flagged exit 1, final never run).
   Those artifacts are NOT evidence of a successful candidate run;
   they were regenerated by the repaired flow afterwards and the
   inconsistency fact is recorded here.
4. Therefore NO from-zero convergence was claimed for candidate
   d098cc0, and none may be inferred.

DESIGN RATIFIED BY THIS AUTHORIZATION (OD-P1-UX-01-R14 clause 3/4 as
amended):

- Receipts are SCOPED BY CANDIDATE. The d098cc0 receipt is preserved
  UNTOUCHED as superseded/pre-repair history; it is never counted
  toward any newer candidate's convergence proof.
- An atomic `receipts/CURRENT` pointer (plain file, no .json
  extension, os.replace rename) names the CURRENT run's receipt.
- Validator layering: EVERY receipt gets internal-integrity checks
  (schema keys, 40-hex candidate field, filename↔started/PID
  consistency, ended>=started and strictly-increasing started_utc
  across receipts, numeric exit-code field, non-empty steps and
  validators, 64-hex artifact-hash FORMAT); ONLY the CURRENT-pointed
  receipt gets item-by-item disk-hash verification.
- NEW `--authoritative-convergence` mode (implies
  --require-red-green): requires the CURRENT pointer, full disk-hash
  of the CURRENT receipt (candidate == this run's candidate, exit
  code 0), and AT LEAST TWO successful receipts for the CURRENT
  candidate with mutually distinct server_pid and started_utc; an
  empty receipts directory cannot pass it.
- TWO-PHASE PROOF: the receipt records exit_code_at_receipt_write
  (never an unconditional total-exit-0 claim); after the
  authoritative validator passes with exit 0, the runner writes an
  immutable attestation (receipt filename + receipt file SHA-256 +
  final exit 0) binding the two; the validator verifies every
  attestation's binding against disk.
- STRUCTURAL NOTE, disclosed: on the FIRST execution of a NEW
  candidate the ≥2-same-candidate requirement cannot mathematically
  pass; the first post-repair run is an expected structural primer
  (it writes its receipt, its authoritative step fails with exactly
  the convergence reason, and NO attestation is written for it). The
  TWO CONSECUTIVE SUCCESSFUL RUNS cited for convergence are the
  second and third post-repair executions. Receipts counted toward
  convergence are internal-valid, current-candidate, exit-code-0
  receipts (the primer's receipt qualifies by these recorded facts;
  its lack of an attestation is visible and disclosed).
- If this 5th commit's real execution exposes ANOTHER tool defect,
  ZCode must STOP and request fresh Owner authorization — no 6th
  commit.

## OD-P1-PACKAGING-01 — release packaging round (2026-11-27)

Owner directed a SECOND installation form for the product: a
dependency-free standalone macOS app built by a packaging script
(`build.command`), for non-technical users to download and
double-click, while developers keep the clone-and-run form.

BOUNDARY DECISIONS (Owner-selected via live options):

1. GITHUB RELEASE SCOPE: this round produces LOCAL artifacts ONLY —
   the .app bundle, DMG, SHA256SUMS, a RELEASE_NOTES draft, and an
   upload-ready kit (exact `gh` commands written next to the
   artifacts). Creating a git remote, pushing, tagging, or
   publishing a GitHub Release is EXPLICITLY OUT OF SCOPE and
   remains unauthorized — it requires a separate future decision
   AND a governance validator change (the empty-remote rule).
2. The packaging build performs ZERO provider calls (real or fake);
   the launch smoke exercises lifecycle only (start → health →
   SIGTERM, with careful live-process verification per the S7
   lesson).

TECHNICAL BASIS (existing assets, no new dependencies):

- P0-B packaging legacy: packaging/build.py (arm64 fail-closed
  PyInstaller onedir pipeline with SHA256SUMS + SBOM),
  packaging/neral.spec (web dist as datas + version marker),
  packaging/neral_entry.py, and the web_surface frozen branch
  (sys.frozen → _MEIPASS/web) are all in place.
- S6 onboarding: the bare `neral` entry auto-opens the loopback
  setup page and hands off to the foreground Core — the .app's
  double-click entry reuses it verbatim (the browser opening IS the
  user feedback; no TTY input anywhere on this path).
- The Owner-dictated script name `build.command` lands at the repo
  ROOT (Finder-double-clickable; repo root derived from the script
  location).

SUBJECTS: this round is authorized with EXACTLY the following six
subjects, each used EXACTLY once, in this order (TRUE
pre-registration — allowlisted in THIS governance commit BEFORE any
use; no combining, no reordering, no duplicates, NO additional
commit; any real-execution tool defect returns to the Owner for
fresh authorization):

1. `chore: authorize LOCAL-P1-PACKAGING-01 packaging scope`
   (this OD record + the allowlist pre-add; docs + governance only)
2. `feat: bundle LOCAL-P1-PACKAGING-01 frozen resources`
   (the ONLY production-code subject: additive app-version resolver
   + `app_version` key in the status envelope — additive only,
   source-run behavior otherwise unchanged; frozen branches for
   web dist and --version already exist from P0-B)
3. `feat: add LOCAL-P1-PACKAGING-01 release build script`
   (root build.command + the .app assembly: Info.plist, launcher
   shim, ad-hoc codesign, DMG, SHA256SUMS, RELEASE_NOTES draft,
   upload-ready kit — packaging assets, not product code)
4. `test: prove LOCAL-P1-PACKAGING-01 artifact integrity`
   (tests only: spec/datas consistency, artifact layout when built
   (skip-if-absent), version resolution unit tests)
5. `docs: document LOCAL-P1-PACKAGING-01 two-form installation`
   (docs only)
6. `chore: finalize LOCAL-P1-PACKAGING-01 packaging candidate`
   (PROGRAM_STATE record; the candidate — the artifact build
   evidence is generated AFTER it, no commit after evidence)

Standing boundaries: append-only; fake providers only in any test;
no real Provider/Ollama calls or cost; no external system tests; no
packages/product-ui modification; no push/tag/release/deploy/remote
(release publishing is out of scope per decision 1); no Gate change;
an engineering pass is NOT Owner product acceptance.

## OD-P1-REMOTE-01 — remote mount and release authorization (2026-11-28)

The Owner CREATED the GitHub repository themselves and authorized
mounting it and publishing the packaged release:

- Repository: `git@github.com:skago/neral-local.git`
  (https://github.com/skago/neral-local), created by the Owner,
  found PUBLIC and empty at authorization time (2026-11-28).

OWNER DECISIONS recorded durably:

1. PUSH SCOPE: exactly TWO branches — `poc/cap-capacity` (the full
   246-commit working history ending at the LOCAL-P1-PACKAGING-01
   candidate) and `main` (the repository's first commit, an ancestor
   of the working branch, pushed as-is without fast-forwarding).
   All other poc/* phase branches remain LOCAL and are not pushed.
2. DEFAULT BRANCH: `poc/cap-capacity`.
3. RELEASE: ONE draft release `v0.2.0-p1` bound to the
   LOCAL-P1-PACKAGING-01 candidate `18922573a1c7ce16a836eb44420e42e777499b3c`
   (the SHA the release artifacts were actually built at), with the
   upload-ready kit assets: the .dmg, the .app.zip, and SHA256SUMS,
   notes from RELEASE_NOTES.md. Draft — the Owner flips it to
   published when they choose.
4. NO force-push, NO tags other than the release's own `v0.2.0-p1`
   tag, NO other releases, NO remote changes beyond `origin`.

DISCLOSED CONSEQUENCES (accepted by these decisions):

- PUBLIC visibility exposes the ENTIRE 246-commit history —
  governance narratives, local absolute paths
  (/Users/user/www.github.com/neral-local), and the commit author
  email (king.skago@gmail.com). docs/evidence/, dist/, and build/
  are gitignored and are NOT pushed.
- Pushing triggers the committed .github/workflows/ci.yml
  ("PROVISIONAL / NOT_RUN" skeleton, macos-15) on GitHub Actions for
  both pushed branches. Any CI result is NOT part of this round's
  evidence and does NOT change any Gate, status, or acceptance.
- make check would FAIL on an unexpected remote under the old
  empty-remote rule; subject 1 replaces it with an EXACT origin
  allowlist (the Owner-created URL, verbatim, is the only permitted
  remote; zero remotes stays valid so the pre-mount state keeps
  validating).

SUBJECTS: this round is authorized with EXACTLY the following two
subjects, each used EXACTLY once, in this order (TRUE
pre-registration — allowlisted in THIS governance commit BEFORE any
use; NO additional commit):

1. `chore: authorize LOCAL-P1-REMOTE-01 remote mount and release`
   (this OD record + the allowlist pre-add + the
   validate_structure.py origin-exact-allowlist change)
2. `chore: mount LOCAL-P1-REMOTE-01 origin and record program state`
   (git remote add origin FIRST — the state lines flip only when the
   remote actually exists; PROGRAM_STATE table + status lines; the
   candidate)

Post-candidate actions carry NO commits: the pushes, the default
branch setting, and the draft release. Standing boundaries: no
force-push; no extra tags/releases; no CI-workflow edits; an
engineering pass is NOT Owner product acceptance.

OD-P1-REMOTE-01 AMENDMENT — push extension + CI origin-form fix
(2026-11-28, live chat, Owner-authorized):

1. PUSH EXTENSION: the Owner authorized pushing the TWELVE commits
   that landed after this round's candidate (`bab9716`..`37207ea` —
   the LOCAL-P1-KEYSET-01 and LOCAL-P1-KEYSTORE-01 rounds) as a
   normal fast-forward on `poc/cap-capacity`; no force-push, no new
   tags/releases, no remote changes. This extends push-scope item 1,
   which originally ended at the LOCAL-P1-PACKAGING-01 candidate.
2. CI ORIGIN-FORM FIX: the authorized push triggered the provisional
   ci.yml; run 46124909651 FAILED in 20s — actions/checkout@v4 sets
   origin to `https://github.com/skago/neral-local` (HTTPS, no .git
   suffix), which the SSH-literal origin allowlist rejected. The
   Owner authorized the ONE-commit fix proposed live:
   validate_structure.py accepts EXACTLY TWO forms of the SAME
   repository identity (the SSH literal + the checkout HTTPS form);
   zero remotes stays valid; any other remote name or URL still
   fails. The fix commit carries its own allowlist entry (landing-
   time allowlisting — NON-PRECEDENT, the disclosed R14 5th-commit
   pattern) and also corrects the stale "no remote" PASS wording in
   the same validator seam (disclosed). CI results remain NOT part
   of any round's evidence and do NOT change any Gate, status, or
   acceptance.
3. RELEASE PUBLISHED (post-candidate, commit-free): following the
   Owner's live directive ("哪些你能操作，请直接操作"), ZCode
   executed the draft flip at 2026-11-28T14:29:35Z — v0.2.0-p1 is
   PUBLISHED, the tag v0.2.0-p1 was created at exactly the packaging
   candidate 1892257 (verified via ls-remote), and the three kit
   assets are intact. The Owner then authorized ONE governance
   truth-sync commit (landing-time allowlist entry, NON-PRECEDENT)
   to sync the PROGRAM_STATE release line; no other content is
   authorized in that commit.

## OD-P1-KEYSET-01 — in-app provider key setup (2026-11-28)

Owner directive (live chat, 2026-11-28): API key configuration must be
doable entirely inside the product; the current flow is too complex,
and the recurring macOS Keychain authorization prompt (ad-hoc-signed
rebuilds losing item access trust) must stop. ZCode diagnosis: the
ONLY product surfaces that could store a key were the loopback
onboarding page (first-run only) and the interactive `neral config`
CLI; the main-app Settings page was read-only; and key PRESENCE was
verified by DECRYPTING the Keychain item on every Settings/doctor
load — which is what pops the authorization dialog — and doctor
hard-failed (HTTP 500 on /api/local/settings) when the item became
inaccessible after a rebuild.

SCOPE (this round): (1) `keychain.has_key` — attribute-only presence
query that never decrypts and therefore never prompts; (2) `set_key`
recovery — when SecItemUpdate cannot touch a duplicate item, delete
and re-create it under the current binary's access identity so an
in-product re-save always restores silent access; (3) `read_provider`
graceful degradation — keychain errors degrade to
key_present=false with a stable `key_error` code; the read path never
raises, so Settings/doctor/onboarding render an actionable state
instead of a 500; (4) `POST /api/local/provider` — in-product
configuration endpoint under the existing C mutation guard
(session+CSRF+Origin+Sec-Fetch-Site+JSON); the key crosses ONCE and is
stored straight to the Keychain (never echoed, logged, or persisted;
omitted once a key is present, which updates endpoint/model only);
(5) Settings provider form (endpoint/model/API key) with i18n
en/zh-CN/zh-TW and an actionable missing-key state; (6) doctor and
analyze messaging point at the in-product form; an unreadable key
surfaces as typed `provider.key_unreadable` (fail-closed BEFORE
billing).

BOUNDARIES (unchanged): the key lives ONLY in the macOS Keychain
(LOCAL-P0-B §5.4) — no files, env, argv, or logs; zero provider
calls; no real-provider acceptance; no Gate/release/status change;
`neral config` and the onboarding page stay for first-run and
advanced/scripted use. An engineering pass is NOT product acceptance.
Stable signing for the packaged app (which would eliminate per-
rebuild key re-saves entirely) remains a PACKAGING polish item that
needs a separate Owner decision.

SUBJECTS: this round is authorized with EXACTLY the following six
subjects, each used EXACTLY once, in this order (TRUE
pre-registration — allowlisted in THIS governance commit BEFORE any
use):

1. `chore: authorize LOCAL-P1-KEYSET-01 in-app provider key setup`
2. `feat: add LOCAL-P1-KEYSET-01 keychain presence and recovery`
3. `feat: add LOCAL-P1-KEYSET-01 settings provider endpoint`
4. `feat: add LOCAL-P1-KEYSET-01 settings provider UI`
5. `test: prove LOCAL-P1-KEYSET-01 key setup semantics`
6. `chore: finalize LOCAL-P1-KEYSET-01 key setup status`

The evidence run under docs/evidence/runs/ binds the finalize commit
(the candidate); this record does not self-reference SHAs.

## OD-P1-KEYSTORE-01 — provider key moves from the Keychain to a local key file (2026-11-28)

Owner directives (live chat, 2026-11-28, quoted): (1) "我们是 local
应用，api key 存在 setting 里即可，不需要单独放到钥匙串，这样把事情
搞复杂了"; (2) stable signing preferred because they rebuild often
("我会经常打包的，这个我建议固定，而且我认为，大部分 app 应该也是固
定的吧？"). ZCode confirmed (2)'s premise dissolves under (1): with the
key out of the Keychain, rebuilds no longer interact with the key at
all, so stable signing is NOT implemented this round — it stays an
optional future packaging round (needs an Owner-created self-signed
code-signing certificate; most apps are stably signed because they use
a developer certificate). The Owner acknowledged the tradeoff
disclosure below before this round landed.

DECISION: the provider API key is stored in a dedicated LOCAL KEY FILE
`provider.key` (mode 0600) under the runtime root, next to
provider.json. This SUPERSEDES the LOCAL-P0-B §5.4 storage design
("key lives ONLY in the macOS Keychain") for the storage layer. The
macOS Keychain SEAM (apps/core/neral_core/keychain.py) remains for:
the init-time availability probe (unchanged behavior) and a best-effort
cleanup of the legacy `provider-<vault_id>` item whenever a key is
saved. LOCAL-P1-KEYSET-01's in-product Settings form, guarded
POST /api/local/provider endpoint, has_key no-prompt presence probe,
and set_key recovery are RETAINED (the form now backs onto the key
file; the Keychain-specific recovery is dormant module capability
exercised by module tests and the probe).

DISCLOSED TRADEOFF (accepted by the Owner): a 0600 file is readable by
other software running as the SAME macOS user without a system
authorization prompt — weaker isolation than the Keychain against
same-user malware, and the standard pattern for local developer tools
(gh, aws, and similar CLIs store tokens in protected files). The
product guarantees are unchanged elsewhere: the key never enters argv,
env, logs, the Vault, backups, exports, or any API response; presence
metadata only crosses the API boundary.

SUBJECTS: this round is authorized with EXACTLY the following six
subjects, each used EXACTLY once, in this order (TRUE
pre-registration — allowlisted in THIS governance commit BEFORE any
use):

1. `chore: authorize LOCAL-P1-KEYSTORE-01 config-file key storage`
2. `feat: add LOCAL-P1-KEYSTORE-01 config-file provider key storage`
3. `feat: add LOCAL-P1-KEYSTORE-01 key storage UI and CLI copy`
4. `docs: update LOCAL-P1-KEYSTORE-01 storage documentation`
5. `test: prove LOCAL-P1-KEYSTORE-01 storage semantics`
6. `chore: finalize LOCAL-P1-KEYSTORE-01 key storage status`

The evidence run under docs/evidence/runs/ binds the finalize commit
(the candidate); this record does not self-reference SHAs.
