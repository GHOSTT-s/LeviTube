#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "=== LeviTube Setup (Linux/macOS) ==="

command -v python3 >/dev/null 2>&1 || { echo "[ERROR] python3 is required."; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "[ERROR] Node.js / npm is required."; exit 1; }

echo "[1/3] Setting up Python backend virtual environment..."
cd "$ROOT_DIR/backend"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r requirements.txt -q

echo "[2/3] Installing desktop dependencies..."
cd "$ROOT_DIR/desktop"
npm install

echo "[3/3] Building desktop application..."
npm run build

echo "=== LeviTube setup complete! Run ./start.sh to launch. ==="
