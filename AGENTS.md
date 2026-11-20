# Neral Local Agent Rules

This repository is the Neral Local product line. It is not the Cloud/SaaS
repository and does not contain Cloud auth, billing, admin, monitoring, or
private operations code.

## Boundaries

- The Cloud/SaaS repository is a read-only input from this repository; never
  copy its source, history, fixtures, secrets, screenshots, build artifacts, or
  private configuration.
- `LOCAL-BOOT-01` establishes governance and tooling only; it must not implement
  product behavior.
- ZCode is the only implementation role. Codex and DeepSeek do not write product
  or PoC implementation code.
- Do not create a public remote, push, tag, release, Homebrew tap, or deploy
  without explicit Owner authorization.
- Do not call real providers, Ollama, or produce costs without explicit approval.
- Keep all evidence under `docs/evidence/runs/` (gitignored) and bind it to a
  real candidate commit.
- Use the compatibility matrix and governance documents for release decisions;
  do not infer approval from a local build or test pass.
