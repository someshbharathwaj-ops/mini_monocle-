#!/usr/bin/env python3
"""Validate ground-truth JSON datasets and confirm isolation from runtime/agent configs."""

import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
VALIDATION_DIR = ROOT_DIR / "validation"

EXPECTED_FILES = [
    "infrastructure_inventory.json",
    "service_inventory.json",
    "technology_classifications.json",
    "communication_protocols.json",
    "dependency_graph.json",
    "workload_lifecycle_changes.json",
    "deployment_modes_expected.json",
    "test_workloads.json",
]


def verify_ground_truth() -> dict:
    loaded = {}
    for fname in EXPECTED_FILES:
        fpath = VALIDATION_DIR / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Missing ground truth file: {fpath}")
        loaded[fname] = json.loads(fpath.read_text(encoding="utf-8"))

    # Cross-check service consistency
    svc_names = {s["name"] for s in loaded["service_inventory.json"]["services"]}
    infra_names = {c["name"] for c in loaded["infrastructure_inventory.json"]["components"]}
    known_nodes = svc_names | infra_names | {"external_client"}

    for edge in loaded["dependency_graph.json"]["configured_dependencies"]:
        if edge["from"] not in known_nodes or edge["to"] not in known_nodes:
            raise ValueError(f"Unknown node in dependency_graph.json: {edge}")

    for proto in loaded["communication_protocols.json"]["protocols"]:
        if proto["source"] not in known_nodes or proto["target"] not in known_nodes:
            raise ValueError(f"Unknown node in communication_protocols.json: {proto}")

    # Verify isolation: validation/ must not be mounted in Compose, K8s, or Dockerfiles
    dockerignore = (ROOT_DIR / ".dockerignore").read_text(encoding="utf-8")
    if "validation/" not in dockerignore:
        raise AssertionError("validation/ must be excluded in .dockerignore")

    deploy_files = [
        ROOT_DIR / "docker-compose.yml",
        ROOT_DIR / "docker-compose.minimal.yml",
        *list((ROOT_DIR / "deploy").rglob("*.yml")),
        *list((ROOT_DIR / "deploy").rglob("*.yaml")),
    ]
    for df in deploy_files:
        text = df.read_text(encoding="utf-8")
        if "validation/" in text or "ground_truth" in text:
            raise AssertionError(f"Ground truth must not be mounted/referenced in {df}")

    return {"files_verified": len(loaded), "services": len(svc_names), "infrastructure": len(infra_names)}


if __name__ == "__main__":
    summary = verify_ground_truth()
    print(json.dumps(summary, indent=2))
