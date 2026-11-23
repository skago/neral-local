# Neral Local `LOCAL-P0-B` ZCode Task Packet

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-B` |
| Status | `READY FOR IMPLEMENTATION — OWNER REVIEW-DEFERRAL DIRECTIVE 2026-11-23` |
| Role | Packaging/install/BYOK implementation; independent review deferred to milestone engineering nodes |
| Branch to use | `poc/b-packaging` |
| Base | `3feda15` (C final candidate, includes A/D/E chain) |
| C evidence run | `20261122T235850Z` (manifest `84a7a4ca…`, index `d1472766…`) |
| A final candidate | `370fdfa1631a3ca455bce822c4f1b8730efe0855` (dist hash frozen) |
| G-B | `NOT_PASSED` |
| Phase 0 | `NOT_PASSED` |

Owner directive (2026-11-23): DeepSeek/Codex reviews are deferred until
milestone engineering nodes (G-gates). ZCode proceeds packet-first without
preflight; every deferred-review fact is recorded in `PROGRAM_STATE.md` for the
later milestone review. This directive is recorded there and sets no precedent
beyond its stated scope.

## 1. Objective

Prove that a Homebrew-only arm64 macOS user can:

1. install the packaged artifact (signed when PR-1 is provided; disclosed
   ad-hoc otherwise);
2. run without pre-installed Node/Python (packaged runtime only);
3. reach an interactive page within 300 s of `brew install` (OD-1;
   scripted init; excludes Ollama model download);
4. upgrade while preserving the Vault;
5. survive a failed upgrade / uninstall without data loss;
6. use an auditable tap/formula (local/test tap only; PR-4 before any public
   push/release).

B also implements the production `neral init` contract deferred from E by
`OD-P0-E-INIT-01`: Vault directory selection (OD-5), macOS Keychain storage,
provider configuration entry, and installation experience.

## 2. Entry conditions

1. A PASS with dist hash frozen: `370fdfa…`, G-A recorded (`da6cbed`).
2. C security defaults frozen: C implementation complete, evidence run
   `20261122T235850Z` bound to `3feda15`; DeepSeek result review deferred by
   the Owner directive above (recorded, not waived silently).
3. PR items are just-in-time: missing PRs keep the dependent checks
   `BLOCKED`/`NOT_RUN` with explicit disclosure — never simulated PASS.
4. OD-3 approval is required only before B-30/B-34 real billed calls.
5. Local/test tap only; PR-4 required before first public push/release.
6. No scope change, no new provider type, no public remote, no release.

## 3. Exit conditions

- B-01..B-38 implemented and exercised per the matrix in §6.
- `REQUIRED` checks PASS, with the PR-gated BLOCKED semantics of §6:
  - without PR-1: B-05/B-06/B-07 stay `BLOCKED` (ad-hoc signing evidence may
    be recorded as disclosure, never as PASS);
  - without PR-2: B-29/B-30/B-31/B-32 stay `BLOCKED`; B-33a may run; B-33b,
    top-level B-33, B-16, B-34 stay `BLOCKED`; B cannot PASS;
  - without PR-3: CI-runner legs of B-01 stay `BLOCKED`; local arm64 build
    evidence still accrues;
  - without PR-5: B-02 and the clean-Mac protocol stay `BLOCKED`.
- B-11 is REQUIRED and never waivable; if PR-5 blocks the clean-Mac run it
  stays `BLOCKED` and B cannot PASS.
- B-35..B-38 must run without PR-2 (fault endpoint through the production
  adapter).
- Final B manifest/index binds the final B candidate; no post-evidence commit.
- Milestone review (DeepSeek result review, then Codex G-B) happens only at
  the milestone engineering node per the Owner directive; this packet does not
  claim `G-B`, Phase 0 PASS, Owner product acceptance, or release.

### 3.1 Local self-use DEFERRED semantics (OD-P0-B-LOCAL-01)

Owner decision `OD-P0-B-LOCAL-01` (2026-11-23, OWNER_DECISIONS.md — the OD
remains authoritative over this summary) adds a DEFERRED status for the
local self-use scope only:

- DEFERRED (not BLOCKED, and never fabricated as PASS) applies to exactly:
  - signing / notarization / Gatekeeper — PR-1 (B-05/B-06/B-07);
  - clean-Mac protocol — PR-5 (B-02/B-11/B-23 and the §7 clean-Mac run);
  - CI runner legs — PR-3 (the CI leg of B-01, disclosed in the B-01
    observed note);
  - formula style/audit — B-25 (`brew audit --strict`/`style`/`test`).
- A deferred check reports `DEFERRED` with a machine-checkable
  `deferred_reason` naming `OD-P0-B-LOCAL-01` and its gate; the manifest
  carries `od_reference: OD-P0-B-LOCAL-01`. The validator
  (`poc/phase0/B-release/evidence_runner.py`) rejects DEFERRED outside this
  set, DEFERRED without the OD+gate reason, simulated PASS on a deferred
  check, and BLOCKED where the OD defers.
- DEFERRED is a deferral to the later milestone node, not a waiver: B-11
  remains never-waivable, and no deferred check may ever count as PASS.
- The local self-use verdict `LOCAL_SELF_USE_PASS` requires every
  non-deferred check to PASS (BYOK PR-2 group included, run live per the
  OD) and carries no BLOCKED check; verdict `PASS` (milestone shape)
  additionally requires zero deferrals.
- G-B and the deferred items remain for the later milestone node; the local
  self-use verdict is not G-B PASS, not Phase 0 PASS, and not release
  authorization.

## 4. Scope and product surface

In scope:

- production `neral init`: Vault directory choice (OD-5 default suggestion
  `~/Documents/Neral`), runtime root, permissions 0700/0600, Keychain
  bootstrap, idempotent re-run, no Core start;
- production `neral start` install experience: browser open, five-minute
  measurement, doctor;
- BYOK provider configuration entry: Ollama (no key) and one OpenAI-compatible
  provider type; Key = Keychain only (service `com.neral.local`, account bound
  to vault/instance id); never argv/env/files;
- packaging: PyInstaller `--onedir` arm64, artifact layout §5.2,
  SHA256SUMS/SBOM, local tap formula, upgrade/rollback/uninstall harness;
- fault endpoint suite through the production provider adapter.

Out of scope (disclosed, not implemented here):

- public repository/tap/release (PR-4), homebrew-core;
- real provider paid success without PR-2 + OD-3;
- launchd/daemon background operation (B-28 asserts absence);
- non-arm64 platforms.

## 5. Technical design

### 5.1 Packaging decision

PyInstaller `--onedir` arm64 is the default per plan §8.2. Switch to Nuitka
only if one of: signing/notarization impossible to fix; startup >3 s; key
dependency unpackable; package >250 MB with distribution impact. The PoC must
end with an ADR choosing one; no "try both" drift.

### 5.2 Artifact layout

```text
neral-local-<version>-arm64/
  neral                      # entry executable
  _internal/                 # Python runtime, deps, apps/core/resources/web
  LICENSE
  README.md
  SHA256SUMS
  SBOM.cdx.json
```

- `apps/core/resources/web` holds `index.html`, `bootstrap.html`, `assets/*`;
  read-only at runtime; no `.env`, fixtures, source maps, Cloud sources, keys.
- Homebrew formula: `libexec.install Dir["*"]`; `bin.install_symlink
  libexec/"neral"`.

### 5.3 Build pipeline

Local arm64 build first (this Mac is arm64; `uname -m` asserted fail-closed).
CI legs (PR-3) mirror plan §8.4 with `macos-15` primary label; every macOS job
asserts `uname -m == arm64` first; `lipo -archs neral` / `file neral` must show
arm64 only. Signing: all Mach-O inside-out with `codesign --force --options
runtime --timestamp`, entry last; `--verify --deep --strict` must pass. With
PR-1: real Developer ID + notarytool `Accepted` receipt + Gatekeeper
quarantine/spctl tests. Without PR-1: ad-hoc signature for local runs only,
B-05/B-06/B-07 `BLOCKED` with disclosure.

### 5.4 Keychain

Security.framework via `keyring` macOS backend or minimal ctypes helper; item
service `com.neral.local`, account `<vault_id>`/`<instance_id>`; access limited
to the current application. Tests: write/read/restart-readable; zero hits in
Vault/config/log/export/backup; deleted item → `doctor` reports provider
unconfigured without crashing; `neral init` re-run does not overwrite an
existing key (idempotent).

### 5.5 Upgrade / rollback / uninstall

- `neral doctor --json` preflight before upgrade (disk, Vault integrity,
  schema, provider); failure refuses the upgrade with a readable error.
- Schema migration snapshot before first new-version start (sibling snapshot;
  D contract reuse); old Core refuses new schema writes read-only; single
  Core/Vault writer rules from E apply unchanged.
- `brew upgrade` replaces files only; running old Core keeps old inode; new
  `start` follows E single-instance behavior.
- Failed upgrade (bad sha/download/signature): old version and Vault intact.
- `brew uninstall`: binary removed; Vault/Keychain/logs preserved; reinstall
  reads the old Vault and re-bootstraps the session. Vault deletion is always
  an explicit user action.

### 5.6 BYOK verification

- B-33a (no PR-2): unique sentinel key through the production adapter's
  config/error/log/export paths; scan Core logs, access log, Vault, backup,
  export, URL/Referer, error envelopes; 0 hits.
- B-35..B-38 (no PR-2): local controlled OpenAI-compatible fault endpoint
  injecting 429 / timeout / connection reset / mid-stream close / malformed
  JSON / cancel; all calls through the production adapter (adapter-level
  instrumentation records `provider_call → error_mapping → event/commit`);
  B-38b asserts parity; B-38c asserts the suite runs with no real key.
- B-29..B-32/B-34/B-33b (PR-2, OD-3 for billed): real endpoint reachability,
  auth, model discovery; one budget-capped success; 401/invalid-model mapped
  as operable errors; usage/cost recorded; budget exceeded stops immediately.
  Missing PR-2 keeps these `BLOCKED`.

### 5.7 Five-minute protocol

Scripted init (non-interactive answers): `date +%s` → `brew install` (local
tap) → `neral init` → `neral start` → Home rendered + first API 200 →
`date +%s` ≤300 s (OD-1). B-11b records unscripted first-interaction time as
observation only. Ollama model download excluded and disclosed.

## 6. B check matrix

Classes: B-01..B-38 `REQUIRED`; B-11b `OBSERVATIONAL`; B-11 and B-33 never
waivable; B-33 is a derived aggregate (top level counts 1; B-33a/B-33b are
subcases). Under OD-P0-B-LOCAL-01 the four deferred groups (§3.1) report
`DEFERRED` with OD+gate reasons in the local self-use scope — never PASS,
never simulated; every other PR-gated check stays honestly BLOCKED when its
gate is absent.

| ID | Case | Expected | Gate |
|---|---|---|---|
| B-01 | artifact arch | `uname -m == arm64` fail-closed; `file`/`lipo` arm64 only | PR-3 for CI legs |
| B-02 | clean Mac, no user Node/Python | `command -v node` empty; system Python unused; `neral` runs | PR-5 |
| B-03 | SHA256SUMS | all files match; tarball re-hashable | — |
| B-04 | SBOM | covers Python deps and key binaries; no keys | — |
| B-05 | codesign | all Mach-O signed; `--verify --deep --strict` pass | PR-1 |
| B-06 | notarization | `notarytool` Accepted; receipt saved | PR-1 |
| B-07 | Gatekeeper | `spctl -a -vv` pass; quarantine first-run explained | PR-1 |
| B-08 | brew install | success; `neral` on PATH; no extra deps | local tap |
| B-09 | `neral init` | creates Vault/Keychain; permissions; no Core start | — |
| B-10 | `neral start` | browser opens; page interactive | — |
| B-11 | five minutes | install→interactive ≤300 s scripted | PR-5 env |
| B-11b | first real interaction | recorded only | OBSERVATIONAL |
| B-12 | `neral doctor --json` | all PASS; no side effects | — |
| B-13 | Keychain | write/read/restart; zero Vault/log hits | — |
| B-14 | file permissions | Vault/runtime 0700; secrets 0600 | — |
| B-15 | Ollama | connect/discover/one real synthetic request; diagnosable failure | Ollama local |
| B-16 | OpenAI-compatible entry | endpoint/model/Keychain config entry; real verification in B-29..B-38 | PR-2 |
| B-17 | brew upgrade v1→v2 | success; Vault kept; migration snapshot | local tap |
| B-18 | upgrade while running | old Core continues; new start honors single-instance; migrate after stop | — |
| B-19 | failed upgrade | old version/Vault usable; old tarball reinstallable | — |
| B-20 | brew uninstall | binary removed; Vault/Keychain/logs kept | local tap |
| B-21 | reinstall | reads old Vault; session re-bootstraps | — |
| B-22 | x86_64 Mac | explicit refusal; no crash | Rosetta probe as proxy, disclosed |
| B-23 | macOS below minimum | explicit refusal with upgrade hint | — |
| B-24 | offline tarball | install/run with provider degraded | — |
| B-25 | formula test/audit | `brew audit --strict`/`style`/`test` pass | local tap |
| B-26 | tap auto-update dry-run | PR updates url/sha/version; audit passes | local dry-run |
| B-27 | logs/export/backup | no key/nonce/Vault bodies | — |
| B-28 | no background daemon | no launchd; no Core after exit | — |
| B-29 | real provider keychain/auth/model discovery | Keychain round-trip; endpoint reachable; model found | PR-2 |
| B-30 | real provider success | one budget-capped synthetic success; request id/usage recorded | PR-2 + OD-3 |
| B-31 | real provider 401 | mapped operable error; no retry storm; key not logged | PR-2 endpoint |
| B-32 | real provider invalid model | explicit 4xx/model error; no silent fallback | PR-2 endpoint |
| B-33 | BYOK key zero-leak aggregate | B-33a PASS and B-33b PASS; without PR-2: B-33a runs, B-33b/B-33 BLOCKED | PR-2 for B-33b |
| B-34 | budget/billing boundary | authorized calls only; usage recorded; stop on exceed | PR-2 + OD-3 |
| B-35 | fault 429 | mapped rate-limit error; bounded backoff; no silent retry | — |
| B-36 | fault timeout (a) + reset (b) | mapped; cancellable; no partial commit | — |
| B-37 | fault partial stream (a) + malformed (b) | rejected; no silent fallback; no partial commit | — |
| B-38 | fault cancel (a) + adapter parity (b) + PR-2 independence (c) | no partial results; same production adapter; runs keyless | — |

## 7. Clean-Mac protocol (PR-5 gated)

Apple Silicon Mac, only Homebrew, no user-installed Node/Python/Docker/DB/Redis,
new macOS user, network available. Steps per plan §8.9: install → init →
start → interactive ≤300 s → doctor → synthetic Decision + Outcome + deep-link
refresh → upgrade → repeat → failed upgrade → uninstall → reinstall. Record
`command -v node`, system-Python non-use via PATH sanitization + process tree +
package scan. Without PR-5 the whole block stays `BLOCKED`; under
OD-P0-B-LOCAL-01 (§3.1) the clean-Mac run (B-02/B-11/B-23 and this §7 block)
is `DEFERRED` for the local self-use scope and moves to the later milestone
node — never PASS, never simulated.

## 8. Evidence contract

```text
docs/evidence/phase0/B-release/<run-id>/
  manifest.json
  evidence-index.json
  artifact-manifest.json        # version, arch, files, sha256, sizes
  compatibility-manifest.json   # SemVer/protocol/schema/macOS/provider scope
  SHA256SUMS / SBOM.cdx.json
  codesign.txt / notarytool.json
  clean-mac/                    # PR-5 gated
  brew-install.log / brew-upgrade.log
  formula-test.json
  keychain.json
  byok/                         # configs (no key values), receipts, faults,
                                # adapter parity, leaks-byok-sentinel/final.json
  upgrade-rollback.json
  uninstall.json
  five-minute.json
  blocked-disclosures.json      # PR/OD-gated checks with reasons
```

- Fail-closed validator `poc/phase0/B-release/evidence_runner.py` enforces:
  exact B-01..B-38 inventory; PASS only with real observed evidence; PR-gated
  checks must be `BLOCKED` (never PASS/simulated) with machine-checkable
  reasons; OD-P0-B-LOCAL-01 DEFERRED semantics (§3.1) — deferred set,
  OD+gate reason, no simulated PASS, no BLOCKED-where-deferred, B-01 CI-leg
  note; B-33 aggregate derivation rule; artifact hash/size match;
  manifest/index candidate agreement; no post-evidence commit.
- Raw runs are gitignored (repo policy); accepted-sealing is a later task.
- Every attempted run is retained; failed runs disclosed, never deleted.

## 9. Tasks and milestones

### B1 — Contract and state (this commit)

Packet authored; PROGRAM_STATE records the C implementation binding and the
Owner review-deferral directive; branch `poc/b-packaging` created from
`3feda15`.

### B2 — Production init + Keychain

Execute: `neral init` (Vault dir choice, permissions, Keychain bootstrap,
idempotency, no Core start), `doctor` integration, BYOK config entry.
End: B-09/B-13/B-14 exercised locally; init contract tests green.

### B3 — Packaging build

Execute: PyInstaller spec + build script + dist layout + SHA256SUMS + SBOM +
arm64 assertions + local run without Node/Python on PATH.
End: B-01 (local leg)/B-03/B-04 evidence; B-24 offline run exercised.

### B4 — BYOK + fault endpoint

Execute: provider config through Keychain; sentinel scan (B-33a); fault
endpoint suite 429/timeout/reset/partial/malformed/cancel through the
production adapter (B-35..B-38); Ollama local verification (B-15).
End: keyless checks PASS locally; PR-2 set stays BLOCKED with disclosures.

### B5 — Tap + lifecycle harness

Execute: local tap + formula; brew install/upgrade/uninstall/reinstall
harness; failed-upgrade injection; five-minute scripted measurement.
End: B-08/B-10/B-17..B-21/B-25/B-26 evidence; B-11 recorded (PR-5 caveat).

### B6 — Evidence and candidate

Execute: full evidence run bound to the final B candidate; validator PASS;
blocked-disclosures.json complete.
End: `LOCAL-P0-B IMPLEMENTED — PENDING MILESTONE REVIEW` (not G-B).

## 10. Git and commit budget

- Append-only; never amend/rebase/reset/delete.
- Branch from C final candidate `3feda15`.
- Planned commits: at most 10; corrective at the milestone-review stage: at
  most 3 per review round.
- Only milestone commits; no per-check/micro commits.
- No commit after final evidence generation.
- Every new commit subject must be appended to the
  `tools/governance/check_boundaries.py` allowlist in the same commit.

### 10.1 Commit subjects

Use only these exact subjects, at most once each:

1. `chore: add LOCAL-P0-B task packet`
2. `feat: add LOCAL-P0-B init and keychain`
3. `feat: add LOCAL-P0-B packaging build`
4. `feat: add LOCAL-P0-B byok and fault endpoint`
5. `feat: add LOCAL-P0-B tap lifecycle`
6. `test: add LOCAL-P0-B build evidence`
7. `test: add LOCAL-P0-B clean mac harness`
8. `test: finalize LOCAL-P0-B evidence candidate`
9. (reserved corrective slot) `fix: correct LOCAL-P0-B packaging PoC`

## 11. Stop conditions

Stop and report, without weakening security or faking evidence:

- packaged binary cannot run without user-installed Node/Python;
- five-minute target unreachable for a structural reason;
- upgrade loses or corrupts Vault data;
- Key or nonce appears in logs/Vault/export/backup;
- a PR-gated check would have to be simulated to progress;
- C security defaults would need weakening for packaging.

## 12. Completion boundary

B implementation completion and local evidence do not grant G-B, Phase 0,
Owner product acceptance, or release. G-B is a later milestone Gate decision
under the Owner review-deferral directive. Missing PR-1/PR-2/PR-3/PR-5 and
OD-3 keep their dependent checks BLOCKED and prevent a B PASS claim.
