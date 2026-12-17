import os
import subprocess
import time
import unittest
from pathlib import Path

import requests

ROOT_DIR = Path(__file__).resolve().parents[1]
HTTP = requests.Session()
HTTP.trust_env = False


def wait_until_healthy(url: str, timeout_s: float = 8.0) -> requests.Response:
    deadline = time.monotonic() + timeout_s
    last_exc = None
    while time.monotonic() < deadline:
        try:
            r = HTTP.get(url, timeout=1.0)
            if r.status_code == 200:
                return r
            last_exc = f"HTTP {r.status_code}"
        except requests.exceptions.RequestException as exc:
            last_exc = exc
        time.sleep(0.2)
    raise AssertionError(f"Service did not become healthy at {url}: {last_exc}")


class TestNodeServices(unittest.TestCase):
    def test_auth_service_live_jwt_and_rate_limit(self):
        port = "18004"
        env = os.environ.copy()
        env["AUTH_PORT"] = port
        env["AUTH_RATE_LIMIT_MAX"] = "5"
        proc = subprocess.Popen(
            ["node", str(ROOT_DIR / "services" / "auth" / "index.js")],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            health = wait_until_healthy(f"http://127.0.0.1:{port}/health")
            self.assertEqual(health.json()["runtime"], "nodejs")

            login = HTTP.post(
                f"http://127.0.0.1:{port}/auth/login",
                json={"username": "alice", "password": "demo-pass-123"},
                timeout=2,
            )
            self.assertEqual(login.status_code, 200)
            token = login.json()["access_token"]

            verify = HTTP.post(
                f"http://127.0.0.1:{port}/auth/verify",
                headers={"Authorization": f"Bearer {token}"},
                timeout=2,
            )
            self.assertEqual(verify.status_code, 200)
            self.assertTrue(verify.json()["valid"])
            self.assertEqual(verify.json()["sub"], "user-101")

            # Trigger rate limit (max=5)
            statuses = [
                HTTP.post(
                    f"http://127.0.0.1:{port}/auth/login",
                    json={"username": "alice", "password": "demo-pass-123"},
                    timeout=2,
                ).status_code
                for _ in range(6)
            ]
            self.assertIn(429, statuses)
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    def test_product_service_live_memory_mode(self):
        port = "18005"
        env = os.environ.copy()
        env["PRODUCT_PORT"] = port
        env["MONGO_URI"] = "memory://"
        proc = subprocess.Popen(
            ["node", str(ROOT_DIR / "services" / "product" / "index.js")],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            health = wait_until_healthy(f"http://127.0.0.1:{port}/health")
            self.assertEqual(health.json()["datastore"], "mongodb")

            products = HTTP.get(f"http://127.0.0.1:{port}/products", timeout=2)
            self.assertEqual(products.status_code, 200)
            self.assertGreaterEqual(len(products.json()["products"]), 5)

            created = HTTP.post(
                f"http://127.0.0.1:{port}/products",
                json={"product_id": "prod-test", "name": "TestItem", "price": 99},
                timeout=2,
            )
            self.assertEqual(created.status_code, 201)
            fetched = HTTP.get(f"http://127.0.0.1:{port}/products/prod-test", timeout=2)
            self.assertEqual(fetched.status_code, 200)
            self.assertEqual(fetched.json()["name"], "TestItem")
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
