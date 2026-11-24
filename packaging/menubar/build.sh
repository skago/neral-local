#!/bin/bash
# LOCAL-P1-MVP S7 (OD-P1-LOCAL-03): build the Neral Local menu-bar
# launcher .app with swiftc. Run from anywhere:
#   packaging/menubar/build.sh
# Output: packaging/menubar/NeralLocalMenuBar.app (a gitignored build
# artifact).
set -euo pipefail
cd "$(dirname "$0")"

APP="NeralLocalMenuBar.app"
mkdir -p "$APP/Contents/MacOS"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Neral Local</string>
  <key>CFBundleDisplayName</key><string>Neral Local</string>
  <key>CFBundleIdentifier</key><string>local.neral.menubar</string>
  <key>CFBundleExecutable</key><string>NeralLocalMenuBar</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
</dict>
</plist>
PLIST

# -parse-as-library: the file uses @main instead of top-level statements
swiftc -O -parse-as-library -o "$APP/Contents/MacOS/NeralLocalMenuBar" \
  NeralLocalMenuBar.swift
codesign --force -s - "$APP"

echo "Built: $(pwd)/$APP"
echo "Install: drag $APP to /Applications (or add it to Login Items)."
