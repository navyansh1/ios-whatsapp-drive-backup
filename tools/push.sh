#!/bin/zsh
# Commits and pushes, but only when none of your private words are in the change.
# Put the words, one per line, in ~/Library/Application Support/WA Backup/private-words.txt
set -euo pipefail
cd "${0:A:h}/.."
WORDS="$HOME/Library/Application Support/WA Backup/private-words.txt"
[[ -s "$WORDS" ]] || { echo "No list of private words at $WORDS"; exit 1; }
git add -A
if FOUND=$(git diff --cached | grep -a '^+' | grep -aiFf "$WORDS"); then
  echo "Not pushed. Private words found:"; echo "$FOUND" | cut -c1-160; git reset -q; exit 1
fi
git commit -q -m "${1:?Give a commit message}" && git push -q && echo "Clean, committed and pushed"
