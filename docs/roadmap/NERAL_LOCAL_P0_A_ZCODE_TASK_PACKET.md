# Neral Local `LOCAL-P0-A` ZCode Task Packet

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-A` |
| Status | `PROPOSED — CONTRACT PREFLIGHT PASS — EXECUTION ALLOWED; PR-5 FINAL GATE` |
| Design / Gate controller | Codex |
| Implementation role | ZCode only, after preflight PASS and entry conditions |
| Independent reviewer | DeepSeek |
| Repository | `/Users/user/www.github.com/neral-local` |
| Current branch | `poc/e-runtime` |
| A branch to create | `poc/a-static-ui` |
| Reviewed governance base | `8f63c0595ce0be7d42875c8c176c1c7f8b2f7cca` |
| Fixed E engineering candidate | `da7846696b9d9b4d875279240bbd39217081b06b` |
| E evidence run | `docs/evidence/phase0/E-runtime/20261122T015943Z/` |
| E manifest SHA-256 | `4d554c90647567ca6d3064cf45ebeed3525cb98bd25af7b6c0c5a78cab2b7007` |
| E evidence-index SHA-256 | `05dfed1d56d7ec63468aa91e3aec82214a649839c06bf63c904f39c8504339ca` |
| E disposition SHA-256 | `502d22596f80f29fac4cc1ea7048094af5f40cff9e4545c524c4a12f2df5ffbd` |
| Cloud read-only source | `/Users/user/www.github.com/web-saas-template` at `a710122a2ca8e75c4d1f22e8e9176b7f182785cd` |
| Planned commit budget | At most 16 append-only commits, by work surface (Owner-approved extension) |
| Review corrective budget | At most 5 append-only commits after the first DeepSeek result review |

This is one large Static Local Web PoC. It covers all of A. It is not a set of
microtasks and does not authorize C, B, CAP, X, Phase 1, public release, or a
real provider call.

## 1. Authority and fixed inputs

| Input | SHA-256 / identity |
|---|---|
| Phase 0 plan | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |
| Program governance | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| E task packet | `13435a33662bc832381b235368f8aa3c9e0baab146ea3946d4d2b645a4ef7597` |
| PROGRAM_STATE at packet authoring | `2b9aba819aa7e842beebf954f51a0f75deaa9b0ee53d47a49570c8e358f03a0d` |
| OWNER_DECISIONS | `6821456ee0db40251eed55cba8677cecd4a3c3e91f5a354d4b4cde2b0ef4e59b` |
| Cloud source commit | `a710122a2ca8e75c4d1f22e8e9176b7f182785cd` |
| E engineering candidate | `da7846696b9d9b4d875279240bbd39217081b06b` |
| E final governance review commit | `41fcdd12c71b052bea8d280ded1994dd9bbe34d1` |

Codex has independently validated the E run, 24 REQUIRED checks, 119 mandatory
subcases, candidate binding, repository gates, Cloud zero modification, and
DeepSeek final governance review. The resulting statement is:

```text
LOCAL-P0-E / G-E ENGINEERING GATE PASS
```

It is not Owner product acceptance, Phase 0 PASS, or release authorization.
The E candidate and all E evidence remain immutable inputs.

## 2. Entry, exit, and stop conditions

### 2.1 Entry conditions

All must hold before ZCode implementation starts:

1. DeepSeek preflight reviews this exact packet and returns PASS.
2. Branch `poc/a-static-ui` does not already exist, or it exists only at the
   exact reviewed base with no A work. Never delete or reuse divergent work.
3. The new branch is created from
   `8f63c0595ce0be7d42875c8c176c1c7f8b2f7cca` (G-E recorded; 41fcdd is its parent).
4. E candidate and evidence hashes above still match and E validation passes.
5. Cloud HEAD is the fixed source commit, with tracked/staged diff zero.
6. Synthetic fixture content is frozen and contains no real user data.
7. No real provider, credential, paid request, public remote, or release is
   required.
8. PR-5 is **not** an implementation entry condition; it is a final Gate
   condition. A sanitized PATH on the normal development machine is not PR-5.

PR-5 is an external final-Gate resource, not an Owner product decision.
Implementation, build, functional tests, and local evidence may proceed now.
The final `G-A` decision and clean-Mac claim remain `BLOCKED_BY_PR-5` until a
clean arm64 Mac is documented and used for the thin-harness proof.

### 2.2 Exit conditions

- A-01..A-14, A-15a..A-15h, A-17, and A-18: all 24 `REQUIRED` checks PASS.
- A-15 is a derived aggregate only and is not counted as a check.
- A-16 is `EXCEPTION_ELIGIBLE`: PASS is preferred. `WAIVED` requires an
  explicit Owner visual-difference decision and cannot cover behavior,
  security, data, accessibility, route, or i18n defects.
- Four main routes plus bootstrap behave per contract.
- Real extracted PCOS Home and DecisionWorkspace components drive the selected
  journey; a rewritten lookalike does not pass.
- API fallback, caching, SSE, i18n, E2E, visual, runtime-process, and clean-Mac
  evidence are complete and reproducible.
- One fresh manifest and evidence index bind the final A candidate.
- DeepSeek independently returns `LOCAL-P0-A RESULT REVIEW PASS`.

### 2.3 Stop conditions

Stop, preserve evidence, and report without changing the contract if:

- PR-5 is unavailable **at final Gate time** (implementation may continue);
- the main DecisionWorkspace semantics require a product rewrite;
- a Gate, threshold, security/data boundary, product scope, license, or Cloud
  ownership decision would change;
- a real provider, credential, cost, Cloud write, public remote, or destructive
  Git operation becomes necessary;
- a REQUIRED check is FAIL/BLOCKED/NOT_RUN at the candidate boundary;
- source provenance or license cannot be established;
- evidence would need to be fabricated, overwritten, or relabeled.

## 3. Scope

### 3.1 Production-shaped work

- `apps/web`: Vite + React 19 SPA, router, local composition, build verification.
- `packages/product-ui`: provenance-controlled PCOS extraction and shims.
- `packages/contracts`: typed fixture/API and A evidence contracts.
- `apps/core`: Starlette static/API composition hosted by the reviewed E
  uvicorn lifecycle.
- Minimal `apps/cli` integration needed to point `neral start` at packaged web
  resources, without changing reviewed foreground/signal/lease behavior.
- Focused tests, Playwright configuration, build scripts, and exact locks.

### 3.2 POC-ONLY work

- `poc/phase0/A-web`: synthetic state machine, Next-export comparison,
  screenshot/diff harness, evidence runner, hostile-origin probe, and clean-Mac
  orchestration.
- POC fixtures may call production-shaped public interfaces. Production code
  must never import `poc/` or test modules.

### 3.3 Forbidden work

- No Cloud source edits, copied Git history, secrets, real user content, or
  private operations assets.
- No production auth, user/account, quota, billing, admin, feedback, analytics,
  Sentry, PostHog, Supabase, DB, Redis, Docker, worker, or service worker.
- No real LLM/provider or Keychain configuration.
- No C security Gate claim; A implements only the bootstrap/session seams and
  A-10 origin behavior needed by this packet.
- No B packaging/signing/notarization/Homebrew work beyond the unsigned thin
  harness required for A clean-Mac proof.
- No CAP/X/Phase 1 work.

## 4. Canonical A architecture

```text
browser
  -> same-origin uvicorn + Starlette composition in the one E Core process
       -> explicit API routes
       -> explicit /api/* JSON 404
       -> /assets StaticFiles (no symlink following, no directory listing)
       -> /bootstrap bootstrap.html
       -> four SPA routes /, /pcos, /workspace/:id, /settings
       -> HTML 404 for other GET/HEAD paths
  -> Vite-built React 19 SPA
       -> LocalSessionProvider
       -> LocalShell
       -> extracted HomePage / DecisionWorkspace / shared UI
       -> same-origin typed Local API client
       -> lightweight next-intl-compatible provider
```

Use Starlette as the direct Python web dependency, hosted by the already pinned
uvicorn process. Pin the exact supported Starlette version in `pyproject.toml`
and `uv.lock`; record compatibility with the pinned uvicorn/Python versions.
Do not add FastAPI, Flask, Django, a second server, a Node runtime server, or a
second persistent process.

The E lifecycle remains authoritative: one foreground Core, Vault-root writer
lease, signals, descriptor, control socket, barriers, and sessions. A may
extend the ASGI app surface but may not fork or bypass E lifecycle behavior.

## 5. Cloud read-only extraction and ownership

### 5.1 Source access

Read source only from the fixed Cloud commit using commands equivalent to:

```text
git -C /Users/user/www.github.com/web-saas-template show a710122:<path>
```

Do not copy from an uncommitted Cloud working file. Do not run a build in the
Cloud checkout. For the Next-export comparison, create a task-owned temporary
archive with `git archive`; never change the Cloud worktree or Git metadata.

### 5.2 Required initial inventory

Inventory every imported file and transitive dependency before extraction.
Classify each as `SHARE`, `ADAPT`, `REWRITE`, or `EXCLUDE`. At minimum cover:

- HomePage, DecisionWorkspace, ConsultativeStructure;
- AsyncState, DeleteConfirmPanel, ThemeToggle, theme utilities;
- three locale catalogs and locale selection;
- threadService, aboutMeService, analysisFormat, consumerStatus, types;
- CSS modules and required branding/UI tokens;
- shell, auth/session, demo context, API client, settings, analytics;
- all Cloud-only auth/billing/admin/demo/feedback/history/legal surfaces.

### 5.3 Extraction manifest

`packages/product-ui/extraction-manifest.json` is machine validated. Each entry
contains:

```json
{
  "source_repository": "web-saas-template",
  "source_commit": "a710122a2ca8e75c4d1f22e8e9176b7f182785cd",
  "source_path": "...",
  "source_sha256": "...",
  "target_path": "...",
  "target_sha256": "...",
  "change_kind": "verbatim|adapter|edited",
  "verdict": "SHARE|ADAPT|REWRITE|EXCLUDE",
  "license": "...",
  "reason": "..."
}
```

`SHARE` requires byte-identical hashes. An edited product component is
`ADAPT-SOURCE`/`edited`, with a focused diff and reason; it must never be called
SHARE. Every transitive Cloud dependency has a replace/remove conclusion.

Do not claim ownership transfer or Phase 1 promotion. Promotion remains G-X.

## 6. Build selection and lock contract

### 6.1 Vite versus Next experiment

Run the two-day-equivalent bounded comparison from a temporary archive. Record:

- actual Next build errors/warnings;
- generated HTML count and deep-link behavior;
- runtime-created workspace ID behavior;
- auth/layout/redirect coupling;
- number and paths of Cloud files that would require change;
- why Local composition does or does not carry Cloud auth semantics.

Write `docs/compatibility/ADR-001-local-web-build.md`. Vite is the default;
Next is not selected merely because it builds. No experiment files enter the
production bundle.

### 6.2 Current supported versions

At implementation start, consult official Vite, Node, React, React Router,
Playwright, and Starlette sources. Record access date, supported version,
Node 24 compatibility, and known security notices in the ADR. Choose the
highest supported compatible Vite major, not the repository's transitive Vite.

Pin exact direct versions in `apps/web/package.json` and its lockfile. Use
`npm ci`; no floating ranges in the evidence candidate. React 19 and Node 24
compatibility must be tested. A version change after baseline creation requires
rerunning all A checks and visual baselines.

### 6.3 Distribution build

- multi-page Vite inputs: `index.html`, `bootstrap.html`;
- `base: "/"` and content-hashed assets;
- `build.manifest=true`, `modulePreload.polyfill=false`;
- no inline script, no service worker, no default source maps;
- CSS emitted as hashed assets;
- production bundle contains no dev server or Node runtime;
- copy verified dist to `apps/core/resources/web/` with a hash manifest.

`scripts/verify_dist.py` or its canonical equivalent rejects inline scripts,
missing/non-hashed assets, source maps, `sw.js`, absolute local paths, Cloud
URLs, and unexpected files.

## 7. Local Web composition

Required production-shaped composition:

```text
apps/web/
  index.html
  bootstrap.html
  src/main.tsx
  src/App.tsx
  src/routes.tsx
  src/local-session.tsx
  src/local-shell.tsx
  src/local-settings.tsx
  src/local-api.ts
  src/i18n.tsx
  src/shims/*
  vite.config.ts
```

Required routes:

| Route | Contract |
|---|---|
| `/` | Home: recent synthetic Decisions and create entry |
| `/pcos` | Home alias |
| `/workspace/:threadId` | real DecisionWorkspace; invalid ID renders Local not-found state |
| `/settings` | Vault/provider status, backup/session/about; no account/billing/feedback |
| `/bootstrap` | separate nonce-exchange page, no product SPA bundle, `no-store` |

Unknown routes render a Local 404 with HTTP 404. Exclude `/auth*`, `/account`,
`/feedback`, `/admin*`, `/history`, `/about-me`, `/patterns`, `/legal`,
`/privacy`, and `/terms`.

Shims replace runtime composition only:

- Next Link/navigation/dynamic -> React Router/React lazy behavior;
- next-intl -> §10 provider;
- analytics -> strict no-op with no network;
- demo context -> disabled, without demo store/catalog in bundle;
- Cloud API/auth -> same-origin session/CSRF client.

Shims must not change product semantics or hide unsupported calls.

## 8. Python same-origin service

Register in this exact priority:

1. `/api/local/health`, bootstrap, session, stream;
2. fixture-backed `/api/v1/*` routes;
3. `/api/*` catch-all JSON 404;
4. `/assets/{path}` static files;
5. `/bootstrap` bootstrap HTML;
6. `/`, `/pcos`, `/workspace/{id}`, `/settings` SPA HTML;
7. other GET/HEAD -> Local HTML 404 with status 404;
8. unknown non-GET/HEAD -> JSON 404/405.

Headers:

- HTML and API: `Cache-Control: no-store`;
- hashed assets: `public, max-age=31536000, immutable`;
- SSE: `text/event-stream`, `no-store`, `X-Accel-Buffering: no`;
- MIME types exact; `nosniff` present;
- CSP and safety headers match Phase 0 §6.5;
- no CORS or `Access-Control-Allow-*` defaults.

Reject traversal, encoded slash/backslash, absolute paths, directory listing,
and symlink escape. `StaticFiles` must not follow symlinks. If precompressed
assets are served, `Content-Encoding` and `Vary` must be correct.

SSE emits three scripted read-only events and closes. It uses the E session
seam plus Host/Origin checks required by A-10. This is not G-C proof.

## 9. Typed synthetic API fixture

The fixture state machine is POC-ONLY but is consumed through production-shaped
API contracts:

```text
draft -> submitted -> analysis_ready -> decided
      -> outcome_recorded -> review_ready
```

Also cover `not_found`, `analysis_failed`, and `need_information`.

Implement all Phase 0 §6.6 endpoints for list/create/detail/resume/draft/submit,
scripted analysis, decision, outcome, review, empty About Me list, bootstrap,
session, and SSE. All mutation responses contain `request_id`; error envelopes
contain `error.code/message/retryable`.

Contracts derive from the extracted `types.ts`; use TypeScript compile/schema
tests. `any`, unvalidated casts, production imports from fixtures, real LLMs,
real user text, and persistence claims are forbidden.

The fixture persists for the life of the Core sufficiently to prove a deep-link
refresh. It is not the final Vault-backed domain implementation and must be
labelled POC-ONLY.

## 10. next-intl-compatible contract

Implement exactly the used subset:

- `useTranslations(namespace?)`;
- callable `t(key, values?)`;
- `t.has(key)`;
- `useLocale()`;
- simple `{name}` interpolation;
- complete resolved-key fallback;
- missing-key/parameter deduplicated diagnostics without user content;
- prototype-pollution segment rejection.

Do not guess unsupported APIs. Introduction of `t.rich`, `useFormatter`, or
`useMessages` without implementation is a failing condition.

Static scan the actual extracted DecisionWorkspace and enumerate all literal
and dynamic calls. Test namespace/global equivalence, dynamic enum coverage,
parameters, fallback behavior, three-locale recursive key and placeholder
parity, and runtime capture during the full E2E journey.

## 11. E2E, accessibility, and visual contract

The selected journey is:

```text
Home -> create synthetic Decision -> submit -> scripted analysis
-> record decision -> record Outcome -> scripted review
-> refresh /workspace/<id> -> Settings
```

Test in Playwright at 390x844 and 1440x900, with light/dark/system themes and
en/zh-CN/zh-TW. Assert:

- stable title, headings, landmarks, labels, focus order, and core CTA roles;
- zero console error, uncaught exception, missing translation, or hydration
  warning;
- direct deep-link refresh loads from the Local API;
- back/forward navigation works;
- offline/degraded response is visible and never a blank screen;
- no account/billing/quota/admin/feedback/analytics copy or network request.

Visual baseline must be independent of Local output. Use the fixed Cloud commit
with controlled synthetic data, or an archived approved product/design baseline
with source commit/date/browser/viewport. Never use the Local screenshot as its
own baseline. Generate pixel diffs and explain every difference. A-16 WAIVED
requires explicit Owner approval.

## 12. Clean arm64 Mac / PR-5

PR-5 timing: this is a **final Gate** prerequisite, not an implementation
entry condition. A clean arm64 Mac may be supplied after functional evidence is
complete; until then the result is local engineering evidence only and G-A
remains blocked.

The thin harness is unsigned and local-only. On the identified clean arm64 Mac:

- no user-installed Node or Python is available;
- PATH is recorded, but PATH sanitization alone is not proof;
- no system/CLT Python is invoked by the product;
- the harness starts the reviewed E Core and serves packaged static resources;
- the browser reaches at least `analysis_ready`;
- no Node process and no ports 3000/5173/5432/6379;
- process tree, architecture, OS version, file hashes, commands, stdout/stderr,
  and recording are captured.

Local copy or local-network transfer avoids quarantine. This does not replace B
download/quarantine/signing/notarization tests and cannot claim B PASS.

## 13. A check matrix

A-15 is a derived aggregate and not a top-level check. Unique top-level checks
are 25: 24 REQUIRED plus A-16 EXCEPTION_ELIGIBLE.

| ID | Class | Required expected/observed proof |
|---|---|---|
| A-01 | REQUIRED | `npm ci` + Vite build exit 0; index/bootstrap/hashed assets/manifest present |
| A-02 | REQUIRED | zero inline script; CSP-compatible verified dist |
| A-03 | REQUIRED | `/` 200 HTML, no-store, hashed references |
| A-04 | REQUIRED | `/pcos` 200 HTML, no-store |
| A-05 | REQUIRED | direct `/workspace/<id>` 200 and real thread after SPA load |
| A-06 | REQUIRED | direct `/settings` 200 and Local settings content |
| A-07 | REQUIRED | valid hashed JS/CSS 200, immutable, correct MIME |
| A-08 | REQUIRED | wrong/missing asset 404 and never index HTML |
| A-09 | REQUIRED | unknown API JSON 404, never HTML |
| A-10 | REQUIRED | exactly three SSE events; hostile Origin rejected |
| A-11 | REQUIRED | unknown non-API GET returns Local 404 with HTTP 404 |
| A-12 | REQUIRED | raw/encoded/backslash/symlink traversal cannot read outside dist |
| A-13 | REQUIRED | full journey, both viewports, no console/runtime errors |
| A-14 | REQUIRED | Outcome survives direct deep-link refresh and shareable URL |
| A-15a | REQUIRED | all literal `t`/`t.has` calls resolve in all catalogs |
| A-15b | REQUIRED | all dynamic phase/element/change/kind/value/quota keys resolve |
| A-15c | REQUIRED | placeholder callsites complete; missing params reported |
| A-15d | REQUIRED | full-key fallback; `t.has=false`; no false missing log |
| A-15e | REQUIRED | namespace/global equivalence; no double prefix |
| A-15f | REQUIRED | three-locale key and placeholder parity |
| A-15g | REQUIRED | runtime journey has zero missing key/parameter |
| A-15h | REQUIRED | unsupported API introduction fails validation |
| A-16 | EXCEPTION_ELIGIBLE | viewport/theme screenshots have no functional defect; visual diff explained |
| A-17 | REQUIRED | packaged runtime has no Node process or 3000/5173 listener |
| A-18 | REQUIRED | no DB/Redis process or 5432/6379 listener |

### 13.1 Mandatory semantic subcases

The evidence validator maintains a frozen inventory, not merely a count. At
minimum require:

- build: clean install, locked dependency, index, bootstrap, manifest, assets,
  no inline script, no service worker, no source map;
- routes: GET and HEAD for each route, valid/invalid workspace, unknown HTML,
  unknown API, method mismatch, cache/MIME/security headers;
- assets: valid hash, invalid hash, missing file, MIME, immutable, traversal
  variants, symlink escape, compression/Vary if enabled;
- SSE: three ordered events, closes, no mutation, missing session, hostile
  Host/Origin;
- E2E: every journey transition, refresh, history navigation, offline state,
  two viewports, three themes, three locales;
- i18n: every A-15a..h rule and prototype-pollution keys;
- extraction: every file hash/license/verdict and forbidden dependency scan;
- runtime: single E Core, no Node/DB/Redis, no extra listener;
- clean Mac: architecture, OS, Node/Python absence, process/port scan, journey.

Deleting or renaming any mandatory name must produce
`MANDATORY_SUBCASE_MISSING` and nonzero validation exit.

## 14. Evidence contract

Run root:

```text
docs/evidence/phase0/A-web/<UTC-run-id>/
```

Generate only after the final used planned candidate commit. Required:

- `manifest.json` using evidence schema version 1;
- `evidence-index.json` with run/candidate/source bindings;
- command records with exact argv, cwd, start/end/duration, exit, stdout/stderr;
- every artifact path relative to run root, SHA-256, byte size;
- 25 top-level check records with class/status/expected/observed/duration;
- all mandatory subcases and raw observations;
- route/build/API/SSE/i18n/extraction/E2E/visual/clean-Mac reports;
- Cloud and E immutability hashes;
- process/listener and forbidden-import/network scans.

The validator rejects missing paths, hash/size mismatch, absolute paths,
candidate mismatch, missing commands, duplicate IDs, missing subcases, invalid
class status, REQUIRED non-PASS with PASS verdict, unapproved A-16 WAIVED, or
unknown files referenced as evidence.

Every failed or interrupted run is retained and disclosed. Never overwrite,
delete, complete, or relabel it. A new candidate uses a new run.

Do not generate a Phase 0 aggregate gate PASS. The A manifest may report only
the A result computed from the above rules.

## 15. Production-shaped versus POC-ONLY boundary

Production-shaped candidates:

- static build and verified resource loader;
- Local Web composition and shims;
- same-origin API transport and error contracts;
- Starlette route/static surface;
- typed contracts and default-safe headers.

POC-ONLY:

- scripted Decision data/state machine;
- Next comparison archive/scripts;
- fault/hostile probes;
- screenshot/diff orchestration;
- thin packaging harness and evidence runner.

No POC-ONLY import may be reachable from production-shaped packages. No test
flag may disable CSP, Origin, path safety, session, or evidence checks.
Promotion is deferred to G-X.

## 16. Git design and budgets

### 16.1 Branch and base

After preflight PASS:

```text
git switch -c poc/a-static-ui 8f63c0595ce0be7d42875c8c176c1c7f8b2f7cca
```

PR-5 is not required to create this branch or start implementation; it is
required only for the final G-A clean-Mac proof.

If the branch/path exists unexpectedly, stop. Do not delete, reset, move, or
reuse it without Codex review.

### 16.2 Planned commits

At most 16 append-only planned commits (Owner-approved extension from 10). Use only the needed subjects, in this
order, at most once each:

1. `chore: start LOCAL-P0-A static UI PoC`
2. `chore: record LOCAL-P0-A source provenance`
3. `feat: add LOCAL-P0-A web build`
4. `feat: extract LOCAL-P0-A product UI`
5. `feat: add LOCAL-P0-A local web composition`
6. `feat: add LOCAL-P0-A static service`
7. `test: add LOCAL-P0-A route and i18n matrix`
8. `test: add LOCAL-P0-A E2E and visual evidence`
9. `test: add LOCAL-P0-A clean Mac harness`
10. `test: finalize LOCAL-P0-A evidence candidate`

The first commit includes this reviewed packet, exact subject allowlisting,
A schemas/validator skeleton, and PROGRAM_STATE transition. A PR-5 record may
be added later when the clean arm64 Mac is provided; it is a final-Gate input,
not an implementation precondition. The first commit must not include unproven
product implementation disguised as governance.

The last used planned commit is the evidence candidate. Evidence is generated
after it. No planned commit may follow evidence generation.

### 16.3 Corrective budget

After the first DeepSeek result review, up to 5 append-only mechanical
correctives are preauthorized, each subject exactly:

```text
fix: correct LOCAL-P0-A static UI PoC
```

They may fix only approved A implementation, tests, fixtures, validator,
evidence paths/integrity, source provenance, or governance-state defects.
Behavior/evidence changes require a fresh candidate and fresh retained run.

Budget exhaustion returns to Codex for root-cause assessment. Owner is asked
only for product tradeoffs, Gate/threshold changes, new security/data boundary,
real credentials/cost, license, Cloud write, public release, or destructive
Git. Pure mechanical defects do not return to Owner.

All history is append-only. No amend, rebase, reset, force-push, deletion, or
evidence rewrite.

## 17. Validation commands

Run and capture at least:

```text
git diff --check
npm ci --prefix apps/web
npm run typecheck --prefix apps/web
npm run build --prefix apps/web
npm run test --prefix apps/web
npm run e2e --prefix apps/web
python scripts/verify_dist.py
PYTHONPATH=. uv run --frozen pytest -q <focused A/Core tests>
PYTHONPATH=. uv run --frozen python poc/phase0/A-web/evidence_runner.py --validate <run>
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
```

Also verify:

- Cloud HEAD and tracked/staged diff zero;
- E candidate/evidence unchanged;
- no remote/submodule/tracked symlink;
- no secret/real user text/absolute host path;
- bundle/import/network forbidden tokens;
- no Node/DB/Redis runtime processes/listeners;
- Core count returns to zero after tests.

## 18. ZCode implementation report

Use this exact handoff structure:

```text
Task ID: LOCAL-P0-A
Role: ZCode
Status: IMPLEMENTED — PENDING DEEPSEEK RESULT REVIEW | BLOCKED | FAILED
Repository / branch:
Fixed base:
Final candidate:
Complete append-only commit chain and subjects:
Reviewed packet path and SHA-256:
Applicable plan/governance hashes:
PR-5 identity/readiness evidence:
Scope and starting context:
Completed work:
Production-shaped files:
POC-ONLY/test files:
Cloud extraction inventory and manifest hash:
Vite/Node/React/Starlette ADR and exact locks:
Commands and exact results:
A check summary (24 REQUIRED + A-16):
Mandatory-subcase summary:
Evidence run path:
Manifest/index SHA-256:
Artifact/command/check integrity:
E2E/visual/clean-Mac results:
E candidate/evidence preservation:
Cloud zero-modification evidence:
Provider/network/fee/public-remote assertions:
Failed/aborted runs retained:
Owner decisions used:
Deviations:
Known failures/blockers:
Explicitly not completed:
Risks and rollback:
Next role: DeepSeek
Next objective: independent LOCAL-P0-A result review
Complete next-role prompt:
```

Never report G-A, Phase 0, Owner acceptance, or release.

## 19. DeepSeek reviews

### 19.1 Preflight

DeepSeek verifies this packet, fixed hashes, E Gate dependency, Cloud read-only
extraction, all A IDs/classes/counts, component and route/API/i18n contracts,
PR-5, budgets, evidence fail-closed design, and Owner escalation boundaries.

Possible outcomes:

- `CONTRACT PREFLIGHT PASS — EXECUTION ALLOWED; PR-5 FINAL GATE` -> one executable ZCode prompt; implementation may start before PR-5;
- `CONTRACT PREFLIGHT PASS — EXECUTION ALLOWED; PR-5 NOT YET PROVIDED` -> implementation allowed; G-A remains blocked until PR-5;
- `CONTRACT PREFLIGHT FAIL` -> findings and one Codex repair prompt only.

### 19.2 Result review

DeepSeek independently:

- verifies branch/base/history/candidate/run and immutable older evidence;
- recomputes all command/artifact paths, hashes, and sizes;
- validates all 25 check records and mandatory-name inventory;
- inspects extracted source provenance and randomly recomputes source/target
  hashes from the fixed Cloud commit;
- proves the real PCOS components, not lookalikes, drive the journey;
- reruns build/type/unit/integration and all six Make targets;
- reruns at least 5 checks: A-09 or A-11, A-12, A-13, one A-15x, and A-17/A-18
  on the clean Mac evidence surface;
- inspects screenshots/traces and the independent visual baseline;
- verifies no Node/DB/Redis runtime, Cloud write, real provider, cost, or scope
  leakage.

Any REQUIRED FAIL/BLOCKED/NOT_RUN, missing command/artifact/subcase, candidate
mismatch, self-baselined visual, false SHARE, or absent PR-5 proof is result
review FAIL.

DeepSeek may report result-review PASS/FAIL only. It cannot declare G-A, Phase
0, Owner acceptance, or release.

## 20. Risk and rollback

- Extraction may silently fork product code. Mitigation: fixed-source hashes,
  verdicts, diffs, and promotion deferred to X.
- Shims may hide semantic incompatibility. Mitigation: static call inventory,
  runtime capture, and unsupported-API failures.
- SPA fallback may swallow API/asset errors. Mitigation: exact route priority
  and response-type matrix.
- Visual comparison can become circular. Mitigation: independent Cloud/design
  baseline provenance.
- UI tests can leave Core/browser/Node processes. Mitigation: task-owned PIDs,
  cleanup assertions, and zero-process postcondition.
- Starlette integration can weaken E lifecycle. Mitigation: full E regression
  and immutable E candidate/evidence.
- Clean-Mac proof can be faked by PATH. Mitigation: external PR-5 machine facts,
  architecture/process/binary evidence.

Rollback is append-only through a reviewed corrective or later revert commit.
Never rewrite history or delete evidence. No public deployment exists.

## 21. Completion boundary

ZCode completion and DeepSeek result-review PASS are inputs to a later Codex
G-A decision only. Until then:

```text
G-A: NOT_PASSED
Phase 0: NOT_PASSED
LOCAL-P0-C/B/CAP/X: NOT_STARTED
Owner product acceptance: NOT_GRANTED
public release: NOT_AUTHORIZED
```
