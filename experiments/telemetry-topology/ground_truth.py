"""Mode C: Post-Hoc Ground-Truth Comparison (Isolated Evaluator).

Reads mini-monocle/validation/ exclusively for post-hoc evaluation of
Mode A (telemetry-only) and Mode B (combined discovery + telemetry).
Never imported or invoked during Mode A or Mode B reconstruction.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _safe_ratio(num: int, den: int) -> float | None:
    if den == 0:
        return None
    return round(num / den, 4)


def _evaluate_graph_against_truth(
    graph: dict[str, Any],
    expected_entities: dict[str, dict[str, Any]],
    expected_edges: list[tuple[str, str]],
) -> dict[str, Any]:
    # Extract discovered logical service/infrastructure entities
    discovered_entities: dict[str, dict[str, Any]] = {}
    for n in graph.get("nodes", []):
        if n.get("category") == "logical_service":
            name = n.get("label", "")
            if name:
                discovered_entities[name] = n

    matched_entities = sorted(set(expected_entities) & set(discovered_entities))
    missing_entities = sorted(set(expected_entities) - set(discovered_entities))
    extra_entities = sorted(set(discovered_entities) - set(expected_entities))

    # Extract discovered service-to-service / communication edges (if any exist)
    # Note: containment edges (HOSTS, CONTAINS_*, INSTANCE_OF, CONNECTED_TO_NETWORK)
    # are structural metadata, not inter-service runtime dependencies.
    node_lookup = {n["id"]: n for n in graph.get("nodes", [])}
    discovered_comm_edges: set[tuple[str, str]] = set()
    for e in graph.get("edges", []):
        if e.get("edge_category") in ("runtime_behaviour", "communication", "inferred_communication"):
            src = node_lookup.get(e["source"], {})
            tgt = node_lookup.get(e["target"], {})
            src_name = src.get("label", "")
            tgt_name = tgt.get("label", "")
            # Only count edges linking two known expected entities (not unknown_client or internal topic)
            if src_name in expected_entities and tgt_name in expected_entities:
                discovered_comm_edges.add((src_name, tgt_name))

    expected_edge_set = set(expected_edges)
    matched_edges = sorted(expected_edge_set & discovered_comm_edges)
    missing_edges = sorted(expected_edge_set - discovered_comm_edges)
    incorrect_edges = sorted(discovered_comm_edges - expected_edge_set)

    # Check technology mismatches on matched entities
    tech_mismatches = []
    for name in matched_entities:
        exp_tech = expected_entities[name].get("expected_tech", "")
        got_tech = discovered_entities[name].get("technology", "unknown")
        if exp_tech and got_tech != exp_tech:
            tech_mismatches.append({"entity": name, "expected": exp_tech, "discovered": got_tech})

    return {
        "entities": {
            "expected_count": len(expected_entities),
            "discovered_logical_count": len(discovered_entities),
            "matched_count": len(matched_entities),
            "matched": matched_entities,
            "missing": missing_entities,
            "extra": extra_entities,
            "precision": _safe_ratio(len(matched_entities), len(discovered_entities)),
            "recall": _safe_ratio(len(matched_entities), len(expected_entities)),
            "technology_mismatches": tech_mismatches,
        },
        "relationships": {
            "expected_count": len(expected_edge_set),
            "discovered_inter_entity_count": len(discovered_comm_edges),
            "matched_count": len(matched_edges),
            "matched": [f"{a} -> {b}" for a, b in matched_edges],
            "missing": [f"{a} -> {b}" for a, b in missing_edges],
            "incorrect": [f"{a} -> {b}" for a, b in incorrect_edges],
            "precision": _safe_ratio(len(matched_edges), len(discovered_comm_edges)),
            "recall": _safe_ratio(len(matched_edges), len(expected_edge_set)),
        },
    }


def evaluate_against_ground_truth(
    mode_a: dict[str, Any],
    mode_b: dict[str, Any],
    validation_dir: Path,
) -> dict[str, Any]:
    svc_inv = json.loads((validation_dir / "service_inventory.json").read_text(encoding="utf-8"))
    infra_inv = json.loads((validation_dir / "infrastructure_inventory.json").read_text(encoding="utf-8"))
    dep_graph = json.loads((validation_dir / "dependency_graph.json").read_text(encoding="utf-8"))
    proto_doc = json.loads((validation_dir / "communication_protocols.json").read_text(encoding="utf-8"))

    expected_entities: dict[str, dict[str, Any]] = {}
    for s in svc_inv.get("services", []):
        expected_entities[s["name"]] = {"kind": "service", "expected_tech": s.get("runtime", "")}
    for c in infra_inv.get("components", []):
        tech_norm = c.get("technology", "").lower()
        if "postgres" in tech_norm:
            tech_norm = "postgresql"
        elif "kafka" in tech_norm:
            tech_norm = "kafka"
        expected_entities[c["name"]] = {"kind": "infrastructure", "expected_tech": tech_norm}

    # Include direct & async configured dependencies between services/datastores
    expected_edges: list[tuple[str, str]] = []
    for edge in dep_graph.get("configured_dependencies", []):
        expected_edges.append((edge["from"], edge["to"]))

    eval_a = _evaluate_graph_against_truth(mode_a, expected_entities, expected_edges)
    eval_b = _evaluate_graph_against_truth(mode_b, expected_entities, expected_edges)

    missing_properties = [
        "dependency_criticality (critical=true/false)",
        "request_timeout_ms & retry_policies",
        "fallback_existence & circuit_breaker_thresholds",
        "edge_protocol (HTTP/REST, gRPC, PostgreSQL/TCP, MongoDB/TCP, RESP, AMQP, Kafka)",
        "workload_usage_percentage & dormant_edge_activation_conditions",
    ]

    return {
        "mode": "mode_c_ground_truth_comparison",
        "validation_source": str(validation_dir),
        "limitations": [
            "validation/dependency_graph.json defines declared/configured architecture and workload-expected edges rather than packet-level ground-truth trace captures.",
            "Runtime-only attributes (e.g., live call latency percentiles and per-request payload paths) are not included in static validation JSON.",
        ],
        "expected_protocol_edges_total": len(proto_doc.get("protocols", [])),
        "mode_a_telemetry_only": eval_a,
        "mode_b_combined_discovery_and_telemetry": eval_b,
        "missing_dependency_properties": missing_properties,
    }
