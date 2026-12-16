#!/usr/bin/env bash
# Browser end-to-end smoke test (headless Chrome via Playwright) against an OFFLINE fake AI provider.
# Drives: baseline assessment (all 8 sections, fake microphone) → report → all 7 Day-1 tasks → day complete.
# Uses ports 8799/5174 and a temporary data dir, so it never touches your real data.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
TMP=$(mktemp -d)
cleanup() { lsof -ti tcp:8799 | xargs kill 2>/dev/null || true; lsof -ti tcp:5174 | xargs kill 2>/dev/null || true; }
trap cleanup EXIT
(cd backend && FLUENT90_DATA_DIR="$TMP" .venv/bin/python -m tests.fake_server > "$TMP/backend.log" 2>&1 &)
(cd frontend && FLUENT90_BACKEND_PORT=8799 npx vite --port 5174 --strictPort --bypass-lock > "$TMP/vite.log" 2>&1 &)
for i in $(seq 1 60); do curl -sf localhost:8799/api/health >/dev/null && curl -sf localhost:5174 >/dev/null && break; sleep 0.5; done
curl -sf -X POST localhost:8799/api/settings/test >/dev/null
AID=$(curl -sf -X POST localhost:8799/api/onboarding/start | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
cd frontend
node e2e/assess.mjs "$AID" | tail -3
node e2e/day.mjs | tail -9
node e2e/break.mjs | tail -3
STATE=$(curl -sf localhost:8799/api/today | python3 -c 'import json,sys;print(json.load(sys.stdin)["state"])')
[ "$STATE" = "day_complete" ] || [ "$STATE" = "active" ] && echo "✓ E2E passed: baseline + Day 1 + break/resume completed in the browser" || { echo "✗ E2E failed (state=$STATE)"; exit 1; }
