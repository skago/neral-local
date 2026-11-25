# Neral Local — P1 MVP status handoff (2026-11-25)

This is a context/status handoff for an independent review (Codex) of the
current Phase 1 (local self-use) MVP state. It summarizes what exists, how to
run it, and the open items; the authoritative governance records are
`docs/governance/PROGRAM_STATE.md` and `docs/governance/OWNER_DECISIONS.md`.

## 1. Snapshot

| Item | Value |
|---|---|
| Branch | `poc/cap-capacity` |
| HEAD | `b222c25` (`feat: add LOCAL-P1-MVP menu-bar launcher`) |
| Working tree | clean |
| Public remote / release / CI | NOT_CREATED / NOT_CREATED / NOT_RUN |
| Phase 0 | `NOT_PASSED` (G-B deferrals outstanding) |
| Phase 1 MVP (local self-use) | `IMPLEMENTING` — S1–S7 landed |
| LOCAL-RC-01 | `NOT_STARTED` |

## 2. Phase 0 gate status

| Gate | Status |
|---|---|
| G-D | `LOCAL-P0-D: GATE_PASS` for the implementation; the Status block still carries a historical `G-D: NOT_PASSED` literal (inconsistency, see §6) |
| G-E | `GATE_PASS` |
| G-A | `GATE_PASS` |
| G-C | `GATE_PASS` |
| G-B | `NOT_PASSED` — OD-P0-B-LOCAL-01 deferrals: signing (PR-1), clean-Mac (PR-5), CI (PR-3), formula style (B-25) → `LOCAL-RC-01` |
| G-CAP | `GATE_PASS` — measured on Apple M4 Pro / 48GB (CAP-A2 was M1/16GB; OD-P0-CAP-01 accepts the proxy) |
| G-X | `GATE_PASS` — independent review; 21 Cloud-surface files marked `defer` (provenance only) |

Phase 0 is `NOT_PASSED` only because G-B's four deferred groups are outstanding
(release-only; the local self-use line does not require them).

## 3. Phase 1 MVP slices (OD-P1-LOCAL-01, local self-use line)

| Slice | Commit | Notes |
|---|---|---|
| S1 contract/state | `9ed94d0`, `061a5bb` | sharding plan + preflight |
| S2 real provider pipeline | `c5fc111` | BYOK provider-backed Decision workflow; reviewed |
| S3 real Home/Workspace | `7325f47` | local Home/Workspace over local API; reviewed |
| S4 Settings + Outcome | `c773016` | real doctor + outcome summary; reviewed |
| S5 milestone gate | `77f2962` | MVP Gate `GATE_PASS` (with disclosures) |
| S6 visual onboarding | `e5d8900` | loopback web init/config/start; reviewed |
| S7 menu-bar launcher | `b222c25` | Swift `.app` (swiftc), no new Python dependency |
| writer-lock fix | `75c55c8` | S2 pipeline now uses the Core's owning vault (`core._vault`) |

## 4. Owner decisions added in this session

- **OD-P0-B-LOCAL-01** (2026-11-23): local self-use scope for LOCAL-P0-B; defer
  signing (PR-1) / clean-Mac (PR-5) / CI (PR-3) / formula style (B-25); run BYOK
  with the Owner's existing DeepSeek key.
- **OD-P0-CAP-01**: accept Apple M4 Pro / 48GB / APFS as the G-CAP
  reference-machine proxy (CAP-A2 was M1/16GB); near-threshold checks to be
  re-verified at RC-01.
- **OD-P1-LOCAL-01**: proceed to LOCAL-P1-MVP under the local self-use line;
  G-B deferrals → LOCAL-RC-01; Phase 0 stays NOT_PASSED as a disclosed deviation.
- **OD-P1-LOCAL-02**: visual loopback onboarding for init/config/start.
- **OD-P1-LOCAL-03**: macOS menu-bar launcher as the visual entry point.

## 5. How to run (local self-use)

- **Menu bar**: build with `packaging/menubar/build.sh`, then put
  `packaging/menubar/NeralLocalMenuBar.app` in `/Applications` or Login Items.
  "Setup / Start" launches the no-subcommand `neral` (onboarding/start).
- **CLI**: `PYTHONPATH=. .venv/bin/python -m apps.cli.neral_cli.main`
  (no subcommand) → onboarding when uninitialized/unconfigured, else start.
- **Web bundle**: `apps/web/dist` (gitignored build artifact); rebuild with
  `cd apps/web && npm ci && npm run build`.
- **Provider**: `neral config` (DeepSeek OpenAI-compatible endpoint/model/key;
  key → macOS Keychain `com.neral.local`, never files/argv/env/logs).

## 6. Known issues / disclosures (open)

1. **tsc drift** — 36 pre-existing typecheck errors at `apps/web`:
   `bootstrap.ts`, `vite.config.ts` (node types), and the product-ui
   `next-intl` / `@web-ui/branding` / `@web-analytics` aliases inside the 21
   deferred files. Masked by the old `node_modules`, exposed by `npm ci`. This
   is a quality-gate gap (the S3/S4 files are clean) deferred to the
   Cloud-surface rewrite/drop + build-config fix.
2. **21 Cloud-surface files deferred** — `packages/product-ui` auth/billing/
   admin/monitoring plus the service layer (`pcosService`/`threadService`/
   `aboutMeService`/`lib/api/client`) and `SettingsPage`/`FeedbackPage` are all
   `defer` (provenance only); they must be rewritten or dropped before any
   Phase 1 use of those surfaces.
3. **G-B deferrals** — signing/clean-Mac/CI/style remain for `LOCAL-RC-01`.
4. **writer-lock fix** (`75c55c8`) — applied after the Owner's real-Core run hit
   `LockError: writer lock ... held by another Vault object in this process`;
   the fix passes the Core's owning vault into the pipeline. Not yet re-verified
   by a fresh real-Core run. **RESOLVED (2026-11-25)**: fresh real-Core
   end-to-end re-verification PASSED — real Core start → control
   `bootstrap.create` → HTTP bootstrap exchange over the instance host
   (session + CSRF) → `POST /api/v1/decision-threads` → 201, event
   persisted on disk; negative control confirmed `127.0.0.1` Host → 421;
   no provider call (no billing).
5. **second-start bootstrap host** — the `reused_instance` path opens
   `http://127.0.0.1:<port>/bootstrap`, but `bootstrap_exchange` validates
   `valid_host` against the instance host (`{instance}.localhost`); 127.0.0.1
   would 421. **FIXED (2026-11-25)**: `bootstrap.create` now also issues a
   one-time nonce from the same store the exchange validates (additive
   `nonce`/`instance_id` response keys; E matrix asserts only on
   `bootstrap`) and the CLI opens
   `http://<instance_id>.localhost:<port>/bootstrap#n=<nonce>`, mirroring
   the first-start `_open_page`. Re-verified live in the item-4 run
   (negative control 421, instance-host exchange 200 → session).
6. **`G-D: NOT_PASSED` literal** — the Status block carries a historical literal
   while `LOCAL-P0-D: GATE_PASS` records the accepted implementation. Needs a
   governance clarification (not a code issue).
7. **promotion-manifest `typecheck green`** — the `apps/web` manifest's quality
   note is superseded by item 1 (recorded in the S5 milestone-gate record).

## 7. Open design questions (for Codex)

The Owner has design questions to resolve with Codex; the candidate topics from
the current state are:

- **Cloud-surface rewrite/drop plan**: how to retire the 21 deferred files + the
  Cloud service layer cleanly (what is deleted, what is rewritten as local
  product code, what stays as provenance), and the promotion-manifest updates.
- **tsc drift resolution**: the build-config (`vite.config.ts`/`bootstrap.ts`
  node types) and the deferred-alias imports; what "typecheck green" means for
  the promotion gate.
- **LOCAL-RC-01 scope**: what the release candidate actually requires (signing,
  notarization, clean-Mac, CI, formula style) and the order.
- **Local self-use → release transition**: the boundary between "usable
  locally" and "released".
- **second-start bootstrap** host handling (item 5).
- Any product/UX direction the Owner wants beyond OD-5 (Home/Decision/Outcome/
  Settings).

## 8. Governance pointers

- `docs/governance/PROGRAM_STATE.md` — authoritative status + per-section records.
- `docs/governance/OWNER_DECISIONS.md` — OD-P0-B-LOCAL-01, OD-P0-CAP-01,
  OD-P1-LOCAL-01/02/03.
- `docs/roadmap/NERAL_LOCAL_P1_MVP_SHARDING_PLAN.md` — S1–S7 slices.
- `docs/roadmap/NERAL_LOCAL_P0_B_ZCODE_TASK_PACKET.md`,
  `NERAL_LOCAL_P0_CAP_ZCODE_TASK_PACKET.md` — B/CAP contracts.
