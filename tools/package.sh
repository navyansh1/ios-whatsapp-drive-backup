#!/bin/zsh
# Makes the downloadable Mac app: out/My-Attic-<chip>.dmg, with Python, the backup engine and the phone app inside.
# With DEVELOPER_ID="Developer ID Application: ..." and NOTARY_PROFILE set, it is also signed and notarized by Apple.
set -euo pipefail
cd "${0:A:h}/.."
VERSION=$(<VERSION); CHIP=$(uname -m)
mkdir -p out
B=$(mktemp -d)          # a fresh folder every time, which macOS clears by itself later
C="$B/dmg/My Attic.app/Contents"; E="$C/Resources/engine"
mkdir -p "$C/MacOS" "$E/share/app"

echo "Python and the backup engine"
# Python is kept after the first download, and a slow connection gets the time it needs.
export UV_HTTP_TIMEOUT=900 UV_PYTHON_CACHE_DIR="${UV_PYTHON_CACHE_DIR:-$HOME/Library/Caches/my-attic-build}"; mkdir -p "$UV_PYTHON_CACHE_DIR"
uv python install -q --install-dir "$B/python" 3.12
FROM=$(find "$B/python" -maxdepth 1 -type d -name 'cpython-3.12*' | head -1)
# Copied without the parts a backup never uses: graphics, tests, and small commands that mention this Mac's folders.
rsync -a --include='/bin/python3*' --exclude='/bin/*' --exclude={/share,/include,/lib/pkgconfig,'/lib/tcl*','/lib/tk*','/lib/itcl*','/lib/thread*','/lib/libtcl*','/lib/libtk*'} \
  --exclude=/lib/python3.12/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,EXTERNALLY-MANAGED,'site-packages/pip*','lib-dynload/_tkinter*'} --exclude=__pycache__ "$FROM/" "$E/python/"
# uv writes the folder it unpacked Python in into these two, which also breaks the library's signature.
install_name_tool -id @rpath/libpython3.12.dylib "$E/python/lib/libpython3.12.dylib" 2>/dev/null
sed -i '' "s#${FROM}#/python#g" "$E"/python/lib/python3.12/_sysconfigdata_*.py
codesign --force --sign - "$E/python/lib/libpython3.12.dylib" "$E/python/bin/python3.12" 2>/dev/null
uv pip install -q --python "$E/python/bin/python3" --target "$B/packages" -r mac/requirements-app.txt
rsync -a --exclude={/bin,/jedi,/gifs,'/jedi-*','/gifs-*',__pycache__} "$B/packages/" "$E/python/lib/python3.12/site-packages/"
cp mac/*.py mac/auto_start.sh LICENSE "$E/"
swiftc -O -target "$CHIP-apple-macos14" -o "$E/papers" mac/papers.swift
"$E/python/bin/python3" -m compileall -q --invalidation-mode unchecked-hash -s "$C/Resources" "$E/python/lib/python3.12" "$E" >/dev/null || true

echo "Phone app"
npm --prefix app run build >/dev/null
rsync -a --exclude=/dist/sample app/dist "$E/share/app/"
cp firestore.rules firebase.json firebase.hosting.json "$E/share/"

echo "Mac app"
swiftc -O -parse-as-library -target "$CHIP-apple-macos14" -o "$C/MacOS/MyAttic" mac/app/*.swift
/usr/bin/strip -x "$C/MacOS/MyAttic" "$E/papers"
cp app/public/look-*.webp app/public/grain.png app/public/google-drive.png mac/app/MyAtticDisplay.ttf mac/app/words.tsv "$C/Resources/"
for L in en es pt de it fr tr hi; do sed -n "s/^p[1-68]: /$L|/p" site/texts/$L.txt; done > "$C/Resources/privacy.txt"      # the website's privacy policy, for reading inside the app
cp app/public/icon-512.png "$C/Resources/icon-app.png"
mkdir -p "$B/icon.iconset"
for size in 16 32 128 256 512; do sips -z $size $size app/public/icon-512.png --out "$B/icon.iconset/icon_${size}x${size}.png" >/dev/null; done
iconutil -c icns "$B/icon.iconset" -o "$C/Resources/icon.icns"
CLIENT=$(sed -n 's/^GOOGLE_CLIENT *= *//p' iphone/ios/Google.xcconfig 2>/dev/null || true)      # sign-in in the app's own window; without it the guided setup asks in Terminal
sed "s/VERSION/$VERSION/g; s/GOOGLE_CLIENT/${CLIENT:-missing}/g" mac/app/Info.plist > "$C/Info.plist"

WORDS="$HOME/Library/Application Support/WA Backup/private-words.txt"
# One exception, chosen by the owner: the Google sign-in ID in Info.plist. It is public by design, and nothing else in that file may match.
if [[ -s "$WORDS" ]]; then
  FOUND=$(grep -rliaFf "$WORDS" "$B/dmg" | grep -vFx "$C/Info.plist" || true)
  [[ -n "$CLIENT" ]] && sed "s/${CLIENT//./\\.}//g" "$C/Info.plist" | grep -qiaFf "$WORDS" && FOUND+=$'\n'"$C/Info.plist"
  if [[ -n "${FOUND//[$'\n']/}" ]]; then echo "$FOUND"; echo "Stopped: the files above mention something private"; exit 1; fi
fi

echo "Signing"
SIGN=(--force --sign "${DEVELOPER_ID:--}"); [[ -n "${DEVELOPER_ID:-}" ]] && SIGN+=(--options runtime --timestamp)
find "$E" -type f \( -name '*.so' -o -name '*.dylib' -o -perm -u+x \) -print0 | while IFS= read -r -d '' FILE; do
  if file -b "$FILE" | grep -q Mach-O; then codesign "${SIGN[@]}" --entitlements mac/app/engine.entitlements "$FILE" 2>/dev/null; fi
done
codesign "${SIGN[@]}" "$B/dmg/My Attic.app" 2>/dev/null
codesign --verify --strict "$B/dmg/My Attic.app" && echo "  signature is whole"

echo "Disk image"
ln -s /Applications "$B/dmg/Applications"
DMG="out/My-Attic-$CHIP.dmg"            # the same name every time, so the download link never changes
hdiutil create -quiet -ov -volname "My Attic" -srcfolder "$B/dmg" -format ULFO "$DMG"
if [[ -n "${DEVELOPER_ID:-}" && -n "${NOTARY_PROFILE:-}" ]]; then
  codesign --sign "$DEVELOPER_ID" --timestamp "$DMG"
  xcrun notarytool submit "$DMG" --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple "$DMG"
fi
echo "$DMG  $(du -h "$DMG" | cut -f1)  $(shasum -a 256 "$DMG" | cut -c1-64)"
echo "Built in $B"
