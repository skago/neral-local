# Evidence

Raw runs are written to `docs/evidence/runs/<task>/<run_id>/` and are gitignored.
Each run must bind to a real candidate commit and use
`evidence_schema_version = 1`.

The `runs/` directory is intentionally not tracked. Accepted evidence sealing is a
later task; bootstrap evidence is for independent review.
