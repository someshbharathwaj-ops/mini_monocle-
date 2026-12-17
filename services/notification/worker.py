import json
import os
import threading
import time
from contextlib import asynccontextmanager

import pika
import requests
import uvicorn
from fastapi import FastAPI

from services.observability import configure_logging, instrument_app

logger = configure_logging("notification-service")

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE_NAME = os.getenv("RABBITMQ_EXCHANGE", "order.events")
QUEUE_NAME = os.getenv("RABBITMQ_QUEUE", "order.notifications")
DLX_NAME = os.getenv("RABBITMQ_DLX", "notifications.dlx")
DLQ_NAME = os.getenv("RABBITMQ_DLQ", "notifications.dlq")
EXTERNAL_WEBHOOK_URL = os.getenv("EXTERNAL_WEBHOOK_URL", "").strip()
HTTP_PORT = int(os.getenv("NOTIFICATION_PORT", os.getenv("PORT", "8006")))

_stop_event = threading.Event()
_stats_lock = threading.Lock()
_stats = {
    "connected": False,
    "processed": 0,
    "dlq_routed": 0,
    "webhook_calls": 0,
    "last_order_id": None,
}


def process_notification_payload(raw_body: bytes) -> tuple[bool, str]:
    """Process one RabbitMQ notification message; returns (ack_ok, reason)."""
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        return False, f"invalid_json:{exc}"

    if payload.get("simulate_error"):
        return False, "simulated_failure_for_dlq"

    order_id = str(payload.get("order_id", "unknown"))
    should_webhook = bool(payload.get("notify_webhook")) or os.getenv("ENABLE_NOTIFICATION_WEBHOOK", "false").lower() == "true"
    if should_webhook and EXTERNAL_WEBHOOK_URL:
        try:
            resp = requests.post(
                f"{EXTERNAL_WEBHOOK_URL.rstrip('/')}/webhooks/notify",
                json={"event": "order.created", "order_id": order_id, "channel": "webhook"},
                timeout=2.0,
            )
            resp.raise_for_status()
            with _stats_lock:
                _stats["webhook_calls"] += 1
        except requests.exceptions.RequestException as exc:
            return False, f"webhook_failed:{exc}"

    with _stats_lock:
        _stats["processed"] += 1
        _stats["last_order_id"] = order_id
    return True, "ok"


def _consume_loop() -> None:
    if RABBITMQ_URL.startswith("memory://"):
        logger.info("Notification service running in memory:// mode (no AMQP loop)")
        return

    while not _stop_event.is_set():
        connection = None
        try:
            params = pika.URLParameters(RABBITMQ_URL)
            params.heartbeat = 30
            params.blocked_connection_timeout = 10
            connection = pika.BlockingConnection(params)
            channel = connection.channel()

            channel.exchange_declare(exchange=DLX_NAME, exchange_type="direct", durable=True)
            channel.queue_declare(queue=DLQ_NAME, durable=True)
            channel.queue_bind(queue=DLQ_NAME, exchange=DLX_NAME, routing_key=QUEUE_NAME)

            channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
            channel.queue_declare(
                queue=QUEUE_NAME,
                durable=True,
                arguments={"x-dead-letter-exchange": DLX_NAME, "x-dead-letter-routing-key": QUEUE_NAME},
            )
            channel.queue_bind(queue=QUEUE_NAME, exchange=EXCHANGE_NAME, routing_key="order.*")
            channel.basic_qos(prefetch_count=10)

            with _stats_lock:
                _stats["connected"] = True
            logger.info("Notification consumer connected to RabbitMQ queue %s", QUEUE_NAME)

            for method, _props, body in channel.consume(queue=QUEUE_NAME, inactivity_timeout=1.0):
                if _stop_event.is_set():
                    break
                if method is None:
                    continue
                ok, reason = process_notification_payload(body)
                if ok:
                    channel.basic_ack(delivery_tag=method.delivery_tag)
                    metrics.inc("notifications_processed_total")
                else:
                    # Route failed/malformed message to Dead-Letter Queue (requeue=False)
                    channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                    with _stats_lock:
                        _stats["dlq_routed"] += 1
                    metrics.inc("notifications_dlq_total")
                    logger.warning("Routed notification to DLQ (%s)", reason)
        except Exception as exc:
            with _stats_lock:
                _stats["connected"] = False
            logger.warning("RabbitMQ consumer error (%s); retrying in 3s", exc)
            _stop_event.wait(3.0)
        finally:
            if connection and connection.is_open:
                try:
                    connection.close()
                except Exception:
                    pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker = threading.Thread(target=_consume_loop, daemon=True)
    worker.start()
    try:
        yield
    finally:
        _stop_event.set()
        worker.join(timeout=3.0)


app = FastAPI(title="Mini-Monocle Notification Service", lifespan=lifespan)
metrics = instrument_app(app, "notification-service", logger)


@app.get("/health")
def get_health():
    with _stats_lock:
        snapshot = dict(_stats)
    return {
        "service": "notification-service",
        "broker": "rabbitmq",
        "queue": QUEUE_NAME,
        "dlq": DLQ_NAME,
        "status": "healthy" if snapshot["connected"] or RABBITMQ_URL.startswith("memory://") else "connecting",
        **snapshot,
    }


@app.get("/stats")
def get_stats():
    with _stats_lock:
        return dict(_stats)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=HTTP_PORT)
