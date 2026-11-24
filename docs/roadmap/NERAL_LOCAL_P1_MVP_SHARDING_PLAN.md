# Neral Local `LOCAL-P1-MVP` Sharding Plan

| Item | Value |
|---|---|
| Task ID | `LOCAL-P1-MVP` |
| Status | `READY FOR IMPLEMENTATION` |
| Line | Local self-use (OD-P1-LOCAL-01) |
| Scope | OD-5: Home / Decision / Outcome / Settings |
| Predecessor gates | G-D / G-E / G-A / G-C / G-CAP / G-X PASS; G-B deferred → LOCAL-RC-01 |
| Phase 0 | `NOT_PASSED` (G-B deferrals outstanding; disclosed deviation, OD-P1-LOCAL-01) |
| Phase 1 | `IMPLEMENTING` |
| MVP Gate | `NOT_PASSED` |

## 1. Objective

Turn the Phase 0 PoC (a demo-mode web surface over the D vault / E runtime /
C security / B packaging / BYOK stack) into the real MVP: Home, Decision,
Outcome, Settings — with the Decision workflow driven by the Owner's real
BYOK provider instead of scripted/demo analysis.

## 2. Entry conditions

1. G-D / G-E / G-A / G-C / G-CAP / G-X: PASS (recorded). G-B's four deferred
   groups (signing PR-1, clean-Mac PR-5, CI PR-3, formula style B-25) remain
   deferred to `LOCAL-RC-01` release-hardware re-verification.
2. `OD-P1-LOCAL-01` (OWNER_DECISIONS.md): proceed to Phase 1 under the local
   self-use line; Phase 0 stays NOT_PASSED as a disclosed deviation.
3. 8 `promotion-manifest.json` artifacts present (G-X); the 21 deferred
   Cloud-surface files in `packages/product-ui` are neutralized provenance
   only and are NOT promoted (rewrite/drop before any of their surfaces is
   used).
4. BYOK provider available: `neral config` with the Owner's DeepSeek
   OpenAI-compatible key (service `com.neral.local`; never argv/env/files/logs).

## 3. Scope

In scope (OD-5):

- Home: list / create Decisions over the local API (persisted in the D vault).
- Decision: submit → provider analysis (real BYOK) → decide → outcome →
  review, over the local API.
- Outcome: record and review outcomes (real provider where required).
- Settings: vault location, provider configuration (`neral config` / Keychain),
  `neral doctor`.

Out of scope (disclosed, not implemented here):

- History full surface, Feedback tickets, Pattern/Meaning second stage —
  `EXCLUDE` per the Phase 0 component table (Phase 2).
- Signing / notarization / Gatekeeper, clean-Mac protocol, CI, formula
  style/audit — deferred to `LOCAL-RC-01`.
- `stop`, `upgrade`, `restore`, `reindex`, `config model`, `start --daemon` —
  not in MVP (per the MVP CLI contract §5.3).

## 4. Slices (分片)

Each slice is implemented and independently reviewed before the next begins.

- **S1 — Contract & state** (this commit): plan authored; PROGRAM_STATE
  records the local self-use line into Phase 1 and the Phase 0 deviation.
- **S2 — Real provider pipeline**: wire the production provider adapter
  (`providers/openai_compat.py`) into the Decision workflow (submit →
  analyze → decide → outcome → review), replacing the scripted/demo analysis.
  Budgeted, cancellable, no silent fallback; key only via Keychain; zero-leak
  contract (B-27/B-33) unchanged.
- **S3 — Real Home + Decision workspace**: Home (list/create) and Decision
  workspace serve the real provider-backed flow over the local API; demo-mode
  surfaces remain POC/test-only and never enter the production path.
- **S4 — Settings + Outcome/history (MVP subset)**: real Settings (vault,
  provider, doctor) and the MVP Outcome/history subset; the deferred
  Cloud-surface Settings/Feedback must NOT be used (rewrite/drop first).
- **S5 — Milestone gate**: MVP milestone review (per-slice reviews + the
  MVP Gate); no release claim.
- **S6 — Visual onboarding** (OD-P1-LOCAL-02): a loopback web onboarding flow
  for init / config / start — single entry point → browser → init (Vault dir)
  → config (provider, key → Keychain) → main app. Key entry loopback-only +
  CSRF/Host/Origin-guarded, never logged/echoed.
- **S7 — Menu-bar launcher** (OD-P1-LOCAL-03): a Swift `.app` (swiftc-built)
  menu-bar icon that launches the no-subcommand `neral` onboarding/start,
  opens the Core page, and stops the Core. No new Python dependency.

## 5. Exit conditions

- S2..S4 implemented and exercised; the Decision workflow produces a real
  provider-backed analysis, decision, outcome, and review end-to-end.
- Settings shows real vault/provider state; `neral doctor` PASS.
- Key/nonce zero-leak holds through every new path (B-27/B-33 discipline).
- MVP Gate evidence bound to a candidate; fail-closed validator PASS.

## 6. Git / commit budget

- Continue on `poc/cap-capacity` (or a dedicated Phase 1 branch if Owner
  directs); append-only; never amend/rebase/reset/delete; no public
  remote/push/release.
- Every new commit subject is added to
  `tools/governance/check_boundaries.py` allowlist in the same commit.

## 7. Stop conditions

Stop and report, without faking evidence or weakening boundaries: a real
provider call cannot be made budgeted/cancellable/zero-leak; a key/nonce leaks
into a new path; a Cloud-surface file is wired back into the production path;
a DB/Redis/Docker/Node runtime is introduced.

## 8. Completion boundary

The MVP Gate PASS is not Phase 0 PASS (G-B deferred), not Owner product
acceptance, and not release authorization. G-B and the deferred items remain
for `LOCAL-RC-01`.
