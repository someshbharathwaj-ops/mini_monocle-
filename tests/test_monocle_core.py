import unittest
from unittest.mock import MagicMock, patch

import main
from monocle.analyzer import analyzer
from monocle.generator import generator
from monocle.prioritizer import prioritize_experiments
from services.order import get_dependencies


class TestMonocleCompatibility(unittest.TestCase):
    def test_original_pipeline_compatibility(self):
        deps = get_dependencies()
        mock_resp = MagicMock()
        mock_resp.json.return_value = deps
        mock_resp.raise_for_status.return_value = None

        with patch("monocle.collector.requests.get", return_value=mock_resp):
            prioritized = main.main()

        self.assertEqual(len(prioritized), 2)
        self.assertEqual(prioritized[0]["target"], "recommendation-service")
        self.assertEqual(prioritized[0]["fault_type"], "failure")
        self.assertEqual(prioritized[0]["priority"], 240)
        self.assertEqual(prioritized[1]["fault_type"], "latency")
        self.assertEqual(prioritized[1]["priority"], 160)

    def test_analyzer_flags_weaknesses(self):
        sample = {
            "dependencies": [
                {"name": "svc-a", "timeout_ms": 0, "retries": 5, "critical": False, "fallback": False, "usage_percentage": 50}
            ]
        }
        res = analyzer(sample)
        self.assertEqual(res[0]["safe_to_fail"], False)
        self.assertIn("invalid timeout", res[0]["error"])
        self.assertIn("Excessive retries", res[0]["error"])
        self.assertIn("missing Fallback", res[0]["error"])

    def test_generator_and_prioritizer_sorting(self):
        analysis = [{"name": "svc-x", "error": [], "safe_to_fail": True}]
        exps = generator(analysis)
        deps = {"dependencies": [{"name": "svc-x", "usage_percentage": 40}]}
        ranked = prioritize_experiments(exps, deps)
        self.assertEqual([e["priority"] for e in ranked], [120, 80])


if __name__ == "__main__":
    unittest.main()
