#!/usr/bin/env bash
# Start Fluent90 (backend + frontend). Opens http://localhost:5173. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
[ -d backend/.venv ] && [ -d frontend/node_modules ] || { echo "Run ./scripts/setup.sh first"; exit 1; }
set -a; [ -f .env ] && . ./.env; set +a
PORT=${FLUENT90_BACKEND_PORT:-8765}
mkdir -p data/logs

if lsof -ti tcp:"$PORT" >/dev/null 2>&1 || lsof -ti tcp:5173 >/dev/null 2>&1; then
  echo "Fluent90 seems to be running already (port $PORT or 5173 in use). Use ./scripts/stop.sh first."; exit 1
fi

echo "→ Starting backend on http://127.0.0.1:$PORT"
(cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$PORT") > data/logs/backend.log 2>&1 &
echo $! > data/.backend.pid

for i in $(seq 1 60); do
  curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break
  sleep 0.5
  [ "$i" = 60 ] && { echo "Backend failed to start — see data/logs/backend.log"; tail -20 data/logs/backend.log; exit 1; }
done

echo "→ Starting frontend on http://localhost:5173"
(cd frontend && exec npx vite --host localhost) > data/logs/frontend.log 2>&1 &
echo $! > data/.frontend.pid

cleanup() { "$ROOT/scripts/stop.sh" >/dev/null 2>&1 || true; }
trap cleanup INT TERM

for i in $(seq 1 60); do curl -sf http://localhost:5173 >/dev/null 2>&1 && break; sleep 0.5; done
echo "✓ Fluent90 is running at http://localhost:5173  (logs: data/logs/, stop: Ctrl+C or ./scripts/stop.sh)"
if [ "${FLUENT90_NO_BROWSER:-}" != "1" ]; then (command -v open >/dev/null && open http://localhost:5173) || (command -v xdg-open >/dev/null && xdg-open http://localhost:5173) || true; fi
wait
