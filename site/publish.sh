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

# Is the finished site really online? The last address is what Google sign-in needs.
SITE="${SITE:-https://myattic.navygeeks.in}"
for page in / /app/ /app/sw.js /__/firebase/init.json /__/auth/handler; do
  for try in 1 2 3 4 5; do CODE=$(curl -s -m 15 -o /dev/null -w '%{http_code}' "$SITE$page"); [[ $CODE == 200 ]] && break; sleep 3; done
  [[ $CODE == 200 ]] || { echo "PROBLEM: $SITE$page answers $CODE"; exit 1; }
done
echo "Online and checked: $SITE"

# Tell the search engines that listen (Bing, Yandex, Seznam, Naver and others) which pages changed. Google reads the sitemap by itself.
KEY=$(<indexnow.txt)
URLS=$(sed -n 's:.*<loc>\(.*\)</loc>.*:"\1":p' dist/sitemap.xml | paste -sd, -)
CODE=$(curl -s -m 20 -o /dev/null -w '%{http_code}' -X POST https://api.indexnow.org/indexnow -H 'Content-Type: application/json; charset=utf-8' \
  -d "{\"host\":\"${SITE#https://}\",\"key\":\"$KEY\",\"keyLocation\":\"$SITE/$KEY.txt\",\"urlList\":[$URLS]}")
echo "Search engines told: $CODE (200 or 202 means accepted)"
