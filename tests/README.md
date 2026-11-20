# Tests

Repository-level governance tests live in `tests/governance/`; schema fixtures
live in `tests/fixtures/evidence/`. No product test exists yet.

Fixture intent: positive fixtures (including the plan-like manifest/gate
examples built from Phase 0 §9.1/§9.2) must validate against the schemas;
`invalid-*` fixtures each remove exactly one contract element and must fail.

__zcode_status=$?
if [ "$__zcode_status" -eq 0 ]; then pwd -P > '/var/folders/c_/_19zc6c522v1ccrzvwvspzcr0000gn/T/zcode-f1ad23b1-2cf7-4907-b55c-b6fc6b7b86dd-cwd'; fi
exit "$__zcode_status"