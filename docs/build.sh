#!/usr/bin/env bash
# Builds the documentation into _build/html (a virtualenv in .venv, not in git).
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/sphinx-build ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/sphinx-build -q -b html . _build/html
echo "open $(pwd)/_build/html/index.html"
