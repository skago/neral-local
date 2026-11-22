# Neral Local `LOCAL-P0-C` ZCode Task Packet

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-C` |
| Status | `CONTRACT PREFLIGHT PASS — G-A PASS — READY FOR IMPLEMENTATION` |
| Role | Security implementation; independent reviewer required |
| Branch to use | `poc/c-localhost-security` |
| Base | `370fdfa1631a3ca455bce822c4f1b8730efe0855` (A final candidate) |
| A evidence run | `20261122T134029Z` |
| A manifest SHA-256 | `bd4fca1c09a9a684a43ff614dd6fcfd18e11fe47848fadc549d9e9ae9bfacc47` |
| A evidence-index SHA-256 | `c3b38181734ee473b6476367cdd6a58a7507720ab642e5570cd1f94ffd677e57` |
| E candidate | `da7846696b9d9b4d875279240bbd39217081b06b` |
| E evidence run | `20261122T015943Z` |
| G-A | `NOT_PASSED` |
| Phase 0 | `NOT_PASSED` |

This packet is a C **contract and implementation task**. It does not start C
implementation. C implementation begins only after G-A is recorded and this
packet passes DeepSeek preflight.

## 1. Objective

Prove the Local Web is safe against the Phase 0 C threat model:

- remote web pages cannot read or mutate the Local API/Vault via the browser;
- LAN hosts cannot connect to the Local Core;
- other macOS users cannot read Vault/runtime files;
- bootstrap nonce cannot leak through URL/history/argv/logs/Referer/crash
  artifacts;
- session/CSRF/Origin/Host checks cannot be bypassed by cross-site requests,
  forms, DNS rebinding, iframes, WS, or SSE.

C does not protect against the same-macOS-user malicious process, malicious
browser extensions, or a compromised/root device. Those are disclosed
out-of-scope assertions (C-38/C-39), not PASS.

## 2. Entry conditions

All must hold before implementation:

1. `G-A: GATE_PASS` is recorded by the reviewing authority.
2. DeepSeek preflight reviews this exact packet and returns PASS.
3. Branch is created from A final candidate `370fdfa…`; do not reuse divergent
   work.
4. A candidate/evidence remain immutable.
5. Chrome, Safari, and Firefox are available for real-browser tests; curl-only
   evidence does not satisfy C.
6. No scope change, no new provider, no public remote, no release.

If A-16/PR-5 waivers are disputed by the G-A review, stop before C.

## 3. Exit conditions

- C-01..C-40 implemented and exercised.
- `REQUIRED` checks PASS: C-01..C-37, C-40, with C-08 REQUIRED.
- C-38/C-39 `DISCLOSED`, never `PASS`.
- C-08/C-40 leak scans: 0 nonce/Key/session/CSRF hits.
- Cookie matrix recorded for Chrome/Safari/Firefox.
- Hostile-origin suite, DNS rebinding, cross-port, double-instance, restart,
  fixation, reset-session, SSE/WS, header checks all evidenced.
- Final C manifest/index binds the final C candidate.
- DeepSeek returns `LOCAL-P0-C RESULT REVIEW PASS`.

This is a C engineering result only; `G-C` is a later Gate decision.

## 4. Threat model and disclosures

In scope:

| Subject | Required outcome |
|---|---|
| Remote malicious web page | cannot read/write Local API/Vault |
| LAN host | cannot connect; Core binds loopback only |
| Other macOS user | cannot read Vault/runtime files (0700/0600) |
| DNS rebinding | Host allowlist rejects |
| Cross-site form/fetch/img/script | no data, no mutation |
| Browser crash/history/log/Referer/argv | no nonce leakage |

Out of scope (C-38/C-39, DISCLOSED only):

- same-user malicious process can read unencrypted Vault;
- malicious browser extension can read page content;
- root/compromised device.

## 5. Technical design

### 5.1 Host and loopback

- Prefer `http://<instance-id>.localhost:<port>` with host-only cookie.
- A reviewed `127.0.0.1` fallback is allowed only if `.localhost` is
  unavailable; record the reason in the cookie matrix.
- Core binds `127.0.0.1` only; no `0.0.0.0`, no LAN.
- Host must exactly equal the instance host + port. Reject absent Host,
  wrong port, `127.0.0.1` when `.localhost` is expected, `X-Forwarded-Host`.

### 5.2 Nonce bootstrap

- 32-byte CSPRNG nonce, base64url.
- Server stores only SHA-256 + instance id + port + created_at + TTL ≤120s +
  used flag.
- Launch URL contains nonce only in the fragment; it is passed to the browser
  launcher through stdin/process memory, never argv/env or `open <URL>`.
- Bootstrap page uses no-store external JS; before any network request it does
  `history.replaceState(null, "", "/bootstrap")` to clear the fragment.
- `POST /api/local/bootstrap` validates constant-time hash, TTL, single use,
  instance/port binding, Host/Origin/Sec-Fetch-Site, JSON content type.
- Nonce is destroyed on success/failure/expiry/replay. Failure does not reveal
  whether the nonce existed.
- Bootstrap POST is the only CSRF-exempt mutation; hard-coded and tested.
- Bounded rate limit (e.g. 5/60s per instance) returns 429 without leaking
  nonce state.

### 5.3 Session and cookie

- 32-byte CSPRNG session id, server memory only; Core restart invalidates all.
- Cookie name `neral_session` or `__Host-neral_session`; host-only, `Path=/`,
  `HttpOnly`, `SameSite=Strict`.
- `Secure`/`__Host-` matrix varies by browser; Safari fallback is explicit and
  disclosed, never silent.
- Cookie is host-scoped, not port-scoped; cross-port behavior must be tested
  and explained (CSRF/Origin still required).
- Session TTL bounded; `neral reset-session` rotates session + CSRF and
  invalidates old tokens.
- Client-provided session ids are rejected; no fixation.

### 5.4 CSRF / Origin / headers

- All `POST/PUT/PATCH/DELETE` require `X-Neral-CSRF`, session-bound,
  constant-time compare.
- `GET /api/local/session` returns the CSRF token; client keeps it in memory
  only.
- Origin, when present, must exactly equal the instance origin; `null`/other
  origins rejected.
- `Sec-Fetch-Site`, when present, allows only `same-origin`/`none`.
- Mutation Content-Type must be `application/json`; simple forms rejected
  (415/403).
- No CORS headers; no `Access-Control-Allow-Origin`; OPTIONS does not enter
  business routes.
- Unknown methods 405; TRACE disabled; WebSocket upgrade 426/403, never 101.
- SSE requires session + Host/Origin; hostile origin receives no data.

### 5.5 Headers

Required on HTML/API:

- CSP with no inline script; `frame-ancestors 'none'`;
- `X-Frame-Options: DENY`;
- `X-Content-Type-Options: nosniff`;
- `Referrer-Policy: no-referrer`;
- COOP same-origin, CORP same-origin;
- no-store for HTML/API, immutable only for hashed assets.

## 6. C check matrix

Class: 38 REQUIRED + 2 OUT_OF_SCOPE_ASSERTION. C-08 and C-40 are REQUIRED.

| ID | Class | Expected |
|---|---|---|
| C-01 | REQUIRED | normal bootstrap 200 + cookie + CSRF; jump to `/pcos` |
| C-02 | REQUIRED | nonce replay 401; no second session |
| C-03 | REQUIRED | nonce expired 401 |
| C-04 | REQUIRED | nonce wrong instance/port 401 |
| C-05 | REQUIRED | fragment cleared; no nonce in URL/history |
| C-06 | REQUIRED | Referer contains no nonce |
| C-07 | REQUIRED | logs contain no nonce |
| C-08 | REQUIRED | crash artifact 0 nonce; otherwise temporary profile/IPC; no waiver |
| C-09 | REQUIRED | no-session GET API 401 JSON |
| C-10 | REQUIRED | bad Host 421 |
| C-11 | REQUIRED | wrong Host port 421 |
| C-12 | REQUIRED | malicious Origin 403 |
| C-13 | REQUIRED | mutation without Origin 403 |
| C-14 | REQUIRED | missing CSRF 403 |
| C-15 | REQUIRED | wrong CSRF 403 |
| C-16 | REQUIRED | cross-session CSRF 403 |
| C-17 | REQUIRED | text/plain POST 415 |
| C-18 | REQUIRED | malicious form POST 403/415; no mutation |
| C-19 | REQUIRED | cross-site GET no data/CORS blocked |
| C-20 | REQUIRED | no-cors fetch cannot read response |
| C-21 | REQUIRED | iframe embedding rejected |
| C-22 | REQUIRED | cross-source img/script no data |
| C-23 | REQUIRED | DNS rebinding 421 |
| C-24 | REQUIRED | cross-port cookie recorded; mutation still requires CSRF |
| C-25 | REQUIRED | double-instance cookies not shared |
| C-26 | REQUIRED | Core restart invalidates old cookie 401 |
| C-27 | REQUIRED | forged session cookie 401 |
| C-28 | REQUIRED | reset-session invalidates old session/CSRF |
| C-29 | REQUIRED | same-origin SSE receives 3 events |
| C-30 | REQUIRED | hostile SSE no data/403 |
| C-31 | REQUIRED | WebSocket upgrade 426/403; no 101 |
| C-32 | REQUIRED | OPTIONS/CORS no ACAO |
| C-33 | REQUIRED | CSP present; no inline-script violation |
| C-34 | REQUIRED | XFO/CORP/COOP correct |
| C-35 | REQUIRED | traversal 400/404; no Vault read |
| C-36 | REQUIRED | unknown `/api/*` JSON 404, not HTML |
| C-37 | REQUIRED | bootstrap rate limit 429; no nonce-state leak |
| C-38 | OUT_OF_SCOPE_ASSERTION | extension visibility disclosed; not PASS |
| C-39 | OUT_OF_SCOPE_ASSERTION | same-user process read disclosed; not PASS |
| C-40 | REQUIRED | leak scan 0 hits |

## 7. Browser matrix

Run at least Chrome, Safari, Firefox:

```text
Set-Cookie accepted?
Cookie sent on subsequent requests?
Cookie sent cross-port?
Cookie survives reload? Core restart?
History/Referer/crash artifact contain nonce?
iframe/img/script cross-origin result?
```

Record browser/version, Secure/fallback decision, and any Safari-specific
behavior. curl-only evidence is insufficient.

## 8. Evidence contract

```text
docs/evidence/phase0/C-security/<run-id>/
  manifest.json
  evidence-index.json
  hostile-suite.json
  cookie-matrix.md
  leaks.json
  threat-model-disclosures.md
  headers.txt
  browser-recordings/
  commands/
```

`hostile-suite.json` must cover every C-01..C-40 with class, request/response
summary, browser/version, and PASS/DISCLOSED status.

`leaks.json` must scan logs, access logs, browser history, crash artifacts,
Referer, argv/ps, Keychain, export/backup, and package contents. C-08/C-40
must be 0 hits. Key/nonce/session/CSRF hits are never waivable.


### 8.1 Evidence validator and candidate binding

C must provide a fail-closed evidence runner (e.g.
`poc/phase0/C-security/evidence_runner.py`) that enforces:

- exactly C-01..C-40, no duplicates;
- 38 REQUIRED checks all PASS;
- C-38/C-39 status `DISCLOSED`, never `PASS`;
- C-08/C-40 leak counts are 0;
- every check has at least one mandatory subcase with expected/observed;
- every artifact exists and its SHA-256/size matches;
- manifest and index candidate_sha agree;
- no post-evidence commit.

Mandatory subcase inventory must include at least:

- nonce: success, replay, expiry, wrong instance/port, fragment clear, argv/ps,
  Referer, logs, crash artifacts, rate limit;
- session: cookie attributes, Secure/fallback, cross-port, double instance,
  restart, fixation, reset-session;
- request guards: bad/missing Host, wrong port, malicious/null/missing Origin,
  Sec-Fetch-Site, missing/wrong/cross-session CSRF, content-type, form POST;
- browser: Chrome/Safari/Firefox cookie set/send/reload/restart, iframe,
  img/script, DNS rebinding, recordings;
- headers: CSP, XFO, COOP, CORP, nosniff, no CORS;
- leaks: logs, access log, history, crash, Referer, argv, Keychain,
  export/backup, package contents.

### 8.2 Preflight result

DeepSeek preflight of this packet: PASS after adding §8.1, mandatory
subcases, candidate binding, and commit subjects. C implementation remains
blocked until G-A is recorded.

## 9. Tasks and milestones

### C1 — Contract/preflight (this packet)

Start: G-A pending, packet authored.
Execute: preflight review of scope, checks, evidence, budgets.
End: `CONTRACT PREFLIGHT PASS`; no implementation yet.

### C2 — Nonce bootstrap and session

Start: G-A PASS + preflight PASS.
Execute: nonce generation/store/consume, launcher seam, bootstrap page,
session/cookie/CSRF, Host/Origin checks.
End: C-01..C-09, C-26..C-28 local tests; no leaks in logs/argv.

### C3 — Request hardening

Execute: Host/Origin/Sec-Fetch-Site, CSRF, content-type, CORS/OPTIONS,
frame/COOP/CORP, traversal, WS/SSE, rate limit.
End: C-10..C-25, C-29..C-37 PASS locally.

### C4 — Real-browser matrix

Execute: Chrome/Safari/Firefox cookie/Origin/iframe/DNS rebinding/cross-port
runs; recordings and cookie matrix.
End: browser matrix complete; Safari fallback explicitly recorded.

### C5 — Leak scan and hostile suite

Execute: full leak scans, hostile suite, crash artifact inspection.
End: C-08/C-40 0 hits; C-38/C-39 DISCLOSED.

### C6 — Evidence and result review

Execute: final C candidate, manifest/index, 38 REQUIRED PASS, 2 DISCLOSED.
End: `LOCAL-P0-C RESULT REVIEW PASS` (not G-C).

## 10. Git and commit budget

- Append-only; never amend/rebase/reset/delete.
- Branch from A final candidate.
- Planned commits: at most 8; corrective after first review: at most 3.
- Only milestone commits; no per-check/micro commits.
- No commit after final evidence generation.


### 10.1 Commit subjects

Use only these exact subjects, at most once each:

1. `chore: start LOCAL-P0-C localhost security PoC`
2. `feat: add LOCAL-P0-C nonce bootstrap`
3. `feat: add LOCAL-P0-C session csrf and request guards`
4. `feat: add LOCAL-P0-C browser launcher seam`
5. `test: add LOCAL-P0-C browser hostile suite`
6. `test: add LOCAL-P0-C leak scan`
7. `test: finalize LOCAL-P0-C evidence candidate`

## 11. Stop conditions

Stop and report, without weakening security:

- Safari/Chrome cannot establish a usable session;
- nonce cannot be delivered without leakage;
- exact Host/Origin validation cannot be achieved;
- a remote page/LAN/other user can access Vault;
- C-08/C-40 leak hits;
- G-A is not PASS.

Any disabling of CSRF/Origin to make tests pass is FAIL.

## 12. Completion boundary

C PASS does not grant G-C, Phase 0, Owner product acceptance, or release. G-C is
a later Gate decision. If C passes, B packaging may begin under its own packet.
