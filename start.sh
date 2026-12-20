#!/usr/bin/env bash
# Start OrcPixels (macOS / Linux) and open the web UI. Ctrl+C stops it.
#   ./start.sh [--port 8765] [--no-browser]
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

PORT=8765
OPEN=1
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:?}"; shift ;;
    --no-browser) OPEN=0 ;;
    -h|--help) sed -n '2,3p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
URL="http://127.0.0.1:$PORT"

if [ ! -x .venv/bin/python ]; then
  echo "No .venv found. Create it first:" >&2
  echo "  python3.12 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

if lsof -ti:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "OrcPixels is already running at $URL"
  [ "$OPEN" = 1 ] && open "$URL" 2>/dev/null || true
  exit 0
fi

if [ "$OPEN" = 1 ]; then
  # open the browser once the server answers (up to ~2 min: startup waits for the sign to connect)
  ( for _ in $(seq 240); do
      curl -fsS -o /dev/null --max-time 1 "$URL/" 2>/dev/null && { open "$URL" 2>/dev/null || xdg-open "$URL" 2>/dev/null; exit 0; }
      sleep 0.5
    done ) &
fi

echo "Starting OrcPixels at $URL (Ctrl+C to stop)"
exec .venv/bin/python -m orcpixels serve --host 127.0.0.1 --port "$PORT"
