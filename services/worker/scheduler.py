import asyncio
import json
import os
import time
from contextlib import asynccontextmanager

import redis
import requests
import uvicorn
from fastapi import FastAPI

from services.observability import configure_logging, instrument_app

logger = configure_logging("background-worker")

WORKER_INTERVAL_SECONDS = float(os.getenv("WORKER_INTERVAL_SECONDS", "15"))
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://localhost:8000")
PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://localhost:8001")
RECOMMENDATION_SERVICE_URL = os.getenv("RECOMMENDATION_SERVICE_URL", "http://localhost:8002")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
EXTERNAL_AUDIT_URL = os.getenv("EXTERNAL_AUDIT_URL", "").strip()
HTTP_PORT = int(os.getenv("WORKER_PORT", os.getenv("PORT", "8008")))

_task: asyncio.Task | None = None
_state = {
    "runs": 0,
    "last_run_at": None,
    "last_health_snapshot": {},
    "cache_refreshed": False,
    "audit_sent": 0,
}


def run_worker_cycle(trigger_audit: bool = False) -> dict:
    snapshot = {}
    for name, base_url in (
        ("order-service", ORDER_SERVICE_URL),
        ("payment-service", PAYMENT_SERVICE_URL),
        ("recommendation-service", RECOMMENDATION_SERVICE_URL),
    ):
        try:
            resp = requests.get(f"{base_url.rstrip('/')}/health", timeout=2.0)
            snapshot[name] = resp.status_code
        except requests.exceptions.RequestException:
            snapshot[name] = "unreachable"

    # Periodically warm recommendation cache for default user and heartbeat in Redis
    cache_ok = False
    try:
        rec = requests.get(f"{RECOMMENDATION_SERVICE_URL.rstrip('/')}/recommendations/user-101", timeout=2.0)
        if rec.ok:
            cache_ok = True
    except requests.exceptions.RequestException:
        pass

    if not REDIS_URL.startswith("memory://"):
        try:
            client = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=1.5)
            client.setex("worker:heartbeat", 60, json.dumps({"ts": time.time(), "services": snapshot}))
            client.close()
        except Exception:
            pass

    # Dormant external audit sink (only when ENABLE_AUDIT_EXPORT=true or trigger_audit=True)
    should_audit = trigger_audit or os.getenv("ENABLE_AUDIT_EXPORT", "false").lower() == "true"
    if should_audit and EXTERNAL_AUDIT_URL:
        try:
            requests.post(
                f"{EXTERNAL_AUDIT_URL.rstrip('/')}/audit/events",
                json={"type": "scheduled_reconciliation", "services": snapshot},
                timeout=2.0,
            )
            _state["audit_sent"] += 1
        except requests.exceptions.RequestException:
            pass

    _state["runs"] += 1
    _state["last_run_at"] = time.time()
    _state["last_health_snapshot"] = snapshot
    _state["cache_refreshed"] = cache_ok
    metrics.inc("worker_cycles_total")
    return dict(_state)


async def _scheduler_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(run_worker_cycle)
        except Exception as exc:
            logger.warning("Worker cycle failed: %s", exc)
        await asyncio.sleep(WORKER_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _task
    if os.getenv("WORKER_AUTOSTART", "true").lower() == "true":
        _task = asyncio.create_task(_scheduler_loop())
    try:
        yield
    finally:
        if _task is not None:
            _task.cancel()
            try:
                await _task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="Mini-Monocle Background Worker", lifespan=lifespan)
metrics = instrument_app(app, "background-worker", logger)


@app.get("/health")
def get_health():
    return {
        "service": "background-worker",
        "mode": "scheduled-async",
        "interval_seconds": WORKER_INTERVAL_SECONDS,
        "status": "healthy",
        "runs": _state["runs"],
    }


@app.get("/stats")
def get_stats():
    return dict(_state)


@app.post("/tasks/run")
def trigger_cycle(audit: bool = False):
    return run_worker_cycle(trigger_audit=audit)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=HTTP_PORT)
