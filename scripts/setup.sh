#!/usr/bin/env bash
# One-time setup. Usage: ./scripts/setup.sh [--with-whisper]
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)

PY=${PYTHON:-}
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.14 python3; do command -v "$c" >/dev/null && PY=$c && break; done
fi
"$PY" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"' || { echo "Python 3.11+ is required"; exit 1; }
command -v node >/dev/null || { echo "Node.js 20+ is required (https://nodejs.org)"; exit 1; }

echo "→ Backend: creating virtualenv with $PY"
[ -d backend/.venv ] || "$PY" -m venv backend/.venv
backend/.venv/bin/pip install -q --upgrade pip
backend/.venv/bin/pip install -q -r backend/requirements-dev.txt
if [ "${1:-}" = "--with-whisper" ]; then
  echo "→ Installing optional local Whisper (offline transcription)"
  backend/.venv/bin/pip install -q -r backend/requirements-whisper.txt
fi

echo "→ Frontend: installing packages"
(cd frontend && npm install --silent)

[ -f .env ] || { cp .env.example .env; echo "→ Created .env — add your IQ_API_KEY there (or later in Settings)"; }
mkdir -p data

echo "→ Creating / migrating the database"
(cd backend && .venv/bin/python -c "from app.db import run_migrations; run_migrations()")

echo "✓ Setup complete. Start Fluent90 with: ./scripts/start.sh"
