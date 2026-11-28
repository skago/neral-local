# Neral Local

Neral Local is the local-first macOS product line: a personal
analysis workspace whose Core runs entirely on your machine, with a
local web UI and a by-provider API key that never leaves your
Mac (protected local file, OD-P1-KEYSTORE-01).

## Two installation forms

1. **Non-technical users (zero setup):** build (or download, once a
   release is published) `NeralLocal.app` and double-click it. The
   first launch opens a local setup page in your browser (your
   provider key is saved to a protected local file), then the app
   opens in the browser. No Python, Node, or other runtime is
   required on this form.

   Build it yourself (arm64 macOS, one command from the repo root):

       ./build.command

   Outputs land in `dist/`: `NeralLocal.app`, a `.dmg`, and
   `dist/release-kit-*/` — an upload-ready kit (checksums, release
   notes draft, and the exact `gh` upload commands). Publishing to a
   GitHub Release is a separate, Owner-governed decision: this
   repository intentionally keeps NO git remote, and the packaging
   round does not create one (OD-P1-PACKAGING-01).

2. **Developers (clone and run):**

       uv sync --frozen          # Python 3.12 venv
       (cd apps/web && npm ci && npm run build)   # web UI
       uv run --frozen neral     # bare entry: setup -> start

   `neral` with no subcommand opens the local setup page when the
   Vault or provider is unconfigured, then starts the Core.

## Status and governance

The authoritative plans are in `docs/roadmap/`, the program state in
`docs/governance/PROGRAM_STATE.md`, and Owner decisions in
`docs/governance/OWNER_DECISIONS.md`. The repository is governed:
append-only history with allowlisted commit subjects, mechanical
evidence validation, and no remote/push/release without explicit
Owner authorization.
