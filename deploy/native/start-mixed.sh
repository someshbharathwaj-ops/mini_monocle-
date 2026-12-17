#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

PROFILE="${1:-full}" # minimal | full
OBS_PROFILE="${OBSERVABILITY_PROFILE:-uninstrumented}"
PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="$(command -v python3 || command -v python)"
fi

mkdir -p "$ROOT_DIR/.pids" "$ROOT_DIR/logs"

echo "[Mode A] Starting containerized infrastructure ($PROFILE profile)..."
if [[ "$PROFILE" == "minimal" ]]; then
  docker compose -f deploy/native/docker-compose.infra.yml up -d postgres redis
else
  docker compose -f deploy/native/docker-compose.infra.yml up -d
fi

sleep 4

start_bg() {
  local name="$1"
  shift
  nohup "$@" >"$ROOT_DIR/logs/${name}.log" 2>&1 &
  echo $! >"$ROOT_DIR/.pids/${name}.pid"
  echo "Started native process $name (PID $!)"
}

export OBSERVABILITY_PROFILE="$OBS_PROFILE"
export DATABASE_URL="${DATABASE_URL:-postgresql://minimonocle:testpass@localhost:5432/minimonocle}"
export REDIS_URL="${REDIS_URL:-redis://localhost:6379/0}"
export MONGO_URI="${MONGO_URI:-mongodb://localhost:27017}"
export RABBITMQ_URL="${RABBITMQ_URL:-amqp://guest:guest@localhost:5672/}"
export KAFKA_BOOTSTRAP_SERVERS="${KAFKA_BOOTSTRAP_SERVERS:-localhost:9092}"
export EXTERNAL_FRAUD_URL="${EXTERNAL_FRAUD_URL:-http://localhost:8099}"
export EXTERNAL_WEBHOOK_URL="${EXTERNAL_WEBHOOK_URL:-http://localhost:8099}"
export EXTERNAL_AUDIT_URL="${EXTERNAL_AUDIT_URL:-http://localhost:8099}"

start_bg payment-service "$PYTHON_BIN" -m uvicorn services.payment:app --host 0.0.0.0 --port 8001
start_bg recommendation-service "$PYTHON_BIN" -m uvicorn services.recommendation:app --host 0.0.0.0 --port 8002
start_bg auth-service node "$ROOT_DIR/services/auth/index.js"

if [[ "$PROFILE" == "minimal" ]]; then
  ORDER_REQUIRE_PRODUCT=false ORDER_REQUIRE_INVENTORY=false INVENTORY_GRPC_ADDR=disabled://minimal \
    start_bg order-service "$PYTHON_BIN" -m uvicorn services.order:app --host 0.0.0.0 --port 8000
else
  ORDER_REQUIRE_PRODUCT=true ORDER_REQUIRE_INVENTORY=true \
    start_bg order-service "$PYTHON_BIN" -m uvicorn services.order:app --host 0.0.0.0 --port 8000
  start_bg product-service node "$ROOT_DIR/services/product/index.js"
  if command -v go >/dev/null 2>&1; then
    (cd "$ROOT_DIR/services/inventory" && nohup go run . >"$ROOT_DIR/logs/inventory-service.log" 2>&1 & echo $! >"$ROOT_DIR/.pids/inventory-service.pid")
  else
    echo "WARN: 'go' not installed natively; skipping inventory-service native start"
  fi
  start_bg notification-service "$PYTHON_BIN" -m services.notification.worker
  start_bg analytics-service "$PYTHON_BIN" -m services.analytics.consumer
  start_bg background-worker "$PYTHON_BIN" -m services.worker.scheduler
  start_bg external-mock-api "$PYTHON_BIN" -m uvicorn services.external_mock:app --host 0.0.0.0 --port 8099
fi

echo "[Mode A] Native processes + container infra active."
