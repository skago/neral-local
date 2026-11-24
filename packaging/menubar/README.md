# Neral Local menu-bar launcher (S7 / OD-P1-LOCAL-03)

A macOS menu-bar app (Swift, built with `swiftc` — no new Python
dependency) as the visual entry point for the local self-use MVP:

- **Setup / Start Neral Local** — launches the repository venv Python
  (`<repo>/.venv/bin/python -m apps.cli.neral_cli.main`, the
  no-subcommand entry) in the background with `PYTHONPATH=<repo>`; it
  opens the loopback onboarding page when the Vault or provider is
  unready, or the main app when ready (OD-P1-LOCAL-02).
- **Open Neral Local** — reads the Core descriptor at
  `~/Library/Application Support/Neral Local/runtime/instance.json`
  (`pid` / `port` / `instance_id`) and opens
  `http://<instance_id>.localhost:<port>/` in your default browser; a
  "not running" alert appears when no instance exists.
- **Quit** — SIGTERMs the spawned CLI/Core process (if any), then exits.

The repository root is derived from the `.app` bundle location (the app
must live under `<repo>/packaging/menubar/` after building, or be moved
together with the repo layout) — no hardcoded absolute paths.

## Build

```bash
packaging/menubar/build.sh
```

Requires Xcode command-line tools (Apple Swift 6.x). Output:
`packaging/menubar/NeralLocalMenuBar.app` (a gitignored build artifact;
ad-hoc signed for local runs only).

## Install

- Drag `packaging/menubar/NeralLocalMenuBar.app` to `/Applications`
  (if moved there, keep it inside a checkout at the same relative repo
  location, or symlink the repo path), **or**
- Add it to Login Items: System Settings → General → Login Items →
  "+" and select the app.

The brain icon appears in the menu bar (LSUIElement — no Dock icon, no
main window).

## Notes

- The launcher is a packaging/launch artifact (OD-P1-LOCAL-03): not a
  release requirement, not a Gate change, and not part of the packaged
  Homebrew artifact.
- First launch may prompt for Gatekeeper because of the ad-hoc
  signature — right-click → Open once, or rebuild locally.
