#!/bin/zsh
# Installs or updates My Attic on this Mac: the engine, and an app in your Applications folder.
set -euo pipefail
cd "${0:A:h}"

ENGINE="$HOME/Library/Application Support/WA Backup/engine"
APP="$HOME/Applications/My Attic.app"

command -v uv >/dev/null || { echo "Install uv first: brew install uv"; exit 1; }
xcrun --find swiftc >/dev/null || { echo "Install Apple's command line tools first: xcode-select --install"; exit 1; }

echo "Installing the backup engine"
mkdir -p "$ENGINE"
cp mac/*.py mac/*.sh mac/requirements.txt "$ENGINE/"
[[ -x "$ENGINE/.venv/bin/python" ]] || uv venv -q --python 3.12 "$ENGINE/.venv"
uv pip install -q --python "$ENGINE/.venv/bin/python" -r "$ENGINE/requirements.txt"

echo "Building the document helper"
swiftc -O -target "$(uname -m)-apple-macos14" -o "$ENGINE/papers" mac/papers.swift

echo "Building the app"
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
BUNDLE="$BUILD/My Attic.app/Contents"
mkdir -p "$BUNDLE/MacOS" "$BUNDLE/Resources" "$BUILD/icon.iconset"
swiftc -O -parse-as-library -target "$(uname -m)-apple-macos14" -o "$BUNDLE/MacOS/MyAttic" mac/app/*.swift
for size in 16 32 128 256 512; do
  sips -z $size $size app/public/icon-512.png --out "$BUILD/icon.iconset/icon_${size}x${size}.png" >/dev/null
done
cp app/public/look-*.webp app/public/grain.png app/public/google-drive.png mac/app/MyAtticDisplay.ttf mac/app/words.tsv "$BUNDLE/Resources/"
for L in en es pt de it fr tr hi; do sed -n "s/^p[1-68]: /$L|/p" site/texts/$L.txt; done > "$BUNDLE/Resources/privacy.txt"      # the website's privacy policy, for reading inside the app
cp app/public/icon-512.png "$BUNDLE/Resources/icon-app.png"
iconutil -c icns "$BUILD/icon.iconset" -o "$BUNDLE/Resources/icon.icns"
CLIENT=$(sed -n 's/^GOOGLE_CLIENT *= *//p' iphone/ios/Google.xcconfig 2>/dev/null || true)      # sign-in in the app's own window; without it the guided setup asks in Terminal
sed "s/VERSION/$(<VERSION)/g; s/GOOGLE_CLIENT/${CLIENT:-missing}/g" mac/app/Info.plist > "$BUNDLE/Info.plist"
codesign --force --sign - "$BUILD/My Attic.app" 2>/dev/null

mkdir -p "$HOME/Applications"
rm -rf "$APP"
mv "$BUILD/My Attic.app" "$APP"
OLD="$HOME/Applications/WA Backup.app"            # the name before it became My Attic
[[ -d "$OLD" ]] && rm -rf "$OLD"
"$ENGINE/.venv/bin/python" -c "import sys; sys.path.insert(0, sys.argv[1]); import settings; settings.save(source=sys.argv[2])" "$ENGINE" "$PWD"
echo "Done. Open it from $APP"
[[ -n $(plutil -extract firebase_project raw "$HOME/Library/Application Support/WA Backup/settings.json" 2>/dev/null) ]] || echo "Next, run the guided setup: ./setup.sh"
