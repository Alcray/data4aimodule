#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec "$HOME/Library/Application Support/Data4AI-Connect4/venv/bin/python" instructor/review.py
