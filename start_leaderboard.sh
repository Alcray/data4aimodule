#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
runtime="$HOME/Library/Application Support/Data4AI-Connect4"
python="$runtime/venv/bin/python"
if [[ ! -x "$python" ]]; then
  python=.venv/bin/python
fi
exec "$python" -m uvicorn server:app --app-dir instructor --host 127.0.0.1 --port 8000 --no-access-log
