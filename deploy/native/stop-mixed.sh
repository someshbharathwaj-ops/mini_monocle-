#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PID_DIR="$ROOT_DIR/.pids"

if [[ -d "$PID_DIR" ]]; then
  for pidfile in "$PID_DIR"/*.pid; do
    [[ -e "$pidfile" ]] || continue
    pid="$(cat "$pidfile")"
    name="$(basename "$pidfile" .pid)"
    if kill -0 "$pid" 2>/dev/null; then
      echo "Stopping $name (PID $pid)..."
      kill -TERM "$pid" || true
    fi
    rm -f "$pidfile"
  done
fi

if [[ "${1:-}" == "--with-infra" ]]; then
  echo "Stopping containerized infrastructure..."
  docker compose -f "$ROOT_DIR/deploy/native/docker-compose.infra.yml" down
fi
