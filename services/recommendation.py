import json
import os
from contextlib import asynccontextmanager

import redis
from fastapi import FastAPI

from services.observability import configure_logging, instrument_app

logger = configure_logging("recommendation-service")

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
REC_CACHE_TTL_SECONDS = int(os.getenv("REC_CACHE_TTL_SECONDS", "120"))

CATALOG_BY_SEGMENT = {
    "default": ["Laptop", "Keyboard", "Mouse"],
    "user-101": ["Laptop", "Mechanical Keyboard", "USB-C Dock"],
    "user-102": ["Monitor", "Wireless Mouse", "Headset"],
    "user-001": ["Workstation", "4K Monitor", "Noise-Canceling Headset"],
}

_redis_client = None
_memory_cache: dict[str, list[str]] = {}


def _use_memory_cache() -> bool:
    return REDIS_URL.startswith("memory://")


def _init_redis() -> None:
    global _redis_client
    if _use_memory_cache():
        logger.info("Recommendation service using memory:// cache (test mode)")
        return
    try:
        _redis_client = redis.Redis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
        _redis_client.ping()
        logger.info("Connected to Redis cache at %s", REDIS_URL)
    except Exception as exc:
        logger.warning("Redis unavailable at startup (%s); operating with fallback", exc)
        _redis_client = None


def _close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        try:
            _redis_client.close()
        except Exception:
            pass
        _redis_client = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _init_redis()
    try:
        yield
    finally:
        _close_redis()


app = FastAPI(title="Mini-Monocle Recommendation Service", lifespan=lifespan)
metrics = instrument_app(app, "recommendation-service", logger)


def _compute_recommendations(user_id: str) -> list[str]:
    if user_id in CATALOG_BY_SEGMENT:
        return list(CATALOG_BY_SEGMENT[user_id])
    idx = sum(ord(ch) for ch in user_id) % 3
    rotations = [
        ["Laptop", "Keyboard", "Mouse"],
        ["Monitor", "Headset", "Mouse"],
        ["Keyboard", "Monitor", "Laptop"],
    ]
    return rotations[idx]


@app.get("/health")
def get_health():
    redis_status = "memory" if _use_memory_cache() else "disconnected"
    if not _use_memory_cache():
        if _redis_client is None:
            _init_redis()
        if _redis_client is not None:
            try:
                _redis_client.ping()
                redis_status = "connected"
            except Exception:
                redis_status = "disconnected"
    return {
        "service": "recommendation-service",
        "cache": "redis",
        "cache_status": redis_status,
        "status": "healthy",
    }


@app.get("/recommendations")
def get_recommendations(user_id: str = "default"):
    """Backwards-compatible endpoint with optional user_id cache lookup."""
    return get_recommendations_for_user(user_id)


@app.get("/recommendations/{user_id}")
def get_recommendations_for_user(user_id: str):
    cache_key = f"rec:user:{user_id}"

    if _use_memory_cache():
        if cache_key in _memory_cache:
            metrics.inc("recommendation_cache_hits_total")
            return {"user_id": user_id, "products": _memory_cache[cache_key], "cache_hit": True, "source": "memory"}
        products = _compute_recommendations(user_id)
        _memory_cache[cache_key] = products
        metrics.inc("recommendation_cache_misses_total")
        return {"user_id": user_id, "products": products, "cache_hit": False, "source": "computed"}

    if _redis_client is not None:
        try:
            cached = _redis_client.get(cache_key)
            if cached:
                metrics.inc("recommendation_cache_hits_total")
                return {
                    "user_id": user_id,
                    "products": json.loads(cached),
                    "cache_hit": True,
                    "source": "redis",
                }
            products = _compute_recommendations(user_id)
            _redis_client.setex(cache_key, REC_CACHE_TTL_SECONDS, json.dumps(products))
            metrics.inc("recommendation_cache_misses_total")
            return {
                "user_id": user_id,
                "products": products,
                "cache_hit": False,
                "source": "redis_populated",
            }
        except Exception as exc:
            logger.warning("Redis read/write failed (%s); using fallback", exc)

    metrics.inc("recommendation_cache_fallbacks_total")
    return {
        "user_id": user_id,
        "products": _compute_recommendations(user_id),
        "cache_hit": False,
        "source": "fallback",
    }


@app.post("/recommendations/cache/clear")
def clear_cache(user_id: str | None = None):
    if _use_memory_cache():
        if user_id:
            _memory_cache.pop(f"rec:user:{user_id}", None)
        else:
            _memory_cache.clear()
        return {"cleared": True, "mode": "memory"}
    if _redis_client is not None:
        if user_id:
            _redis_client.delete(f"rec:user:{user_id}")
        else:
            for key in _redis_client.scan_iter("rec:user:*"):
                _redis_client.delete(key)
        return {"cleared": True, "mode": "redis"}
    return {"cleared": False, "mode": "fallback"}
