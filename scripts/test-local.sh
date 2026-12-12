#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/pip -q install -r requirements.txt
if [[ ! -f config.yaml ]]; then cp config.example.yaml config.yaml; fi
.venv/bin/python -m monitor "$@"
