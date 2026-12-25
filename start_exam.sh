#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
url=http://127.0.0.1:8000
ready() { curl -sf --max-time 2 "$url/api/leaderboard" | grep -q '"target"'; }
if ! ready; then
  if lsof -n -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Another server is using port 8000. Not opening a tunnel."
    exit 1
  fi
  ./start_leaderboard.sh &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  for i in {1..90}; do
    if ready; then break; fi
    kill -0 "$pid" || exit 1
    sleep 1
  done
  ready || { echo "Exam server did not start."; exit 1; }
fi
echo "Instructor screen: $url"
echo "Share the HTTPS link printed by Cloudflare. Keep this terminal open."
caffeinate -i cloudflared tunnel --url "$url"
