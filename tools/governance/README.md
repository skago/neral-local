# Governance tools

Local validators for structure, schemas, boundaries, and secret scanning. These
are bootstrap/governance tools, not product runtime code.

`validate_schemas.py` exercises every schema fixture (positive and negative,
including the plan-like Phase 0 §9.1/§9.2 contract examples) and validates any
actual evidence envelopes found under `docs/evidence/runs/`.
