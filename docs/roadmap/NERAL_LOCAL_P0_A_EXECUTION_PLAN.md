# Neral Local `LOCAL-P0-A` Execution Plan

## Status

```text
Phase:        M2 — real Decision/Outcome/Review journey
Candidate:    poc/a-static-ui
Baseline:     9ea9953dcfddc3e448c15d1c20614329cf31e7cd
Old history:  18 append-only A commits, frozen
G-A:          NOT_PASSED
Phase 0:      NOT_PASSED
```

This file is the live execution plan. The task contract remains
`NERAL_LOCAL_P0_A_ZCODE_TASK_PACKET.md`. This plan controls sequencing,
milestones, Owner validation, and commit cadence.

## Commit policy

The previous 18 A commits are retained as candidate history and must not be
amended, rebased, reset, or deleted. They are not a precedent for future
cadence.

Only these commits are allowed from now on:

1. one milestone commit when the milestone is demonstrably complete; and
2. one evidence/finalize commit after the final candidate is frozen.

No commit is allowed for:

- a single field mapping;
- a single route;
- a single bug fix discovered during the same milestone;
- a WIP checkpoint;
- duplicated subjects;
- an intermediate state that the Owner cannot verify.

A milestone commit must include its code, tests, and any required docs, and
must pass `make check`. Work remains in the working tree until the milestone
is green.

## Milestones

### M2 — Real journey

Start:

- real HomePage and DecisionWorkspace are integrated;
- Decision and Outcome have been exercised once.

Execute:

- complete Decision → Outcome → Review;
- correct all projection/readback mismatches;
- deep-link refresh preserves state;
- invalid workspace shows Local not-found;
- no console error and no unexpected 4xx.

End / Owner demo:

- Home → Decision → Analysis → Decision → Outcome → Review is reproducible;
- refresh and direct deep link work;
- Owner can verify the journey in a browser.

### M3 — A-15 i18n contract

Start: M2 owner demo accepted.

Execute: A-15a..h static, dynamic, fallback, namespace, parity, runtime capture,
and unsupported-API failure.

End: all A-15 checks have machine evidence; zero missing keys/params.

### M4 — Playwright and visual

Start: M2 and M3 complete.

Execute: A-13/A-14 at 390x844 and 1440x900; light/dark/system;
en/zh-CN/zh-TW; refresh/history/offline; independent visual baseline and A-16.

End: A-13/A-14 PASS; A-16 PASS or Owner-approved WAIVED.

### M5 — Runtime and clean Mac

Start: M4 complete.

Execute: no Node/DB/Redis process; no 3000/5173/5432/6379 listeners;
thin harness on the PR-5 clean arm64 Mac with machine/process/port/binary
evidence.

End: A-17/A-18 PASS and PR-5 evidence complete.

### M6 — Evidence

Start: M2-M5 complete and candidate frozen.

Execute: final manifest/index; 24 REQUIRED checks; A-16; command logs;
screenshots/traces; extraction manifest; candidate binding; no post-evidence
commit.

End: evidence validator PASS; candidate/evidence bound.

### M7 — Result review

Start: M6 complete.

Execute: DeepSeek independent result review.

End: `LOCAL-P0-A RESULT REVIEW PASS` or FAIL with findings. This is not G-A.

## Repository split

A remains in `neral-local` until M7 because it shares the E Core/Vault/runtime
seam. After A result review PASS and G-A engineering decision, create a separate
Local product repository and migrate only the A candidate, extraction
provenance, and evidence. The Cloud repository remains read-only.

## Stop conditions

Stop and report, without expanding scope:

- a required product/security/data decision would change;
- the candidate or evidence cannot be bound;
- a REQUIRED check is FAIL/BLOCKED/NOT_RUN at candidate freeze;
- clean-Mac proof is unavailable at M5;
- a new commit would exceed the agreed milestone cadence.

G-A, Phase 0, Owner product acceptance, and release are never implied by this
plan.
