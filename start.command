#!/bin/zsh
set -euo pipefail
PROJECT_DIR=${0:A:h}
cd "$PROJECT_DIR"
if [[ ! -x .venv/bin/python ]]; then
  print "Crie o ambiente: python3 -m venv .venv"
  print ".venv/bin/python -m pip install --upgrade pip"
  print ".venv/bin/python -m pip install -e '.[dev]'"
  exit 1
fi
exec .venv/bin/python -m localdeck.main
