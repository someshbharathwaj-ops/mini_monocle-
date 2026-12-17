import json
import logging
import os
import time
from collections import defaultdict
from threading import Lock
from typing import Optional

from fastapi import FastAPI, Request, Response

VALID_PROFILES = ("uninstrumented", "infra", "full")


def get_observability_profile() -> str:
    profile = os.getenv("OBSERVABILITY_PROFILE", "uninstrumented").strip().lower()
    if profile not in VALID_PROFILES:
        return "uninstrumented"
    return profile


class _JsonFormatter(logging.Formatter):
    def __init__(self, service_name: str):
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "service": self.service_name,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def configure_logging(service_name: str) -> logging.Logger:
    profile = get_observability_profile()
    logger = logging.getLogger(service_name)
    logger.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    if not logger.handlers:
        handler = logging.StreamHandler()
        if profile in ("infra", "full") or os.getenv("LOG_FORMAT", "").lower() == "json":
            handler.setFormatter(_JsonFormatter(service_name))
        else:
            handler.setFormatter(
                logging.Formatter(f"%(asctime)s [{service_name}] %(levelname)s: %(message)s")
            )
        logger.addHandler(handler)
    logger.propagate = False
    return logger


class MetricsRegistry:
    """Lightweight Prometheus-compatible text metrics registry (only exposed in infra/full profiles)."""

    def __init__(self, service_name: str):
        self.service_name = service_name
        self._lock = Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)

    def inc(self, name: str, value: float = 1.0, **labels: str) -> None:
        key = (name, tuple(sorted((k, str(v)) for k, v in labels.items())))
        with self._lock:
            self._counters[key] += value

    def render_prometheus(self) -> str:
        lines = []
        with self._lock:
            items = list(self._counters.items())
        for (name, labels), val in items:
            all_labels = dict(labels)
            all_labels.setdefault("service", self.service_name)
            label_str = ",".join(f'{k}="{v}"' for k, v in sorted(all_labels.items()))
            lines.append(f"{name}{{{label_str}}} {val}")
        if not lines:
            lines.append(f'service_up{{service="{self.service_name}"}} 1')
        return "\n".join(lines) + "\n"


def instrument_app(app: FastAPI, service_name: str, logger: Optional[logging.Logger] = None) -> MetricsRegistry:
    """Attach profile-aware middleware, /metrics (infra/full), and optional OTel (full only)."""
    profile = get_observability_profile()
    registry = MetricsRegistry(service_name)
    log = logger or configure_logging(service_name)

    if profile in ("infra", "full"):
        @app.middleware("http")
        async def _metrics_middleware(request: Request, call_next):
            start = time.perf_counter()
            response = await call_next(request)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            registry.inc(
                "http_requests_total",
                method=request.method,
                path=request.url.path,
                status=str(response.status_code),
            )
            log.info(
                "http_request method=%s path=%s status=%s duration_ms=%.2f",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )
            return response

        @app.get("/metrics")
        def get_metrics():
            return Response(
                content=registry.render_prometheus(),
                media_type="text/plain; version=0.0.4; charset=utf-8",
            )

    if profile == "full" and os.getenv("OTEL_ENABLED", "false").lower() == "true":
        try:
            from opentelemetry import trace
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            from opentelemetry.instrumentation.requests import RequestsInstrumentor
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318/v1/traces")
            resource = Resource.create({"service.name": service_name})
            provider = TracerProvider(resource=resource)
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
            trace.set_tracer_provider(provider)
            FastAPIInstrumentor.instrument_app(app)
            RequestsInstrumentor().instrument()
            log.info("OpenTelemetry tracing enabled -> %s", endpoint)
        except Exception as exc:  # pragma: no cover - optional SDK path
            log.warning("OpenTelemetry SDK unavailable or failed to initialize: %s", exc)

    return registry
