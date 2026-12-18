#!/usr/bin/env bash
# One-command local deployment: venv + deps + tests + server on http://127.0.0.1:${PORT:-8000}
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
if [ "${SKIP_TESTS:-0}" != "1" ]; then .venv/bin/python -m pytest -q tests; fi
echo "Starting on http://${HOST:-127.0.0.1}:${PORT:-8000}  (set REDIS_URL to use Redis; otherwise in-memory cache)"
exec .venv/bin/python -m src.api.app
