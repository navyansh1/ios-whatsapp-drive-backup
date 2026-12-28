#!/bin/zsh
# Puts the screens and the made-up sample chats inside the iPhone app: iphone/ios/web
set -euo pipefail
cd "${0:A:h}"
npm --prefix ../app run build >/dev/null
mkdir -p ios/web/sample
rsync -a --delete --exclude=/sample --exclude=/sw.js --exclude=/manifest.webmanifest --exclude='/assets/sqlite3*' --exclude='/assets/db.worker*' ../app/dist/ --exclude=/sample ios/web/
# The edition of these screens. A later one always has a higher number (see Updates.swift).
echo "{\"number\": ${EDITION:-$(date -u +%Y%m%d%H%M)}}" > ios/web/edition.json
rsync -a --delete "${SAMPLE:-../app/public/sample}/" ios/web/sample/
echo "Screens ready: $(du -sh ios/web | cut -f1), sample chats $(du -sh ios/web/sample | cut -f1)"
