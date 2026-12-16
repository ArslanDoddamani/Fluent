#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo "→ Backend tests"; (cd backend && .venv/bin/python -m pytest -q -p no:warnings)
echo "→ Frontend typecheck + tests"; (cd frontend && npx tsc -b && npx vitest run)
