# Tests

Repository-level governance tests live in `tests/governance/`; schema fixtures
live in `tests/fixtures/evidence/`. No product test exists yet.

Fixture intent: positive fixtures (including the plan-like manifest/gate
examples built from Phase 0 §9.1/§9.2) must validate against the schemas;
`invalid-*` fixtures each remove exactly one contract element and must fail.

Evidence integrity: `tests/governance/test_bootstrap.py` also covers the
actual-run integrity validator (artifact run-relative resolution, hash and
size matching, command stdout/stderr presence, the failed-evidence registry,
and this file's own hygiene).
