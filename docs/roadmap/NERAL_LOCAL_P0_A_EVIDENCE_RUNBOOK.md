# LOCAL-P0-A Evidence Runbook

This runbook is the executable procedure for M6. It does not change the A
contract; it only describes how to freeze a final evidence run without
fabrication.

## Preconditions

All must hold:

1. `poc/a-static-ui` is the final candidate and worktree is clean.
2. A-16 has an **independent** visual baseline directory, or the Owner has
   approved a WAIVED decision.
3. PR-5 clean arm64 Mac evidence is available (A-17/A-18 final).
4. M2/M3/M4/M5 local evidence exists and is reproducible.
5. No commit will follow evidence generation.

If any precondition is missing, stop. Do not generate a PASS manifest.

## Evidence run layout

```text
docs/evidence/phase0/A-web/<run-id>/
  results.json                  # input for the builder
  manifest.json                 # generated
  evidence-index.json           # generated
  owner-waiver.json             # optional; only for A-16 WAIVED
  artifacts/                    # command logs, traces, screenshots, clean-Mac
```

All paths in `results.json` are relative to the run root.

## results.json shape

```json
{
  "run_id": "<UTC run id>",
  "checks": [
    {
      "id": "A-01",
      "status": "PASS",
      "expected": "npm ci + vite build exit 0",
      "observed": "exit 0; dist manifest present",
      "artifacts": ["artifacts/A-01-build.log"],
      "mandatory_subcases": [
        {"name": "clean-install", "status": "PASS", "expected": "exit 0", "observed": "exit 0"}
      ]
    }
  ]
}
```

Required check IDs (25 total):

```text
A-01..A-14, A-15a..A-15h, A-16, A-17, A-18
```

`A-16` is the only EXCEPTION_ELIGIBLE check; all others are REQUIRED.

## Owner WAIVED for A-16

Only if the Owner explicitly waives explained visual differences:

```json
{
  "approved": true,
  "approved_by": "Owner",
  "scope": "A-16 visual differences only",
  "rationale": "...",
  "date": "YYYY-MM-DD"
}
```

A-16 WAIVED must not cover behavior, security, data, accessibility, route, or
i18n defects.

## Procedure

1. Build and run the local checks:

```text
npm ci
npm run build --workspace @neral/local-web
make check
```

2. Run A-13/A-14:

```text
node poc/phase0/A-web/e2e_journey.mjs <port>
node poc/phase0/A-web/e2e_locales.mjs <port>
node poc/phase0/A-web/e2e_resilience.mjs <port>
```

3. Capture candidate screenshots:

```text
node poc/phase0/A-web/visual_capture.mjs <port>
```

4. Compare against the independent baseline:

```text
python poc/phase0/A-web/visual_compare.py \
  --baseline <baseline-dir> \
  --candidate docs/evidence/phase0/A-web/visual \
  --out <run>/artifacts/visual-diff.json
```

Every changed image must be explained, or A-16 must have an Owner waiver.
The comparator never auto-PASSes A-16.

5. Run M5 local proof:

```text
python poc/phase0/A-web/m5_process_proof.py
```

6. On the PR-5 clean arm64 Mac, run the thin harness and capture the required
   machine/process/port/binary evidence. Attach it to A-17/A-18.

7. Assemble `results.json` with exact statuses and mandatory subcases.

8. Generate and validate:

```text
python poc/phase0/A-web/evidence_builder.py --run <run-dir>
python poc/phase0/A-web/evidence_runner.py --validate <run-dir>
```

Builder must report PASS; validator must report:

```text
PASS: A evidence run validated
```

9. Freeze: no commit after evidence generation. Record the run id and hashes
   in the handoff.

## Fail-closed rules

- Any REQUIRED check not PASS → no final evidence.
- A-16 not PASS and no approved WAIVED → no final evidence.
- Missing subcase, artifact, hash mismatch, candidate mismatch → fail.
- Clean-Mac absent → A-17/A-18 final cannot pass; local proof is not enough.
- Never self-baseline A-16.
- Never claim G-A, Phase 0, Owner product acceptance, or release.
