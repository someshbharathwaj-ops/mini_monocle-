#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
MODE="${1:-compose}"
DRY_RUN_FLAG="${2:-}"

echo "Running topology change suite (mode=$MODE $DRY_RUN_FLAG)..."
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" start-service --mode "$MODE" --service external-mock-api $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" scale-service --mode "$MODE" --service product-service --replicas 3 $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" restart-container --mode "$MODE" --service payment-service $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" introduce-database --mode "$MODE" --service minimonocle-redis-secondary --port 6380 $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" add-worker --mode "$MODE" --port 8018 $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" replace-instance --mode "$MODE" --service recommendation-service $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" change-endpoint --mode "$MODE" --service recommendation-service --port 8012 $DRY_RUN_FLAG
"$PYTHON_BIN" "$ROOT_DIR/scripts/topology/topology_ops.py" stop-service --mode "$MODE" --service analytics-service $DRY_RUN_FLAG
