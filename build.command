#!/bin/bash
# LOCAL-P1-PACKAGING-01 (OD-P1-PACKAGING-01) — release packaging
# orchestrator. Double-clickable from Finder (repo root derived from
# this script's location) and runnable from a terminal.
#
# Produces LOCAL artifacts ONLY (OD decision 1):
#   dist/NeralLocal.app                     — dependency-free app bundle
#   dist/NeralLocal-<version>-arm64.dmg     — drag-to-Applications image
#   dist/release-kit-<version>/             — upload-ready kit:
#       .dmg + .app.zip + SHA256SUMS + RELEASE_NOTES.md
#       + upload-commands.txt (NOT executed here — remote/push/tag/
#         GitHub Release are unauthorized by OD-P1-PACKAGING-01 and
#         need the Owner's separate decision)
#
# The heavy lifting reuses the committed P0-B pipeline:
#   packaging/build.py  (arm64 fail-closed PyInstaller onedir +
#                        SHA256SUMS + CycloneDX SBOM receipt)
# The bundled web UI is rebuilt fresh each run. ZERO provider calls;
# the app's first double-click opens the S6 loopback onboarding in
# the browser (no TTY input anywhere on that path).
#
# Usage: double-click, or run  ./build.command  [output-dir]
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
VERSION="${NERAL_APP_VERSION:-0.2.0-p1}"
OUT="${1:-$REPO/dist}"

say() { printf '\n== %s\n' "$*"; }

say "env checks"
if [ "$(uname -s)" != "Darwin" ] || [ "$(uname -m)" != "arm64" ]; then
  echo "FAIL: this packaging path is arm64-macOS only (got $(uname -s) $(uname -m))" >&2
  exit 1
fi
if [ ! -x "$REPO/.venv/bin/python" ]; then
  echo "FAIL: $REPO/.venv missing — run 'uv sync --frozen' in the repo first" >&2
  exit 1
fi
if ! command -v node > /dev/null; then
  echo "FAIL: node not found on PATH — the web UI build needs it" >&2
  exit 1
fi

say "web UI build (apps/web -> dist)"
(cd "$REPO/apps/web" && npm run build)

say "PyInstaller onedir (packaging/build.py, version $VERSION)"
export NERAL_APP_VERSION="$VERSION"
"$REPO/.venv/bin/python" "$REPO/packaging/build.py"

ONEDIR="$OUT/neral-local-$VERSION-arm64"
[ -d "$ONEDIR" ] || { echo "FAIL: onedir artifact missing: $ONEDIR" >&2; exit 1; }

say "assemble NeralLocal.app"
APP="$OUT/NeralLocal.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$REPO/packaging/app/Info.plist" "$APP/Contents/Info.plist"
sed -e "s/@VERSION@/$VERSION/g" -i '' "$APP/Contents/Info.plist"
# LAYOUT (5th iteration — bundle-mode bootloader discovered on the
# 4th: once the exe lives under .app/Contents/MacOS, the PyInstaller
# bootloader looks for libpython in Contents/Frameworks and IGNORES
# an _internal sibling). Final arrangement:
# - CFBundleExecutable = the REAL frozen Mach-O (a script executable
#   intermittently stalls at exec — AMFI check);
# - the onedir's _internal (deps + bundled web dist + version marker)
#   lives under Contents/Resources/_internal, which PASSES the code-
#   signing resource seal (Contents/MacOS subcomponents do not — data
#   files and *.dist-info dirs fail it);
# - Contents/Frameworks is an ATOMIC-STYLE symlink to
#   Resources/_internal so the bundle-mode bootloader finds libpython
#   exactly where the .app convention expects it (_MEIPASS then
#   resolves to Frameworks, where the spec's datas were placed).
cp "$ONEDIR/neral" "$APP/Contents/MacOS/NeralLocal"
chmod +x "$APP/Contents/MacOS/NeralLocal"
cp -R "$ONEDIR/_internal" "$APP/Contents/Resources/_internal"
# relative to Contents/ (the symlink's directory), NOT the bundle root
ln -s Resources/_internal "$APP/Contents/Frameworks"
# ad-hoc sign: the real Mach-O FIRST, then the outer bundle.
codesign --force --sign - "$APP/Contents/MacOS/NeralLocal"
codesign --force --sign - "$APP"

say "DMG"
DMG="$OUT/NeralLocal-$VERSION-arm64.dmg"
rm -f "$DMG"
hdiutil create -quiet -volname "Neral Local" -srcfolder "$APP" -ov -format UDZO "$DMG"

say "upload-ready kit (dist/release-kit-$VERSION)"
KIT="$OUT/release-kit-$VERSION"
rm -rf "$KIT"
mkdir -p "$KIT"
cp "$DMG" "$KIT/"
(cd "$OUT" && zip -q -r -y "$KIT/NeralLocal-$VERSION-arm64.app.zip" NeralLocal.app)
(cd "$KIT" && shasum -a 256 "NeralLocal-$VERSION-arm64.dmg" "NeralLocal-$VERSION-arm64.app.zip" > SHA256SUMS)
cat > "$KIT/RELEASE_NOTES.md" <<NOTES
# Neral Local $VERSION (macOS arm64)

Dependency-free standalone app: download, drag to Applications,
double-click. The first launch opens the setup page in your browser
(provider key stays in your macOS Keychain); after setup the local
app opens in the browser too. No Python, Node, or other runtime is
required on this install form.

Developers: clone this repository and run from source instead —
see the repository README ("Run from source").

## Verify the download

    shasum -a 256 -c SHA256SUMS

## First launch (macOS Gatekeeper)

This build is ad-hoc signed (not notarized). macOS may warn on the
first open: right-click the app and choose "Open", or run
    xattr -d com.apple.quarantine NeralLocal.app
once. The app may also ask Keychain permission when storing your
provider key — that is expected.

## What is inside

- Frozen Python runtime + the local analysis Core
- The production web UI, bundled
- ZERO provider calls are made by the packaging pipeline; your key
  is used only when YOU run an analysis, and stays in your Keychain.
NOTES
cat > "$KIT/upload-commands.txt" <<UPLOAD
# GitHub Release upload commands — NOT executed by build.command.
#
# OD-P1-PACKAGING-01 decision 1: creating a git remote, pushing,
# tagging, or publishing a GitHub Release is NOT authorized by the
# packaging round. This kit is upload-READY only; publishing requires
# the Owner's separate decision AND a governance validator change
# (the repository currently enforces an empty remote list).
#
# Once the Owner authorizes a remote/repository:
#   gh auth status
#   git remote add origin <OWNER-CHOSEN-URL>
#   git push origin poc/cap-capacity          # or a release branch/tag
#   gh release create v$VERSION \
#     NeralLocal-$VERSION-arm64.dmg \
#     NeralLocal-$VERSION-arm64.app.zip \
#     SHA256SUMS \
#     --title "Neral Local $VERSION (macOS arm64)" \
#     --notes-file RELEASE_NOTES.md --draft
UPLOAD

say "done"
printf 'app : %s\n' "$APP"
printf 'dmg : %s\n' "$DMG"
printf 'kit : %s\n' "$KIT"
(cd "$KIT" && cat SHA256SUMS)
