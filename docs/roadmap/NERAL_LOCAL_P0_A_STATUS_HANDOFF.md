# LOCAL-P0-A Status Handoff

## Snapshot

```text
Branch:  poc/a-static-ui
HEAD:    8b95b2ee459ee0a5e7140febbaf0c9b0ab970197
G-A:     NOT_PASSED
Phase 0: NOT_PASSED
```

This handoff records the exact state reached before the external A-16 / PR-5
inputs were available. It does not claim A PASS.

## Completed

```text
E / G-E                          DONE
A M2 real journey                DONE
A M3 A-15 i18n                   DONE
A M4 A-13/A-14                   DONE
A M4 A-16 candidate capture      DONE
A M5 A-17/A-18 local proof       DONE
A M6 builder/validator/runbook   DONE
A M6 dry-run fail-closed         DONE
POC fixture out of prod Core     DONE
```

Verified behavior:

- real `HomePage` / `DecisionWorkspace`;
- Home → Decision → Analysis → Decision → Outcome → Review;
- locales en / zh-CN / zh-TW;
- viewports 390x844 / 1440x900;
- themes light / dark;
- deep-link refresh, invalid id, back/forward, degraded API;
- 0 console/page error on the main journey.

## Evidence (raw, gitignored)

```text
42681b00945bcc06377e4b5b18d2149c1d09f1c350fb21bdb841898ea573ad99  docs/evidence/phase0/A-web/a13-a14-journey.json
bea8e9fb9dede71917c188c3ca7389274c8a3cbe3d885f799be2cf44332b3402  docs/evidence/phase0/A-web/a13-locales-journey.json
3c843289991658ab7ea4a24f34fe94793a96a0db64de5111d418219556fdf7b5  docs/evidence/phase0/A-web/a13-resilience.json
3025836c7fe5a4e357f66f2b05ad1cf1972d0da31f968349142971fcb4152106  docs/evidence/phase0/A-web/i18n-shim-report.json
0eb99e77f04eee13e76743e040e6e6e387ce03bdc2af7ca0f89ccabe58b1587e  docs/evidence/phase0/A-web/m5-process-proof.json
docs/evidence/phase0/A-web/visual/     24 candidate PNGs + candidate manifest
```

Tooling:

```text
poc/phase0/A-web/thin_harness.py
poc/phase0/A-web/m5_process_proof.py
poc/phase0/A-web/e2e_journey.mjs
poc/phase0/A-web/e2e_locales.mjs
poc/phase0/A-web/e2e_resilience.mjs
poc/phase0/A-web/visual_capture.mjs
poc/phase0/A-web/visual_compare.py
poc/phase0/A-web/evidence_builder.py
poc/phase0/A-web/evidence_runner.py
```

## External blockers

### A-16

Needs an independent visual baseline directory, or an explicit Owner WAIVED
decision limited to visual differences. Candidate screenshots alone are not a
baseline.

### PR-5

Needs a clean arm64 Mac to run the thin harness and capture machine/process/
port/hash/stdout-stderr/recording evidence for A-17/A-18. Local proof is not
clean-Mac proof.

## Next action

Provide the two inputs, then follow:

```text
docs/roadmap/NERAL_LOCAL_P0_A_OWNER_INPUTS.md
docs/roadmap/NERAL_LOCAL_P0_A_EVIDENCE_RUNBOOK.md
```

Then freeze M6 evidence and start M7 result review. Never claim G-A, Phase 0,
Owner product acceptance, or release from this handoff.
