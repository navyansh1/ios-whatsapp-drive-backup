#!/bin/zsh
# Puts the website and the phone app together in site/dist, ready to publish: / and /app/
set -euo pipefail
cd "${0:A:h}"
npm --prefix ../app run build
rm -rf dist
mkdir dist
cp -R index.html privacy site.css site.js og.jpg robots.txt sitemap.xml looks shots dist/
cp -R ../app/dist dist/app
rm -rf dist/app/sample               # made-up chats, only for development

# Google sign-in is answered on this same address, through the owner's own Firebase project.
SETTINGS="$HOME/Library/Application Support/WA Backup/settings.json"
PROJECT="${FIREBASE_PROJECT:-$(plutil -extract firebase_project raw "$SETTINGS" 2>/dev/null)}"
sed "s/FIREBASE_PROJECT/$PROJECT/g" vercel.template.json > dist/vercel.json
echo "Ready in site/dist"
