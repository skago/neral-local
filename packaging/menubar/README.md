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

The repository root is derived from the `.app` bundle location (the
bundle is three levels below the repo root, i.e. built and run IN PLACE
at `<repo>/packaging/menubar/`) — no hardcoded absolute paths.

## Build

```bash
packaging/menubar/build.sh
```

Requires Xcode command-line tools (Apple Swift 6.x). Output:
`packaging/menubar/NeralLocalMenuBar.app` (a gitignored build artifact;
ad-hoc signed for local runs only).

## Run / install (supported way)

The app MUST run in place inside the repository — the bundle location is
how it finds `<repo>/.venv` and the repo root. The supported flow:

1. Build (above).
2. Run it: `open packaging/menubar/NeralLocalMenuBar.app` (or click it
   via Spotlight — it is indexed in place).
3. Optional autostart: System Settings → General → Login Items → "+"
   and select the in-repo bundle
   `packaging/menubar/NeralLocalMenuBar.app`.

This app is LSUIElement: **no Dock icon, no window**. The only surface
is the brain icon in the top-right menu bar (it can sit behind the
notch or inside the » overflow when the bar is crowded). Clicking the
app again while it runs (Spotlight / Finder / `open`) shows an
"already running" reminder instead of opening a second copy.

## NOT supported: dragging the .app to /Applications

Moving the bundle to `/Applications` (or anywhere outside
`<repo>/packaging/menubar/`) breaks the repo-root derivation and the
launcher cannot find `<repo>/.venv`. Do not relocate the bundle. A
relocatable design (repo discovery via a config file or first-run
picker) is a separate, dedicated change — it has not been designed or
approved in this slice.
