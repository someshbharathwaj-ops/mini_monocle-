#!/usr/bin/env python3
"""Workload generator exercising Mini-Monocle services, datastores, brokers, and dormant paths."""

import argparse
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

HTTP = requests.Session()
HTTP.trust_env = False


def login_demo_user(base_url: str, via_gateway: bool) -> str | None:
    url = f"{base_url}/api/auth/login" if via_gateway else f"{os.getenv('AUTH_SERVICE_URL', 'http://localhost:8004')}/auth/login"
    try:
        resp = HTTP.post(
            url,
            json={"username": "alice", "password": os.getenv("DEMO_USER_PASSWORD", "demo-pass-123")},
            timeout=3,
        )
        if resp.ok:
            return resp.json().get("access_token")
    except requests.exceptions.RequestException:
        pass
    return None


def place_order(
    base_url: str,
    via_gateway: bool,
    token: str | None = None,
    product_id: str = "prod-laptop",
    quantity: int = 1,
    user_id: str = "user-101",
    amount_override: float | None = None,
    fraud_check: bool = False,
    notify_webhook: bool = False,
    simulate_dlq: bool = False,
    idempotency_key: str | None = None,
) -> dict:
    url = f"{base_url}/api/orders" if via_gateway else f"{base_url}/orders"
    headers = {"Idempotency-Key": idempotency_key or f"idem-{uuid.uuid4().hex[:10]}"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if fraud_check:
        headers["X-Fraud-Check"] = "true"
    body = {
        "product_id": product_id,
        "quantity": quantity,
        "user_id": user_id,
        "amount_override": amount_override,
        "notify_webhook": notify_webhook,
        "simulate_notification_error": simulate_dlq,
    }
    try:
        resp = HTTP.post(url, json=body, headers=headers, timeout=5)
        return {"status": resp.status_code, "ok": resp.ok, "body": resp.json() if resp.content else {}}
    except requests.exceptions.RequestException as exc:
        return {"status": 0, "ok": False, "error": str(exc)}


def run_normal(base_url: str, via_gateway: bool, count: int = 5) -> dict:
    token = login_demo_user(base_url, via_gateway)
    results = []
    products = ["prod-keyboard", "prod-mouse", "prod-monitor"]
    for idx in range(count):
        results.append(place_order(base_url, via_gateway, token=token, product_id=products[idx % len(products)], user_id=f"user-10{(idx % 2) + 1}"))
    return {"scenario": "normal", "requests": len(results), "success": sum(1 for r in results if r["ok"])}


def run_concurrent(base_url: str, via_gateway: bool, workers: int = 6, total: int = 18) -> dict:
    token = login_demo_user(base_url, via_gateway)
    results = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [
            pool.submit(place_order, base_url, via_gateway, token, "prod-mouse", 1, f"user-{100 + (i % 4)}")
            for i in range(total)
        ]
        for fut in as_completed(futs):
            results.append(fut.result())
    return {
        "scenario": "concurrent",
        "requests": len(results),
        "success": sum(1 for r in results if r["ok"]),
        "status_codes": sorted({r["status"] for r in results}),
    }


def run_bursty(base_url: str, via_gateway: bool) -> dict:
    url = f"{base_url}/api/recommendations/user-101" if via_gateway else f"{os.getenv('RECOMMENDATION_SERVICE_URL', 'http://localhost:8002')}/recommendations/user-101"
    statuses = []
    for _burst in range(2):
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = [pool.submit(HTTP.get, url, timeout=3) for _ in range(30)]
            for fut in as_completed(futs):
                try:
                    statuses.append(fut.result().status_code)
                except requests.exceptions.RequestException:
                    statuses.append(0)
        time.sleep(1.0)
    return {
        "scenario": "bursty",
        "requests": len(statuses),
        "rate_limited_429": statuses.count(429),
        "ok_200": statuses.count(200),
    }


def run_cache_mix(base_url: str, via_gateway: bool) -> dict:
    rec_base = f"{base_url}/api/recommendations" if via_gateway else f"{os.getenv('RECOMMENDATION_SERVICE_URL', 'http://localhost:8002')}/recommendations"
    try:
        HTTP.post(f"{rec_base}/cache/clear", timeout=2)
    except requests.exceptions.RequestException:
        pass
    hits = 0
    misses = 0
    for uid in ("user-201", "user-201", "user-201", "user-202", "user-202"):
        try:
            res = HTTP.get(f"{rec_base}/{uid}", timeout=3).json()
            if res.get("cache_hit"):
                hits += 1
            else:
                misses += 1
        except requests.exceptions.RequestException:
            pass
    return {"scenario": "cache-mix", "cache_hits": hits, "cache_misses": misses}


def run_db_heavy(base_url: str, via_gateway: bool) -> dict:
    prod_url = f"{base_url}/api/products" if via_gateway else f"{os.getenv('PRODUCT_SERVICE_URL', 'http://localhost:8005')}/products"
    created = 0
    for idx in range(3):
        try:
            r = HTTP.post(
                prod_url,
                json={"product_id": f"prod-bench-{idx}", "name": f"BenchItem-{idx}", "category": "benchmark", "price": 75 + idx * 10, "stock": 50},
                timeout=3,
            )
            if r.ok:
                created += 1
        except requests.exceptions.RequestException:
            pass
    idem_key = f"idem-dup-{uuid.uuid4().hex[:8]}"
    first = place_order(base_url, via_gateway, product_id="prod-keyboard", amount_override=120.0, idempotency_key=idem_key)
    replay = place_order(base_url, via_gateway, product_id="prod-keyboard", amount_override=120.0, idempotency_key=idem_key)
    return {
        "scenario": "db-heavy",
        "mongo_products_upserted": created,
        "postgres_idempotent_first_ok": first["ok"],
        "postgres_idempotent_replay_ok": replay["ok"],
    }


def run_async_and_dormant(base_url: str, via_gateway: bool) -> dict:
    high_value = place_order(
        base_url,
        via_gateway,
        product_id="prod-laptop",
        amount_override=1500.0,
        fraud_check=True,
        notify_webhook=True,
    )
    dlq_trigger = place_order(
        base_url,
        via_gateway,
        product_id="prod-mouse",
        amount_override=60.0,
        simulate_dlq=True,
    )
    worker_url = os.getenv("WORKER_SERVICE_URL", "http://localhost:8008")
    audit_ok = False
    try:
        r = HTTP.post(f"{worker_url}/tasks/run?audit=true", timeout=3)
        audit_ok = r.ok
    except requests.exceptions.RequestException:
        pass
    return {
        "scenario": "dormant-and-async",
        "high_value_fraud_and_webhook_ok": high_value["ok"],
        "dlq_message_published": dlq_trigger["ok"],
        "worker_audit_triggered": audit_ok,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini-Monocle workload generator")
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument("--direct-order", action="store_true", help="Target order-service directly instead of API Gateway /api prefix")
    parser.add_argument(
        "--scenario",
        choices=["normal", "concurrent", "bursty", "cache-mix", "db-heavy", "async", "dormant", "background", "all"],
        default="all",
    )
    args = parser.parse_args()
    via_gateway = not args.direct_order

    report = []
    if args.scenario in ("normal", "all"):
        report.append(run_normal(args.base_url, via_gateway))
    if args.scenario in ("concurrent", "all"):
        report.append(run_concurrent(args.base_url, via_gateway))
    if args.scenario in ("bursty", "all"):
        report.append(run_bursty(args.base_url, via_gateway))
    if args.scenario in ("cache-mix", "all"):
        report.append(run_cache_mix(args.base_url, via_gateway))
    if args.scenario in ("db-heavy", "all"):
        report.append(run_db_heavy(args.base_url, via_gateway))
    if args.scenario in ("async", "dormant", "background", "all"):
        report.append(run_async_and_dormant(args.base_url, via_gateway))

    print(json.dumps({"target": args.base_url, "via_gateway": via_gateway, "results": report}, indent=2))


if __name__ == "__main__":
    main()
