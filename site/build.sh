#!/bin/zsh
# Puts the website and the phone app together in site/dist, ready to publish: / and /app/
set -euo pipefail
cd "${0:A:h}"
npm --prefix ../app run build
rm -rf dist
mkdir dist
cp -R site.css site.js og*.jpg demo.webp looks shots guide dist/
python3 pages.py dist
../app/node_modules/.bin/rolldown flow.ts --file dist/flow.js --format esm --minify --log-level silent
cp ../docs/demo.mp4 dist/demo.mp4
cp -R ../app/dist dist/app
rm -rf dist/app/sample               # made-up chats, only for development

# Fixes for the iPhone app's screens, made and signed by tools/update-screens.py
if [[ -f ../out/screens/current.json ]]; then cp -R ../out/screens dist/screens; fi

# Google sign-in is answered on this same address, through the owner's own Firebase project.
SETTINGS="$HOME/Library/Application Support/WA Backup/settings.json"
PROJECT="${FIREBASE_PROJECT:-$(plutil -extract firebase_project raw "$SETTINGS" 2>/dev/null)}"
sed "s/FIREBASE_PROJECT/$PROJECT/g" vercel.template.json > dist/vercel.json
echo "Ready in site/dist"
