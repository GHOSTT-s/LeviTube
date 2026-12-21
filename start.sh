#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [ ! -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
  echo "LeviTube is not set up yet. Run ./setup.sh first."
  exit 1
fi

echo "Starting LeviTube backend on http://127.0.0.1:8765 ..."
(cd "$ROOT_DIR/backend" && .venv/bin/python -m app.main) &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

sleep 2
echo "Launching LeviTube desktop app..."
cd "$ROOT_DIR/desktop"
npm run electron
