#!/usr/bin/env bash
cd "$(dirname "$0")/.."
for f in data/.frontend.pid data/.backend.pid; do
  if [ -f "$f" ]; then kill "$(cat "$f")" 2>/dev/null || true; rm -f "$f"; fi
done
# also stop children (vite/esbuild, uvicorn workers) still bound to the ports
for p in ${FLUENT90_BACKEND_PORT:-8765} 5173; do lsof -ti tcp:"$p" 2>/dev/null | xargs kill 2>/dev/null || true; done
echo "✓ Fluent90 stopped"
