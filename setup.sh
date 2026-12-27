#!/bin/zsh
# Guided setup for My Attic: installs it if needed, then asks a few questions.
set -euo pipefail
cd "${0:A:h}"
ENGINE="$HOME/Library/Application Support/WA Backup/engine"
[[ -x "$ENGINE/.venv/bin/python" && -f "$ENGINE/setup.py" ]] || ./install.sh
exec "$ENGINE/.venv/bin/python" mac/setup.py "$@"
