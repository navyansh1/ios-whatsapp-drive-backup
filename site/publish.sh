#!/bin/zsh
# Builds the website and app, and puts them online with Vercel.
set -euo pipefail
cd "${0:A:h}"
./build.sh
SETTINGS="$HOME/Library/Application Support/WA Backup/settings.json"
export VERCEL_PROJECT_ID="${VERCEL_PROJECT_ID:-$(plutil -extract vercel_project raw "$SETTINGS")}"
export VERCEL_ORG_ID="${VERCEL_ORG_ID:-$(plutil -extract vercel_team raw "$SETTINGS")}"
[[ -z $(find dist -name '.env*') ]] || { echo "Refusing to publish: there is a private .env file in site/dist"; exit 1; }
"${VERCEL:-vercel}" deploy dist --prod --yes
