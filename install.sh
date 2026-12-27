#!/bin/zsh
# Installs or updates WA Backup on this Mac: the engine, and an app in your Applications folder.
set -euo pipefail
cd "${0:A:h}"

ENGINE="$HOME/Library/Application Support/WA Backup/engine"
APP="$HOME/Applications/WA Backup.app"

command -v uv >/dev/null || { echo "Install uv first: brew install uv"; exit 1; }
command -v ffmpeg >/dev/null || { echo "Install ffmpeg first: brew install ffmpeg"; exit 1; }
xcrun --find swiftc >/dev/null || { echo "Install Apple's command line tools first: xcode-select --install"; exit 1; }

echo "Installing the backup engine"
mkdir -p "$ENGINE"
cp mac/*.py mac/*.sh mac/requirements.txt "$ENGINE/"
[[ -x "$ENGINE/.venv/bin/python" ]] || uv venv -q --python 3.12 "$ENGINE/.venv"
uv pip install -q --python "$ENGINE/.venv/bin/python" -r "$ENGINE/requirements.txt"

echo "Building the app"
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
BUNDLE="$BUILD/WA Backup.app/Contents"
mkdir -p "$BUNDLE/MacOS" "$BUNDLE/Resources" "$BUILD/icon.iconset"
swiftc -O -parse-as-library -target "$(uname -m)-apple-macos14" -o "$BUNDLE/MacOS/WABackup" mac/app/WABackup.swift
for size in 16 32 128 256 512; do
  sips -z $size $size app/public/icon-512.png --out "$BUILD/icon.iconset/icon_${size}x${size}.png" >/dev/null
done
iconutil -c icns "$BUILD/icon.iconset" -o "$BUNDLE/Resources/icon.icns"
cat > "$BUNDLE/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>app.wabackup.mac</string>
  <key>CFBundleName</key><string>WA Backup</string>
  <key>CFBundleExecutable</key><string>WABackup</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>NSRemovableVolumesUsageDescription</key><string>Your WhatsApp archive is kept on an external disk.</string>
</dict></plist>
EOF
codesign --force --sign - "$BUILD/WA Backup.app" 2>/dev/null

mkdir -p "$HOME/Applications"
rm -rf "$APP"
mv "$BUILD/WA Backup.app" "$APP"
echo "Done. Open it from $APP"
