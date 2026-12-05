#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"

echo "=== LGPSM Agentic CMS Generator - Linux/macOS Setup ==="

cd "$BACKEND_DIR"
if [ ! -d ".venv" ]; then
  echo "[1/5] Creating Python virtual environment in backend/.venv..."
  python3 -m venv .venv
else
  echo "[1/5] Reusing existing backend/.venv..."
fi

echo "[2/5] Installing Python dependencies..."
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r requirements.txt

echo "[3/5] Installing native Playwright Chromium browser (for Phase 2+)..."
./.venv/bin/python -m playwright install chromium

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created backend/.env from .env.example. Populate MONGODB_URI and secrets before starting."
fi

cd "$FRONTEND_DIR"
echo "[4/5] Installing frontend Node.js dependencies..."
npm install

if [ ! -f ".env.local" ] && [ -f ".env.example" ]; then
  cp .env.example .env.local
  echo "Created frontend/.env.local from .env.example."
fi

echo "[5/5] Setup complete!"
echo "Backend:  cd backend && source .venv/bin/activate && python run.py"
echo "Frontend: cd frontend && npm run dev"
