UV ?= uv
PY := PYTHONPATH=. $(UV) run --frozen python

.PHONY: help check validate-structure validate-schemas test lint-boundaries scan-secrets

help:
	@printf '%s\n' \
		'make check               Run all five governance checks in fixed order' \
		'make validate-structure  Validate canonical paths, roadmap hashes, branch, and no remote' \
		'make validate-schemas    Validate schemas and positive/negative fixtures' \
		'make test                Run governance tests' \
		'make lint-boundaries     Reject product/runtime/Cloud boundary violations' \
		'make scan-secrets        Scan non-documentation files for secrets'

check: validate-structure validate-schemas test lint-boundaries scan-secrets

validate-structure:
	$(PY) tools/governance/validate_structure.py

validate-schemas:
	$(PY) tools/governance/validate_schemas.py

test:
	PYTHONPATH=. $(UV) run --frozen pytest -q

lint-boundaries:
	$(PY) tools/governance/check_boundaries.py

scan-secrets:
	$(PY) tools/governance/scan_secrets.py
