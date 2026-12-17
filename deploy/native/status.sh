#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
echo "=== Native Application Processes ==="
for pidfile in "$ROOT_DIR/.pids"/*.pid; do
  [[ -e "$pidfile" ]] || continue
  pid="$(cat "$pidfile")"
  name="$(basename "$pidfile" .pid)"
  if kill -0 "$pid" 2>/dev/null; then
    echo "  RUNNING: $name (PID $pid)"
  else
    echo "  STOPPED: $name (stale PID $pid)"
  fi
done

echo "=== Containerized Infrastructure ==="
docker compose -f "$ROOT_DIR/deploy/native/docker-compose.infra.yml" ps
