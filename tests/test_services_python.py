import importlib
import json
import os
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient


class TestPythonServices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["DATABASE_URL"] = "memory://test"
        os.environ["REDIS_URL"] = "memory://test"
        os.environ["RABBITMQ_URL"] = "memory://test"
        os.environ["KAFKA_BOOTSTRAP_SERVERS"] = "memory://test"
        os.environ["WORKER_AUTOSTART"] = "false"
        os.environ["OBSERVABILITY_PROFILE"] = "uninstrumented"

        import services.payment as payment_mod
        import services.recommendation as rec_mod
        import services.order as order_mod
        import services.notification.worker as notif_mod
        import services.analytics.consumer as analytics_mod
        import services.worker.scheduler as worker_mod
        import services.external_mock as ext_mod

        cls.payment_mod = importlib.reload(payment_mod)
        cls.rec_mod = importlib.reload(rec_mod)
        cls.order_mod = importlib.reload(order_mod)
        cls.notif_mod = importlib.reload(notif_mod)
        cls.analytics_mod = importlib.reload(analytics_mod)
        cls.worker_mod = importlib.reload(worker_mod)
        cls.ext_mod = importlib.reload(ext_mod)

    def test_payment_idempotency_and_legacy(self):
        client = TestClient(self.payment_mod.app)
        self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(client.get("/payment").json()["payment_status"], "success")

        headers = {"Idempotency-Key": "idem-unit-1"}
        r1 = client.post("/payments", json={"order_id": "o1", "amount": 250}, headers=headers)
        r2 = client.post("/payments", json={"order_id": "o1", "amount": 250}, headers=headers)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertFalse(r1.json()["idempotent_replay"])
        self.assertTrue(r2.json()["idempotent_replay"])
        self.assertEqual(r1.json()["payment_id"], r2.json()["payment_id"])

    def test_recommendation_cache_hit_and_miss(self):
        client = TestClient(self.rec_mod.app)
        client.post("/recommendations/cache/clear")
        miss = client.get("/recommendations/user-999")
        hit = client.get("/recommendations/user-999")
        self.assertEqual(miss.status_code, 200)
        self.assertFalse(miss.json()["cache_hit"])
        self.assertTrue(hit.json()["cache_hit"])

    def test_order_workflow_and_fallback_and_circuit_breaker(self):
        client = TestClient(self.order_mod.app)
        self.order_mod._payment_cb.record_success()

        pay_client = TestClient(self.payment_mod.app)
        rec_client = TestClient(self.rec_mod.app)

        def fake_post(url, **kwargs):
            if url.endswith("/payments"):
                res = pay_client.post("/payments", json=kwargs.get("json"), headers=kwargs.get("headers", {}))
                m = MagicMock(status_code=res.status_code, ok=res.is_success)
                m.json.return_value = res.json()
                m.raise_for_status.return_value = None
                return m
            raise AssertionError(f"Unexpected POST: {url}")

        def fake_get(url, **kwargs):
            if "/products/" in url:
                raise self.order_mod.requests.exceptions.ConnectionError("product optional in test")
            if "/recommendations/" in url:
                res = rec_client.get("/recommendations/user-101")
                m = MagicMock(status_code=res.status_code, ok=res.is_success)
                m.json.return_value = res.json()
                m.raise_for_status.return_value = None
                return m
            raise AssertionError(f"Unexpected GET: {url}")

        fake_stub = MagicMock()
        fake_stub.ReserveStock.return_value = MagicMock(success=True, remaining=24)

        with (
            patch.object(self.order_mod, "_get_grpc_stub", return_value=fake_stub),
            patch("services.order.requests.post", side_effect=fake_post),
            patch("services.order.requests.get", side_effect=fake_get),
        ):
            resp = client.post("/orders", json={"product_id": "prod-laptop", "quantity": 1, "user_id": "user-101"})
            self.assertEqual(resp.status_code, 201)
            body = resp.json()
            self.assertEqual(body["inventory"]["status"], "reserved")
            self.assertEqual(body["payment"]["payment_status"], "success")
            self.assertTrue(len(body["recommendations"]["products"]) > 0)

    def test_notification_ack_and_dlq_and_analytics(self):
        ok, reason = self.notif_mod.process_notification_payload(json.dumps({"order_id": "ord-1"}).encode())
        self.assertTrue(ok)
        self.assertEqual(reason, "ok")

        bad_ok, bad_reason = self.notif_mod.process_notification_payload(
            json.dumps({"order_id": "ord-2", "simulate_error": True}).encode()
        )
        self.assertFalse(bad_ok)
        self.assertEqual(bad_reason, "simulated_failure_for_dlq")

        self.analytics_mod.record_analytics_event({"order_id": "ord-1", "product_id": "prod-mouse", "amount": 60.0, "status": "completed"})
        stats = TestClient(self.analytics_mod.app).get("/stats").json()
        self.assertGreaterEqual(stats["events_consumed"], 1)

    def test_observability_profile_metrics_toggle(self):
        # Uninstrumented profile should NOT expose /metrics
        uninst_client = TestClient(self.ext_mod.app)
        self.assertEqual(uninst_client.get("/metrics").status_code, 404)

        # Infra profile SHOULD expose /metrics
        os.environ["OBSERVABILITY_PROFILE"] = "infra"
        import services.external_mock as ext_mod2
        ext_mod2 = importlib.reload(ext_mod2)
        inst_client = TestClient(ext_mod2.app)
        inst_client.get("/health")
        metrics_resp = inst_client.get("/metrics")
        self.assertEqual(metrics_resp.status_code, 200)
        self.assertIn("http_requests_total", metrics_resp.text)
        os.environ["OBSERVABILITY_PROFILE"] = "uninstrumented"


if __name__ == "__main__":
    unittest.main()
