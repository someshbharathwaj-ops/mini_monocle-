import os
import time
from typing import Optional

from fastapi import FastAPI
from pydantic import BaseModel

from services.observability import configure_logging, instrument_app

logger = configure_logging("external-mock-api")
app = FastAPI(title="Simulated External Third-Party API")
metrics = instrument_app(app, "external-mock-api", logger)


class FraudCheckRequest(BaseModel):
    order_id: Optional[str] = None
    amount: float
    user_id: Optional[str] = "anonymous"


class WebhookPayload(BaseModel):
    event: str
    order_id: str
    channel: str = "email"


@app.get("/health")
def get_health():
    return {
        "service": "external-mock-api",
        "role": "simulated-third-party",
        "status": "healthy",
    }


@app.post("/fraud/check")
def check_fraud(payload: FraudCheckRequest):
    metrics.inc("external_fraud_checks_total")
    latency_ms = float(os.getenv("EXTERNAL_MOCK_LATENCY_MS", "25"))
    if latency_ms > 0:
        time.sleep(latency_ms / 1000.0)
    risk_score = 0.85 if payload.amount > 5000 else 0.12
    approved = risk_score < 0.8
    return {
        "provider": "mock-fraud-guard",
        "order_id": payload.order_id,
        "risk_score": risk_score,
        "approved": approved,
    }


@app.post("/webhooks/notify")
def receive_webhook(payload: WebhookPayload):
    metrics.inc("external_webhooks_total")
    return {
        "provider": "mock-webhook-relay",
        "accepted": True,
        "event": payload.event,
        "order_id": payload.order_id,
    }


@app.post("/audit/events")
def record_audit(event: dict):
    metrics.inc("external_audit_events_total")
    return {
        "provider": "mock-compliance-sink",
        "recorded": True,
        "event_type": event.get("type", "unknown"),
    }
