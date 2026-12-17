import json
import os
import uuid
from contextlib import asynccontextmanager
from typing import Optional

import grpc
import pika
import requests
from fastapi import FastAPI, Header, HTTPException
from kafka import KafkaProducer
from pydantic import BaseModel, Field

from services.observability import configure_logging, instrument_app
from services.pb import inventory_pb2, inventory_pb2_grpc
from services.resilience import CircuitBreaker, retry_with_backoff

logger = configure_logging("order-service")

PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://localhost:8001")
RECOMMENDATION_SERVICE_URL = os.getenv("RECOMMENDATION_SERVICE_URL", "http://localhost:8002")
AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8004")
PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://localhost:8005")
INVENTORY_GRPC_ADDR = os.getenv("INVENTORY_GRPC_ADDR", "localhost:50051")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "")
RABBITMQ_EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "order.events")
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "")
KAFKA_ORDERS_TOPIC = os.getenv("KAFKA_ORDERS_TOPIC", "orders.analytics")

ORDER_REQUIRE_AUTH = os.getenv("ORDER_REQUIRE_AUTH", "false").lower() == "true"
ORDER_REQUIRE_PRODUCT = os.getenv("ORDER_REQUIRE_PRODUCT", "false").lower() == "true"
ORDER_REQUIRE_INVENTORY = os.getenv("ORDER_REQUIRE_INVENTORY", "false").lower() == "true"

# Controlled weakness lever: set INVENTORY_MAX_RETRIES=6 to simulate excessive retry storms
INVENTORY_MAX_RETRIES = int(os.getenv("INVENTORY_MAX_RETRIES", "2"))
INVENTORY_RETRY_DELAY_S = float(os.getenv("INVENTORY_RETRY_DELAY_S", "0.1"))
PAYMENT_CB_THRESHOLD = int(os.getenv("PAYMENT_CB_THRESHOLD", "3"))
PAYMENT_CB_RECOVERY_S = float(os.getenv("PAYMENT_CB_RECOVERY_S", "15.0"))

DEFAULT_PRICES = {
    "prod-laptop": 1200.0,
    "prod-keyboard": 120.0,
    "prod-mouse": 60.0,
    "prod-monitor": 350.0,
    "prod-headset": 150.0,
}

_payment_cb = CircuitBreaker(
    failure_threshold=PAYMENT_CB_THRESHOLD,
    recovery_timeout_seconds=PAYMENT_CB_RECOVERY_S,
)
_grpc_channel: grpc.Channel | None = None
_kafka_producer: KafkaProducer | None = None


class CreateOrderRequest(BaseModel):
    product_id: str = "prod-laptop"
    quantity: int = Field(default=1, gt=0)
    user_id: str = "user-101"
    amount_override: Optional[float] = None
    simulate_notification_error: bool = False
    notify_webhook: bool = False


def _get_grpc_stub() -> inventory_pb2_grpc.InventoryServiceStub:
    global _grpc_channel
    if _grpc_channel is None:
        _grpc_channel = grpc.insecure_channel(INVENTORY_GRPC_ADDR)
    return inventory_pb2_grpc.InventoryServiceStub(_grpc_channel)


def _get_kafka_producer() -> KafkaProducer | None:
    global _kafka_producer
    if not KAFKA_BOOTSTRAP_SERVERS or KAFKA_BOOTSTRAP_SERVERS.startswith("memory://"):
        return None
    if _kafka_producer is None:
        servers = [s.strip() for s in KAFKA_BOOTSTRAP_SERVERS.split(",") if s.strip()]
        _kafka_producer = KafkaProducer(
            bootstrap_servers=servers,
            request_timeout_ms=2000,
            max_block_ms=2000,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
    return _kafka_producer


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        yield
    finally:
        global _grpc_channel, _kafka_producer
        if _grpc_channel is not None:
            _grpc_channel.close()
            _grpc_channel = None
        if _kafka_producer is not None:
            try:
                _kafka_producer.close(timeout=2)
            except Exception:
                pass
            _kafka_producer = None


app = FastAPI(title="Mini-Monocle Order Service", lifespan=lifespan)
metrics = instrument_app(app, "order-service", logger)


@app.get("/health")
def get_health():
    return {
        "service": "order-service",
        "status": "healthy",
        "payment_circuit_state": _payment_cb.state,
    }


@app.get("/order")
def get_order():
    """Backwards-compatible order endpoint preserved from original Mini-Monocle."""
    metrics.inc("orders_legacy_calls_total")
    if not _payment_cb.allow_request():
        raise HTTPException(status_code=503, detail="payment circuit open")
    try:
        payment = requests.get(f"{PAYMENT_SERVICE_URL.rstrip('/')}/payment", timeout=2)
        payment.raise_for_status()
        payment_data = payment.json()
        _payment_cb.record_success()
    except requests.exceptions.RequestException as exc:
        _payment_cb.record_failure()
        raise HTTPException(status_code=503, detail="payment failed") from exc

    try:
        recommendation = requests.get(f"{RECOMMENDATION_SERVICE_URL.rstrip('/')}/recommendations", timeout=1)
        recommendation.raise_for_status()
        recommendation_data = recommendation.json()
    except requests.exceptions.RequestException:
        recommendation_data = []

    return {
        "order_id": 101,
        "payment_data": payment_data,
        "recommendation_data": recommendation_data,
    }


def _verify_auth(authorization: Optional[str]) -> dict | None:
    if not authorization and not ORDER_REQUIRE_AUTH:
        return None
    if not authorization:
        raise HTTPException(status_code=401, detail="missing authorization header")
    try:
        resp = requests.post(
            f"{AUTH_SERVICE_URL.rstrip('/')}/auth/verify",
            headers={"Authorization": authorization},
            timeout=2.0,
        )
        if resp.status_code == 401:
            raise HTTPException(status_code=401, detail="invalid token")
        resp.raise_for_status()
        return resp.json()
    except HTTPException:
        raise
    except requests.exceptions.RequestException as exc:
        if ORDER_REQUIRE_AUTH:
            raise HTTPException(status_code=503, detail=f"auth service unavailable: {exc}") from exc
        logger.warning("Auth verification skipped (auth service unreachable): %s", exc)
        return None


def _lookup_product(product_id: str) -> dict:
    try:
        resp = requests.get(f"{PRODUCT_SERVICE_URL.rstrip('/')}/products/{product_id}", timeout=2.0)
        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail=f"product not found: {product_id}")
        resp.raise_for_status()
        return resp.json()
    except HTTPException:
        raise
    except requests.exceptions.RequestException as exc:
        if ORDER_REQUIRE_PRODUCT:
            raise HTTPException(status_code=503, detail=f"product service unavailable: {exc}") from exc
        price = DEFAULT_PRICES.get(product_id, 100.0)
        return {"product_id": product_id, "name": product_id, "price": price, "source": "fallback"}


def _reserve_inventory(order_id: str, product_id: str, quantity: int) -> tuple[bool, dict]:
    if not INVENTORY_GRPC_ADDR or INVENTORY_GRPC_ADDR.startswith("disabled://"):
        return False, {"status": "skipped"}

    def _rpc_call():
        stub = _get_grpc_stub()
        return stub.ReserveStock(
            inventory_pb2.ReserveRequest(product_id=product_id, quantity=quantity, order_id=order_id),
            timeout=1.5,
        )

    try:
        res = retry_with_backoff(
            _rpc_call,
            max_retries=INVENTORY_MAX_RETRIES,
            base_delay_seconds=INVENTORY_RETRY_DELAY_S,
            retry_exceptions=(grpc.RpcError,),
        )
        if not res.success:
            raise HTTPException(status_code=409, detail=f"insufficient inventory: {res.message}")
        return True, {"status": "reserved", "remaining": res.remaining}
    except HTTPException:
        raise
    except Exception as exc:
        if ORDER_REQUIRE_INVENTORY:
            raise HTTPException(status_code=503, detail=f"inventory grpc unavailable: {exc}") from exc
        logger.warning("Inventory gRPC skipped/degraded: %s", exc)
        return False, {"status": "degraded", "detail": str(exc)}


def _release_inventory(order_id: str, product_id: str, quantity: int) -> None:
    try:
        stub = _get_grpc_stub()
        stub.ReleaseStock(
            inventory_pb2.ReserveRequest(product_id=product_id, quantity=quantity, order_id=order_id),
            timeout=1.5,
        )
    except Exception as exc:
        logger.warning("Inventory release compensation failed for %s: %s", order_id, exc)


def _publish_rabbitmq(event: dict) -> str:
    if not RABBITMQ_URL or RABBITMQ_URL.startswith("memory://"):
        return "skipped"
    connection = None
    try:
        params = pika.URLParameters(RABBITMQ_URL)
        params.socket_timeout = 2.0
        connection = pika.BlockingConnection(params)
        channel = connection.channel()
        channel.exchange_declare(exchange=RABBITMQ_EXCHANGE, exchange_type="topic", durable=True)
        channel.basic_publish(
            exchange=RABBITMQ_EXCHANGE,
            routing_key="order.created",
            body=json.dumps(event).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
        )
        return "published"
    except Exception as exc:
        logger.warning("RabbitMQ publish failed: %s", exc)
        return f"failed:{exc}"
    finally:
        if connection and connection.is_open:
            try:
                connection.close()
            except Exception:
                pass


def _publish_kafka(event: dict) -> str:
    producer = _get_kafka_producer()
    if producer is None:
        return "skipped"
    try:
        fut = producer.send(KAFKA_ORDERS_TOPIC, value=event)
        fut.get(timeout=2.0)
        return "published"
    except Exception as exc:
        logger.warning("Kafka publish failed: %s", exc)
        return f"failed:{exc}"


@app.post("/orders", status_code=201)
def create_order(
    payload: CreateOrderRequest,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    x_fraud_check: Optional[str] = Header(default=None, alias="X-Fraud-Check"),
):
    metrics.inc("orders_created_attempts_total")
    order_id = f"ord-{uuid.uuid4().hex[:8]}"

    auth_info = _verify_auth(authorization)
    effective_user_id = (auth_info or {}).get("sub") or payload.user_id

    product = _lookup_product(payload.product_id)
    unit_price = float(product.get("price", 100.0))
    total_amount = float(payload.amount_override) if payload.amount_override is not None else unit_price * payload.quantity

    reserved, inventory_info = _reserve_inventory(order_id, payload.product_id, payload.quantity)

    if not _payment_cb.allow_request():
        if reserved:
            _release_inventory(order_id, payload.product_id, payload.quantity)
        raise HTTPException(status_code=503, detail="payment circuit breaker open")

    payment_headers = {}
    if idempotency_key:
        payment_headers["Idempotency-Key"] = idempotency_key
    if x_fraud_check:
        payment_headers["X-Fraud-Check"] = x_fraud_check

    try:
        pay_resp = requests.post(
            f"{PAYMENT_SERVICE_URL.rstrip('/')}/payments",
            json={"order_id": order_id, "user_id": effective_user_id, "amount": total_amount},
            headers=payment_headers,
            timeout=3.0,
        )
        pay_resp.raise_for_status()
        payment_data = pay_resp.json()
        _payment_cb.record_success()
    except requests.exceptions.RequestException as exc:
        _payment_cb.record_failure()
        if reserved:
            _release_inventory(order_id, payload.product_id, payload.quantity)
        raise HTTPException(status_code=503, detail=f"payment failed: {exc}") from exc

    # Graceful fallback for non-critical Recommendation dependency
    try:
        rec_resp = requests.get(
            f"{RECOMMENDATION_SERVICE_URL.rstrip('/')}/recommendations/{effective_user_id}",
            timeout=1.5,
        )
        rec_resp.raise_for_status()
        recommendation_data = rec_resp.json()
    except requests.exceptions.RequestException:
        recommendation_data = {"products": [], "source": "order_fallback"}

    notification_status = _publish_rabbitmq(
        {
            "order_id": order_id,
            "user_id": effective_user_id,
            "product_id": payload.product_id,
            "amount": total_amount,
            "simulate_error": payload.simulate_notification_error,
            "notify_webhook": payload.notify_webhook,
        }
    )
    analytics_status = _publish_kafka(
        {
            "order_id": order_id,
            "user_id": effective_user_id,
            "product_id": payload.product_id,
            "quantity": payload.quantity,
            "amount": total_amount,
            "status": "completed",
        }
    )

    metrics.inc("orders_created_success_total")
    return {
        "order_id": order_id,
        "user_id": effective_user_id,
        "product": product,
        "inventory": inventory_info,
        "payment": payment_data,
        "recommendations": recommendation_data,
        "async_events": {
            "rabbitmq": notification_status,
            "kafka": analytics_status,
        },
    }


@app.get("/dependencies")
def get_dependencies():
    """Preserved legacy Mini-Monocle metadata endpoint (not used by Mini-Datadog discovery)."""
    return {
        "service": "order-service",
        "dependencies": [
            {
                "name": "payment-service",
                "port": 8001,
                "timeout_ms": 2000,
                "retries": 0,
                "fallback": False,
                "critical": True,
                "usage_percentage": 100,
            },
            {
                "name": "recommendation-service",
                "port": 8002,
                "timeout_ms": 2000,
                "retries": 3,
                "fallback": True,
                "critical": False,
                "usage_percentage": 80,
            },
        ],
    }
