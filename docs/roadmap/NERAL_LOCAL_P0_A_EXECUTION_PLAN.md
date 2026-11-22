# Neral Local `LOCAL-P0-A` Execution Plan

This is the single authoritative execution plan for PoC A (Static Local Web).
Any agent can execute against this file alone. The task contract that defines
the checks remains `NERAL_LOCAL_P0_A_ZCODE_TASK_PACKET.md`; this plan adds the
execution order, technical approach, commit policy, and acceptance gates.

## 1. Objective

Ship a production-shaped Static Local Web PoC that reuses the real PCOS
`HomePage` / `DecisionWorkspace`, serves it from the reviewed E Core over a
Starlette/uvicorn same-origin surface, and produces evidence for 24 REQUIRED
checks (A-01..A-14, A-15a..h, A-17, A-18) plus A-16 (EXCEPTION_ELIGIBLE).

Deliverable end state:

```text
LOCAL-P0-A RESULT REVIEW PASS
```

Explicitly not delivered:

```text
G-A PASS, Phase 0 PASS, Owner product acceptance, release,
public remote, push, or A/C/B/CAP/X start.
```

## 2. Authority and fixed inputs

| Input | Value |
|---|---|
| Repository | `/Users/user/www.github.com/neral-local` |
| Branch | `poc/a-static-ui` |
| Base | `8f63c0595ce0be7d42875c8c176c1c7f8b2f7cca` |
| Current HEAD at plan update | `8eb47db6a326731584ec4a9d968002b6bea4d03c` |
| E candidate | `da7846696b9d9b4d875279240bbd39217081b06b` |
| E evidence run | `20261122T015943Z` |
| E manifest SHA-256 | `4d554c90647567ca6d3064cf45ebeed3525cb98bd25af7b6c0c5a78cab2b7007` |
| E index SHA-256 | `05dfed1d56d7ec63468aa91e3aec82214a649839c06bf63c904f39c8504339ca` |
| E disposition SHA-256 | `502d22596f80f29fac4cc1ea7048094af5f40cff9e4545c524c4a12f2df5ffbd` |
| Cloud source commit | `a710122a2ca8e75c4d1f22e8e9176b7f182785cd` |

Program state snapshot:

```text
G-E: GATE_PASS — CODEX ENGINEERING GATE
Phase 0: NOT_PASSED
LOCAL-P0-A: IMPLEMENTING
LOCAL-P0-C/B/CAP/X: NOT_STARTED
```

## 3. Current state

Done and retained:

- 22 append-only A commits since base (see §4 budget note);
- Vite + React 19 SPA build;
- Starlette/uvicorn same-origin static/API surface in the E Core process;
- real PCOS source extracted byte-identical to `packages/product-ui`;
- real `HomePage` / `DecisionWorkspace` wired into Vite;
- next-intl-compatible shim (`useTranslations`, `t`, `t.has`, `useLocale`);
- `next/navigation`, `next/dynamic`, `next/link`, `@web-analytics`,
  `@web-ui/branding` shims;
- POC fixture endpoints for threads/resume/analysis/decision/outcome/review;
- static i18n scan over the extracted DecisionWorkspace:
  302 literal calls, 254 unique keys, 0 missing literal keys, and
  879 keys in each of en / zh-CN / zh-TW.

Milestone state at this plan update:

- M2 real Decision/Outcome/Review journey: DONE (browser acceptance passed);
- POC fixture boundary: DONE — fixture moved to `poc/phase0/A-web/fixture.py`
  and loaded only via `NERAL_A_FIXTURE_PATH`; production Core defaults to
  NullFixture;
- M3 A-15a..h: DONE (static + runtime evidence; A-15b is prefix-level);
- M4 A-13/A-14: DONE (three locales, two viewports, light/dark, deep-link
  refresh, invalid-id not-found, zero console/page errors);
- M4 A-16: candidate screenshots generated (24 images, 3 locales x 2
  viewports x 2 themes x 2 views); **WAIVED by Owner (visual differences
  only)** — no baseline comparison is claimed;
- M5 A-17/A-18 local harness proof: DONE (thin harness; no Node/DB in harness
  tree; unrelated global listeners disclosed);
- M5 clean-Mac PR-5: **waived by Owner**; A-17/A-18 rely on the local
  thin-harness proof only, with global unrelated listeners disclosed; no
  clean-Mac claim;
- M6 evidence validator + builder: DONE (fail-closed self-tests);
- M6 final evidence: pending full A-01..A-18 assembly/validation with the
  Owner waivers recorded;
- M7 result review: NOT_STARTED.

## 4. Commit policy and budget

Append-only. Never amend, rebase, reset, force-push, or delete the 22 retained
commits. Never rewrite history.

Budget status:

```text
A packet allowed: 16 planned commits
Current branch:   22 commits
Overrun:          6 commits
```

The 22 commits are retained as candidate history. The overrun is disclosed and
must be ratified by the Owner before the M6 evidence freeze. Until ratification,
no additional commit is added except the agreed milestone commits below.

Going forward, commit only at milestone boundaries:

```text
M2 completion commit
M3 completion commit
M4 completion commit
M5 completion commit
M6 evidence commit
```

Corrective budget after the first DeepSeek result review: at most 3.

A milestone commit is allowed only when all three hold:

1. the milestone's end conditions are met;
2. `make check` and the milestone-specific tests pass;
3. code, tests, and required docs are included together.

No commit for a single field, route, bug fix, WIP checkpoint, or duplicate
subject.

## 5. Milestones

### M0 — E gate (DONE)

Start: E evidence `20261122T015943Z` PASS.
Execute: E candidate binding, governance review, G-E engineering gate.
End: `G-E: GATE_PASS`. This is not Phase 0 or Owner acceptance.

### M1 — Buildable shell (DONE)

Start: branch created from base.
Execute: Vite React SPA, Starlette static/API surface, route matrix, i18n
catalog extraction.
End: `npm ci` + `vite build` pass; `make check` passes.

### M2 — Real journey

Start: real HomePage/DecisionWorkspace are integrated (current).

Technical approach:

- drive the real HomePage → create → submit → analysis → DecisionWorkspace
  flow over the POC fixture;
- keep the fixture response shapes consistent with the extracted
  `threadService` (direct `ThreadView`, `ResumeState`, `outcome.review`
  projection with `verified`/`differed`/`new_*` arrays);
- keep `phase = decided` after Outcome/Review so the workspace renders the
  ended state.

Execute:

1. verify `final_decision` and `decision_note` render instead of the not-found
   fallback;
2. verify Review transition renders the persisted review (no blank page, no
   READ READY regression);
3. run the full journey with zero console error and zero unexpected 4xx;
4. verify direct `/workspace/<id>` deep-link refresh and invalid-id not-found.

End / acceptance:

```text
Home → Decision → Analysis → Decision → Outcome → Review reproducible;
deep-link refresh preserves state; invalid id shows Local not-found;
0 console error; 0 unexpected 4xx.
```

Artifacts: browser trace/screenshot of the completed journey.

### M3 — A-15 i18n contract

Start: M2 end conditions met.

Technical approach:

- static scan over extracted DecisionWorkspace for literal and dynamic `t`
  calls;
- use the runtime `window.__NERAL_A_I18N__` diagnostics for missing keys and
  params during the real journey;
- use the read-only `translate` / `has` test surface for fallback and
  namespace checks;
- fail unsupported APIs explicitly.

Execute:

- A-15a literal keys resolve in all catalogs (DONE, retain evidence);
- A-15b dynamic keys: `phase`, `element`, `evolutionChange`, `sectionKind`,
  `evolutionValue`, `quotaExhausted` and any other dynamic enum values resolve;
- A-15c every `{param}` message receives all params at every callsite; missing
  params recorded, never thrown;
- A-15d missing key returns full key path, `t.has` returns false without a
  missing log;
- A-15e namespace/global equivalence, no double prefix;
- A-15f three-locale key and placeholder parity (DONE, retain evidence);
- A-15g runtime journey reports 0 missing keys and 0 missing params;
- A-15h `t.rich`, `useFormatter`, `useMessages` fail when invoked and are never
  silently implemented.

End / acceptance:

```text
A-15a..h machine evidence complete; 0 missing keys; 0 missing params.
```

Artifacts: `i18n-shim-report.json`, `i18n-runtime-capture.json`, static scan
output, negative-API check output.

### M4 — Playwright and visual

Start: M2 and M3 end conditions met.

Technical approach:

- Playwright (chromium from the existing toolchain) against the packaged
  static surface served by the E Core;
- independent visual baseline (Cloud fixed commit or archived approved
  design baseline), never the Local screenshot as its own baseline.

Execute:

- A-13 full journey at 390x844 and 1440x900;
- themes light / dark / system;
- locales en / zh-CN / zh-TW;
- refresh, back/forward, offline/degraded, invalid workspace;
- zero console error, uncaught exception, missing translation, hydration
  warning;
- A-16 screenshots, pixel diff, and explanation of every difference.

End / acceptance:

```text
A-13 PASS; A-14 PASS; A-16 PASS or Owner-approved WAIVED.
```

Artifacts: Playwright reports, traces, screenshots, visual diff report.

### M5 — Runtime and clean Mac

Start: M4 end conditions met.

Technical approach:

- packaged runtime uses no Node/Next server and no DB/Redis;
- thin unsigned harness runs on the PR-5 clean arm64 Mac with no
  user-installed Node/Python;
- capture machine, architecture, OS, PATH, file hashes, process tree, ports,
  stdout/stderr, and a recording.

Execute:

- A-17 no Node process and no 3000/5173 listener;
- A-18 no DB/Redis process and no 5432/6379 listener;
- thin harness reaches at least `analysis_ready` on the clean Mac.

End / acceptance:

```text
A-17 PASS; A-18 PASS; PR-5 evidence complete.
```

PR-5 is only needed here, not earlier.

### M6 — Evidence

Start: M2-M5 complete and candidate frozen.

Technical approach:

- one fresh run id and manifest/index binding the final A candidate;
- include commands, logs, hashes, screenshots, traces, extraction manifest;
- validator computes verdict; no hand override.

Execute:

- 24 REQUIRED checks PASS;
- A-16 PASS or Owner-approved WAIVED;
- candidate SHA bound in manifest and index;
- no commit follows evidence generation.

End / acceptance:

```text
evidence validator PASS; candidate/evidence bound.
```

### M7 — Result review

Start: M6 complete.

Execute: DeepSeek independent result review; rerun build/type/unit/integration
and at least the sampled checks (A-09/A-11, A-12, A-13, one A-15x, A-17/A-18);
inspect extraction provenance and clean-Mac evidence.

End / acceptance:

```text
LOCAL-P0-A RESULT REVIEW PASS
```

This is not G-A.

## 6. Detailed check inventory

Top-level unique checks: 25 = 24 REQUIRED + A-16.

| ID | Class | Acceptance |
|---|---|---|
| A-01 | REQUIRED | `npm ci` + Vite build exit 0; index/bootstrap/assets/manifest present |
| A-02 | REQUIRED | 0 inline `<script>`; CSP-compatible dist |
| A-03 | REQUIRED | `/` 200 HTML, no-store, hashed refs |
| A-04 | REQUIRED | `/pcos` 200 HTML, no-store |
| A-05 | REQUIRED | `/workspace/<id>` 200 and real thread after SPA load |
| A-06 | REQUIRED | `/settings` 200 and Local settings content |
| A-07 | REQUIRED | hashed JS/CSS 200, immutable, correct MIME |
| A-08 | REQUIRED | missing asset 404, never index HTML |
| A-09 | REQUIRED | unknown API JSON 404, never HTML |
| A-10 | REQUIRED | exactly three SSE events; hostile Origin rejected |
| A-11 | REQUIRED | unknown non-API GET → Local 404 with HTTP 404 |
| A-12 | REQUIRED | raw/encoded/backslash/symlink traversal cannot read outside dist |
| A-13 | REQUIRED | full journey, two viewports, no console/runtime errors |
| A-14 | REQUIRED | Outcome survives deep-link refresh and shareable URL |
| A-15a | REQUIRED | literal `t`/`t.has` keys resolve in all catalogs |
| A-15b | REQUIRED | dynamic enum keys resolve |
| A-15c | REQUIRED | placeholder callsites complete; missing params reported |
| A-15d | REQUIRED | full-key fallback; `t.has=false`; no false missing log |
| A-15e | REQUIRED | namespace/global equivalence; no double prefix |
| A-15f | REQUIRED | three-locale key and placeholder parity |
| A-15g | REQUIRED | runtime journey has 0 missing key/param |
| A-15h | REQUIRED | unsupported API introduction fails validation |
| A-16 | EXCEPTION_ELIGIBLE | screenshots have no functional defect; visual diff explained |
| A-17 | REQUIRED | no Node process or 3000/5173 listener |
| A-18 | REQUIRED | no DB/Redis process or 5432/6379 listener |

A-15 is a derived aggregate and is not counted as a top-level check.

## 7. Cross-cutting invariants

- E candidate and evidence are immutable; A only extends the ASGI surface.
- One foreground Core; no fork or bypass of E lifecycle/signals/lease.
- Cloud repo is read-only; extraction uses `git show a710122:<path>`.
- No production import of `poc/` or test modules. The POC fixture must live
  behind a POC adapter before promotion.
- No account, billing, quota, admin, feedback, analytics, Sentry, Supabase,
  DB, Redis, Docker, worker, or service worker.
- No real LLM/provider, credential, paid request, public remote, or release.

## 8. Verification commands

```text
npm ci
npm run build --workspace @neral/local-web
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
node poc/phase0/A-web/i18n_scan.mjs
```

## 9. Stop conditions and escalation

Stop, preserve evidence, and report (no scope expansion) if:

- PR-5 is unavailable at M5;
- a product/security/data boundary, Gate, threshold, license, or Cloud
  ownership decision must change;
- a REQUIRED check is FAIL/BLOCKED/NOT_RUN at candidate freeze;
- evidence must be fabricated, overwritten, or relabeled;
- the candidate/evidence cannot be bound.

The 22/16 commit overrun must be ratified by the Owner before M6. G-A, Phase 0,
Owner product acceptance, and release are never implied by this plan.
