#!/bin/zsh
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"
if [[ ! -x .venv/bin/python ]]; then
  printf '%s\n' "Crie o ambiente: python3 -m venv .venv"
  printf '%s\n' ".venv/bin/python -m pip install --upgrade pip"
  printf '%s\n' ".venv/bin/python -m pip install -e '.[dev]'"
  exit 1
fi
exec .venv/bin/python -m localdeck.main
