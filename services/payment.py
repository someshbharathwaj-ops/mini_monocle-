import os
import uuid
from contextlib import asynccontextmanager
from threading import Lock
from typing import Optional

import requests
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from services.observability import configure_logging, instrument_app
from services.resilience import retry_with_backoff

logger = configure_logging("payment-service")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://minimonocle:testpass@localhost:5432/minimonocle")
EXTERNAL_FRAUD_URL = os.getenv("EXTERNAL_FRAUD_URL", "").strip()
FRAUD_CHECK_THRESHOLD = float(os.getenv("FRAUD_CHECK_THRESHOLD", "1000"))
PAYMENT_DB_POOL_MIN = int(os.getenv("PAYMENT_DB_POOL_MIN", "1"))
PAYMENT_DB_POOL_MAX = int(os.getenv("PAYMENT_DB_POOL_MAX", "5"))
PAYMENT_DB_TIMEOUT_S = float(os.getenv("PAYMENT_DB_TIMEOUT_S", "3.0"))

_pool = None
_memory_lock = Lock()
_memory_payments: dict[str, dict] = {}
_memory_idempotency: dict[str, str] = {}


class PaymentRequest(BaseModel):
    order_id: str = Field(default_factory=lambda: f"ord-{uuid.uuid4().hex[:8]}")
    user_id: str = "user-101"
    amount: float = Field(gt=0)
    currency: str = "USD"
    force_fraud_check: bool = False


def _use_memory_db() -> bool:
    return DATABASE_URL.startswith("memory://")


def _init_db_pool() -> None:
    global _pool
    if _use_memory_db():
        logger.info("Payment service using memory:// datastore (test mode)")
        return
    try:
        from psycopg_pool import ConnectionPool

        _pool = ConnectionPool(
            conninfo=DATABASE_URL,
            min_size=PAYMENT_DB_POOL_MIN,
            max_size=PAYMENT_DB_POOL_MAX,
            timeout=PAYMENT_DB_TIMEOUT_S,
            open=True,
        )
        with _pool.connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS payments (
                    payment_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    amount DOUBLE PRECISION NOT NULL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE,
                    fraud_checked BOOLEAN NOT NULL DEFAULT FALSE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            conn.commit()
        logger.info("Connected to PostgreSQL payment pool")
    except Exception as exc:
        logger.warning("PostgreSQL unavailable at startup: %s", exc)
        _pool = None


def _close_db_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _init_db_pool()
    try:
        yield
    finally:
        _close_db_pool()


app = FastAPI(title="Mini-Monocle Payment Service", lifespan=lifespan)
metrics = instrument_app(app, "payment-service", logger)


def _check_fraud_if_needed(payload: PaymentRequest, force_header: bool) -> dict | None:
    should_check = force_header or payload.force_fraud_check or payload.amount >= FRAUD_CHECK_THRESHOLD
    if not should_check or not EXTERNAL_FRAUD_URL:
        return None
    resp = retry_with_backoff(
        lambda: requests.post(
            f"{EXTERNAL_FRAUD_URL.rstrip('/')}/fraud/check",
            json={"order_id": payload.order_id, "amount": payload.amount, "user_id": payload.user_id},
            timeout=2.0,
        ),
        max_retries=1,
        base_delay_seconds=0.1,
        retry_exceptions=(requests.exceptions.RequestException,),
    )
    resp.raise_for_status()
    return resp.json()


@app.get("/health")
def get_health():
    db_status = "memory" if _use_memory_db() else "disconnected"
    if not _use_memory_db():
        if _pool is None:
            _init_db_pool()
        if _pool is not None:
            try:
                with _pool.connection() as conn:
                    conn.execute("SELECT 1")
                db_status = "connected"
            except Exception:
                db_status = "disconnected"
    if not _use_memory_db() and db_status != "connected":
        raise HTTPException(
            status_code=503,
            detail={"service": "payment-service", "datastore": "postgresql", "status": "degraded"},
        )
    return {
        "service": "payment-service",
        "datastore": "postgresql",
        "db_status": db_status,
        "status": "healthy",
    }


@app.get("/payment")
def get_payment():
    """Backwards-compatible legacy endpoint preserved from original Mini-Monocle."""
    metrics.inc("payment_legacy_calls_total")
    return {
        "payment_status": "success",
        "amount": 500,
    }


@app.post("/payments", status_code=201)
def create_payment(
    payload: PaymentRequest,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    x_fraud_check: Optional[str] = Header(default=None, alias="X-Fraud-Check"),
):
    metrics.inc("payment_requests_total")
    force_fraud = (x_fraud_check or "").lower() == "true"

    try:
        fraud_result = _check_fraud_if_needed(payload, force_fraud)
    except requests.exceptions.RequestException as exc:
        metrics.inc("payment_fraud_errors_total")
        raise HTTPException(status_code=502, detail=f"external fraud check failed: {exc}") from exc

    if fraud_result and not fraud_result.get("approved", True):
        raise HTTPException(status_code=402, detail={"error": "fraud_rejected", "fraud": fraud_result})

    if _use_memory_db():
        with _memory_lock:
            if idempotency_key and idempotency_key in _memory_idempotency:
                existing_id = _memory_idempotency[idempotency_key]
                existing = dict(_memory_payments[existing_id])
                existing["idempotent_replay"] = True
                return existing
            payment_id = f"pay-{uuid.uuid4().hex[:10]}"
            record = {
                "payment_id": payment_id,
                "order_id": payload.order_id,
                "user_id": payload.user_id,
                "amount": payload.amount,
                "currency": payload.currency,
                "payment_status": "success",
                "idempotency_key": idempotency_key,
                "fraud_checked": fraud_result is not None,
                "idempotent_replay": False,
            }
            _memory_payments[payment_id] = record
            if idempotency_key:
                _memory_idempotency[idempotency_key] = payment_id
            return record

    if _pool is None:
        _init_db_pool()
    if _pool is None:
        # Controlled weakness: no local fallback when PostgreSQL is unavailable
        raise HTTPException(status_code=503, detail="postgresql unavailable")

    try:
        with _pool.connection() as conn:
            if idempotency_key:
                row = conn.execute(
                    """
                    SELECT payment_id, order_id, user_id, amount, currency, status, idempotency_key, fraud_checked
                    FROM payments WHERE idempotency_key = %s
                    """,
                    (idempotency_key,),
                ).fetchone()
                if row:
                    return {
                        "payment_id": row[0],
                        "order_id": row[1],
                        "user_id": row[2],
                        "amount": row[3],
                        "currency": row[4],
                        "payment_status": row[5],
                        "idempotency_key": row[6],
                        "fraud_checked": row[7],
                        "idempotent_replay": True,
                    }

            payment_id = f"pay-{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO payments (payment_id, order_id, user_id, amount, currency, status, idempotency_key, fraud_checked)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    payment_id,
                    payload.order_id,
                    payload.user_id,
                    payload.amount,
                    payload.currency,
                    "success",
                    idempotency_key,
                    fraud_result is not None,
                ),
            )
            conn.commit()
            return {
                "payment_id": payment_id,
                "order_id": payload.order_id,
                "user_id": payload.user_id,
                "amount": payload.amount,
                "currency": payload.currency,
                "payment_status": "success",
                "idempotency_key": idempotency_key,
                "fraud_checked": fraud_result is not None,
                "idempotent_replay": False,
            }
    except Exception as exc:
        metrics.inc("payment_db_errors_total")
        raise HTTPException(status_code=503, detail=f"payment persistence failed: {exc}") from exc


@app.get("/payments/{payment_id}")
def get_payment_by_id(payment_id: str):
    if _use_memory_db():
        record = _memory_payments.get(payment_id)
        if not record:
            raise HTTPException(status_code=404, detail="payment not found")
        return record
    if _pool is None:
        raise HTTPException(status_code=503, detail="postgresql unavailable")
    with _pool.connection() as conn:
        row = conn.execute(
            """
            SELECT payment_id, order_id, user_id, amount, currency, status, idempotency_key, fraud_checked
            FROM payments WHERE payment_id = %s
            """,
            (payment_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="payment not found")
    return {
        "payment_id": row[0],
        "order_id": row[1],
        "user_id": row[2],
        "amount": row[3],
        "currency": row[4],
        "payment_status": row[5],
        "idempotency_key": row[6],
        "fraud_checked": row[7],
    }
