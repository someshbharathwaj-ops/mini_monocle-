import json
import os
import threading
from collections import defaultdict
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from kafka import KafkaConsumer

from services.observability import configure_logging, instrument_app

logger = configure_logging("analytics-service")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_ORDERS_TOPIC", "orders.analytics")
KAFKA_GROUP_ID = os.getenv("KAFKA_GROUP_ID", "minimonocle-analytics")
HTTP_PORT = int(os.getenv("ANALYTICS_PORT", os.getenv("PORT", "8007")))

_stop_event = threading.Event()
_stats_lock = threading.Lock()
_aggregates = {
    "connected": False,
    "events_consumed": 0,
    "total_revenue": 0.0,
    "failed_orders": 0,
    "by_product": defaultdict(int),
}


def record_analytics_event(event: dict) -> None:
    with _stats_lock:
        _aggregates["events_consumed"] += 1
        if event.get("status") == "failed":
            _aggregates["failed_orders"] += 1
        else:
            _aggregates["total_revenue"] += float(event.get("amount", 0.0))
        product = event.get("product_id")
        if product:
            _aggregates["by_product"][product] += 1


def _consume_loop() -> None:
    if KAFKA_BOOTSTRAP_SERVERS.startswith("memory://"):
        logger.info("Analytics service running in memory:// mode (no Kafka loop)")
        return

    servers = [s.strip() for s in KAFKA_BOOTSTRAP_SERVERS.split(",") if s.strip()]
    while not _stop_event.is_set():
        consumer = None
        try:
            consumer = KafkaConsumer(
                KAFKA_TOPIC,
                bootstrap_servers=servers,
                group_id=KAFKA_GROUP_ID,
                auto_offset_reset="earliest",
                enable_auto_commit=True,
                consumer_timeout_ms=1000,
                value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            )
            with _stats_lock:
                _aggregates["connected"] = True
            logger.info("Analytics consumer connected to Kafka topic %s", KAFKA_TOPIC)

            while not _stop_event.is_set():
                for msg in consumer:
                    if _stop_event.is_set():
                        break
                    if isinstance(msg.value, dict):
                        record_analytics_event(msg.value)
                        metrics.inc("analytics_events_consumed_total")
        except Exception as exc:
            with _stats_lock:
                _aggregates["connected"] = False
            logger.warning("Kafka consumer error (%s); retrying in 3s", exc)
            _stop_event.wait(3.0)
        finally:
            if consumer is not None:
                try:
                    consumer.close()
                except Exception:
                    pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    thread = threading.Thread(target=_consume_loop, daemon=True)
    thread.start()
    try:
        yield
    finally:
        _stop_event.set()
        thread.join(timeout=3.0)


app = FastAPI(title="Mini-Monocle Analytics Service", lifespan=lifespan)
metrics = instrument_app(app, "analytics-service", logger)


@app.get("/health")
def get_health():
    with _stats_lock:
        connected = _aggregates["connected"]
        events = _aggregates["events_consumed"]
    return {
        "service": "analytics-service",
        "broker": "kafka",
        "topic": KAFKA_TOPIC,
        "connected": connected,
        "events_consumed": events,
        "status": "healthy" if connected or KAFKA_BOOTSTRAP_SERVERS.startswith("memory://") else "connecting",
    }


@app.get("/stats")
def get_stats():
    with _stats_lock:
        return {
            "connected": _aggregates["connected"],
            "events_consumed": _aggregates["events_consumed"],
            "total_revenue": round(_aggregates["total_revenue"], 2),
            "failed_orders": _aggregates["failed_orders"],
            "by_product": dict(_aggregates["by_product"]),
        }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=HTTP_PORT)
