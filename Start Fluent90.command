#!/usr/bin/env bash
# Double-click to start Fluent90. Keep this Terminal window open while you use the app;
# close it (or press Ctrl+C) to stop Fluent90.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ ! -d backend/.venv ] || [ ! -d frontend/node_modules ]; then
  echo "First run: setting up Fluent90 (this takes a few minutes)…"
  ./scripts/setup.sh || { echo; echo "Setup failed. Press Enter to close."; read -r; exit 1; }
fi

# If it's already running, just open the browser.
if curl -sf http://localhost:5173 >/dev/null 2>&1; then
  echo "Fluent90 is already running — opening it in your browser."
  open http://localhost:5173
  sleep 2
  exit 0
fi

trap './scripts/stop.sh >/dev/null 2>&1' EXIT
./scripts/start.sh
status=$?
if [ $status -ne 0 ]; then echo; echo "Fluent90 could not start. Press Enter to close."; read -r; fi
