#!/usr/bin/env bash
# Double-click to stop Fluent90 if it is still running.
cd "$(dirname "$0")" || exit 1
./scripts/stop.sh
sleep 1
