import subprocess
import sys
import unittest
from pathlib import Path

import yaml

from validation.validate_ground_truth import verify_ground_truth

ROOT_DIR = Path(__file__).resolve().parents[1]


class TestInfrastructureAndValidation(unittest.TestCase):
    def test_ground_truth_schemas_and_isolation(self):
        summary = verify_ground_truth()
        self.assertEqual(summary["files_verified"], 8)
        self.assertGreaterEqual(summary["services"], 10)
        self.assertEqual(summary["infrastructure"], 5)

    def test_yaml_manifests_are_valid(self):
        yaml_files = [
            ROOT_DIR / "docker-compose.yml",
            ROOT_DIR / "docker-compose.minimal.yml",
            *list((ROOT_DIR / "deploy").rglob("*.yml")),
            *list((ROOT_DIR / "deploy").rglob("*.yaml")),
        ]
        self.assertGreaterEqual(len(yaml_files), 10)
        for yf in yaml_files:
            with yf.open("r", encoding="utf-8") as fh:
                docs = list(yaml.safe_load_all(fh))
                self.assertTrue(all(d is not None for d in docs), f"Empty doc in {yf}")

    def test_topology_scripts_dry_run(self):
        actions = [
            "start-service",
            "stop-service",
            "restart-container",
            "scale-service",
            "introduce-database",
            "replace-instance",
            "change-endpoint",
            "add-worker",
        ]
        script = ROOT_DIR / "scripts" / "topology" / "topology_ops.py"
        for action in actions:
            proc = subprocess.run(
                [sys.executable, str(script), action, "--mode", "compose", "--dry-run"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("DRY-RUN:", proc.stdout)


if __name__ == "__main__":
    unittest.main()
