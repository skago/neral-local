# LOCAL-P0-A Owner Inputs Required to Close M4/M5/M6

Everything local is complete. Two external inputs are missing. This file is the
exact unblock checklist.

## 1. A-16 — independent visual baseline or Owner WAIVED

### Option A: provide an independent baseline directory

Acceptable sources:

- a fixed-commit Cloud build/export captured with controlled synthetic data;
- an archived, approved product/design baseline with source commit, date,
  browser, viewport, theme, and locale.

Place it at:

```text
docs/evidence/phase0/A-web/baseline/
```

It must contain PNGs named to match the candidate set produced by
`visual_capture.mjs` (relative paths must match). Do not use the Local
screenshots as the baseline.

Then run:

```text
python poc/phase0/A-web/visual_compare.py \
  --baseline docs/evidence/phase0/A-web/baseline \
  --candidate docs/evidence/phase0/A-web/visual \
  --out docs/evidence/phase0/A-web/visual/visual-diff.json
```

Every changed image must be explained in the A-16 artifact. The comparator
does not auto-PASS A-16.

### Option B: Owner WAIVED

Create, in the final evidence run directory:

```text
owner-waiver.json
```

with:

```json
{
  "approved": true,
  "approved_by": "Owner",
  "scope": "A-16 visual differences only",
  "rationale": "Explicit Owner decision after reviewing candidate and baseline/diff",
  "date": "YYYY-MM-DD"
}
```

A-16 WAIVED cannot cover behavior, security, data, accessibility, route, or i18n
defects.

## 2. PR-5 — clean arm64 Mac evidence

Required machine properties:

- clean arm64 Mac;
- no user-installed Node;
- no user-installed Python;
- no system/CLT Python used by the product;
- thin harness (unsigned, local-only) can start the E Core and reach at least
  `analysis_ready`.

Capture under the final evidence run:

```text
artifacts/clean-mac/
  machine.txt          # hardware model, arch, macOS version
  path.txt             # PATH
  node-python-absence.txt
  process-tree.txt
  listeners.txt        # must show no 3000/5173/5432/6379
  hashes.txt           # harness/core/dist hashes
  commands.log
  stdout-stderr.log
  recording.mov        # or equivalent
```

The clean-Mac proof must not be faked with PATH sanitization on the normal
development machine.

## 3. After both inputs exist

Follow:

```text
docs/roadmap/NERAL_LOCAL_P0_A_EVIDENCE_RUNBOOK.md
```

Assemble `results.json`, run:

```text
python poc/phase0/A-web/evidence_builder.py --run <run-dir>
python poc/phase0/A-web/evidence_runner.py --validate <run-dir>
```

Then freeze evidence, no commit after evidence generation, and start
`LOCAL-P0-A RESULT REVIEW`.

Never claim G-A, Phase 0, Owner product acceptance, or release from this
document.
