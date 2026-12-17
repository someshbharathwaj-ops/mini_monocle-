import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

EXP_DIR = Path(__file__).resolve().parents[1]
if str(EXP_DIR) not in sys.path:
    sys.path.insert(0, str(EXP_DIR))

from combined_reconstructor import compare_mode_a_vs_mode_b, reconstruct_combined
from coverage_analyzer import analyze_nine_layers, build_missing_evidence_report
from exporter import DEFAULT_DISCOVERY, DEFAULT_TELEMETRY, DEFAULT_VALIDATION, generate_all_artifacts
from server import build_server
from telemetry_parser import reconstruct_from_telemetry


class TestTelemetryTopologyReconstruction(unittest.TestCase):
    def test_generalizability_with_synthetic_non_monocle_otel(self):
        """Mode A must reconstruct arbitrary OTel exports without Mini-Monocle assumptions."""
        synthetic_otel = {
            "resourceMetrics": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "host.id", "value": {"stringValue": "host-xyz"}},
                            {"key": "deployment.project", "value": {"stringValue": "billing-prod"}},
                            {"key": "service.name", "value": {"stringValue": "ledger-pg"}},
                            {"key": "service.instance.id", "value": {"stringValue": "ctr-999"}},
                            {"key": "container.id", "value": {"stringValue": "ctr-999"}},
                            {"key": "container.name", "value": {"stringValue": "billing-ledger-pg-1"}},
                            {"key": "db.system", "value": {"stringValue": "postgresql"}},
                            {"key": "network.name", "value": {"stringValue": "billing_private"}},
                            {"key": "server.address", "value": {"stringValue": "ledger-pg"}},
                            {"key": "server.port", "value": {"stringValue": "5432"}},
                            {"key": "postgresql.database.name", "value": {"stringValue": "ledger"}},
                            {"key": "postgresql.table.name", "value": {"stringValue": "entries"}},
                        ]
                    },
                    "scopeMetrics": [
                        {
                            "scope": {"name": "postgresqlreceiver"},
                            "metrics": [
                                {
                                    "name": "postgresql.backends",
                                    "unit": "{connection}",
                                    "gauge": {"dataPoints": [{"timeUnixNano": "1797500000000000000", "asInt": "4"}]},
                                }
                            ],
                        }
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp) / "otel.json"
            tpath.write_text(json.dumps(synthetic_otel), encoding="utf-8")
            graph = reconstruct_from_telemetry(tpath)
            labels = {n["label"] for n in graph["nodes"]}
            self.assertIn("billing-prod", labels)
            self.assertIn("ledger-pg", labels)
            self.assertIn("db:ledger", labels)
            self.assertIn("table:entries", labels)
            self.assertIn("billing_private", labels)
            # Active backends > 0 must create an inferred unknown_client node
            self.assertTrue(any(n["category"] == "unknown_client" for n in graph["nodes"]))

    def test_real_telemetry_mode_a_b_c_and_coverage(self):
        if not DEFAULT_TELEMETRY.exists():
            self.skipTest("Real telemetry.json not present")

        with tempfile.TemporaryDirectory() as tmp:
            bundle = generate_all_artifacts(
                telemetry_path=DEFAULT_TELEMETRY,
                discovery_path=DEFAULT_DISCOVERY if DEFAULT_DISCOVERY.exists() else None,
                validation_dir=DEFAULT_VALIDATION if DEFAULT_VALIDATION.exists() else None,
                output_dir=Path(tmp),
            )
            mode_a = bundle["mode_a"]
            self.assertGreaterEqual(mode_a["summary"]["total_metric_datapoints"], 100)
            a_services = {n["label"] for n in mode_a["nodes"] if n["category"] == "logical_service"}
            self.assertEqual(a_services, {"kafka", "mongodb", "postgres", "rabbitmq", "redis"})

            # Check internal entities discovered from telemetry
            a_labels = {n["label"] for n in mode_a["nodes"]}
            self.assertIn("table:payments", a_labels)
            self.assertIn("collection:products", a_labels)
            self.assertIn("queue:order.notifications", a_labels)
            self.assertIn("queue:notifications.dlq", a_labels)
            self.assertIn("topic:orders.analytics", a_labels)
            self.assertIn("consumer-group:minimonocle-analytics", a_labels)

            if bundle["mode_b"]:
                b_services = {n["label"] for n in bundle["mode_b"]["nodes"] if n["category"] == "logical_service"}
                self.assertGreater(len(b_services), len(a_services))
                self.assertIn("order-service", b_services)
                self.assertIn("product-service", b_services)

            cov = bundle["nine_layer_coverage"]
            self.assertEqual(len(cov["layers"]), 9)
            self.assertTrue((Path(tmp) / "summary_report.md").exists())
            self.assertTrue((Path(tmp) / "ground_truth_comparison.json").exists())

    def test_http_server_endpoints(self):
        if not DEFAULT_TELEMETRY.exists():
            self.skipTest("Real telemetry.json not present")
        with tempfile.TemporaryDirectory() as tmp:
            srv = build_server(host="127.0.0.1", port=0, output_dir=Path(tmp))
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                for path in ("/", "/health", "/api/mode-a", "/api/coverage", "/api/missing-evidence"):
                    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        self.assertEqual(resp.status, 200)
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
