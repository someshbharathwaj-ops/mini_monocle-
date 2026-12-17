"""Mode B: Combined Discovery and Telemetry Reconstructor.

Combines Mode A telemetry-only reconstruction with Mini-Datadog's container
and workload discovery output (discovery-report.json), preserving clear
provenance separating telemetry evidence from runtime discovery metadata.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from telemetry_parser import GraphBuilder


def _classify_node_category(tech: str) -> str:
    if tech in ("postgresql", "mongodb", "redis", "mysql"):
        return "datastore"
    if tech in ("rabbitmq", "kafka"):
        return "broker"
    if tech == "nginx":
        return "gateway"
    return "workload"


def reconstruct_combined(mode_a_graph: dict[str, Any], discovery_report_path: Path) -> dict[str, Any]:
    """Expand Mode A graph using Mini-Datadog workload discovery output."""
    discovery = json.loads(discovery_report_path.read_text(encoding="utf-8"))
    obs_ts = discovery.get("generated_at") or datetime.now(timezone.utc).isoformat()

    gb = GraphBuilder(mode="mode_b_combined_discovery_and_telemetry")
    # Seed with deep copies of all Mode A telemetry nodes & edges
    for n in mode_a_graph.get("nodes", []):
        gb.nodes[n["id"]] = copy.deepcopy(n)
    for e in mode_a_graph.get("edges", []):
        gb.edges[e["id"]] = copy.deepcopy(e)

    docker_env = discovery.get("environment", {}).get("Docker", {})
    host_id = str(docker_env.get("HostID") or "")
    host_node_id = f"host:{host_id}" if host_id else None
    if host_node_id:
        if host_node_id in gb.nodes:
            gb.nodes[host_node_id]["evidence_source"] = "combined"
            gb.nodes[host_node_id]["properties"]["docker_version"] = docker_env.get("Version")
            gb.nodes[host_node_id]["properties"]["docker_endpoint"] = docker_env.get("Endpoint")
        else:
            gb.upsert_node(
                node_id=host_node_id,
                label=f"Host {host_id[:12]}",
                category="host",
                technology="docker-host",
                evidence_classification="discovery_only",
                evidence_source="workload_discovery",
                source_attr="docker.info.ID",
                record_ref="discovery-report.json:environment.Docker",
                observed_at=obs_ts,
                rationale="Discovered via Docker Engine API inspection",
                properties={"host.id": host_id, "docker_version": docker_env.get("Version")},
            )

    resolution = discovery.get("resolution", {})
    diag_by_id: dict[str, dict[str, Any]] = {}
    for bucket in ("configured", "blocked", "unreachable", "unsupported"):
        for item in resolution.get(bucket, []):
            wid = item.get("workload_id")
            if wid:
                diag_by_id[wid] = {"bucket": bucket, "reason": item.get("reason", "")}

    for w in discovery.get("workloads", []):
        wid = w.get("id", "")
        if not wid:
            continue
        w_name = w.get("name", wid[:12])
        tech = w.get("technology", "unknown")
        project = w.get("deployment_project", "")
        svc_name = w.get("logical_service", "") or w_name
        inst_node_id = f"workload:{wid}"
        diag = diag_by_id.get(wid, {})

        project_node_id = None
        if project:
            project_node_id = f"project:{project}"
            if project_node_id in gb.nodes:
                gb.nodes[project_node_id]["evidence_source"] = "combined"
            else:
                gb.upsert_node(
                    node_id=project_node_id,
                    label=project,
                    category="project",
                    technology="deployment",
                    evidence_classification="discovery_only",
                    evidence_source="workload_discovery",
                    source_attr="label:com.docker.compose.project",
                    record_ref=f"discovery-report.json:workloads[{w_name}]",
                    observed_at=obs_ts,
                    rationale="Discovered via Docker Compose project label",
                    properties={"deployment.project": project},
                )
            if host_node_id:
                edge_id = f"{host_node_id}--[HOSTS]-->{project_node_id}"
                if edge_id in gb.edges:
                    gb.edges[edge_id]["evidence_source"] = "combined"
                else:
                    gb.upsert_edge(
                        source=host_node_id,
                        target=project_node_id,
                        relation="HOSTS",
                        edge_category="containment",
                        evidence_classification="discovery_only",
                        evidence_source="workload_discovery",
                        source_attr="docker.info.ID + compose.project",
                        record_ref=f"discovery-report.json:workloads[{w_name}]",
                        observed_at=obs_ts,
                        rationale="Project containers discovered on Docker host",
                    )

        svc_node_id = f"service:{project or 'default'}:{svc_name}"
        if svc_node_id in gb.nodes:
            gb.nodes[svc_node_id]["evidence_source"] = "combined"
        else:
            gb.upsert_node(
                node_id=svc_node_id,
                label=svc_name,
                category="logical_service",
                technology=tech,
                evidence_classification="discovery_only",
                evidence_source="workload_discovery",
                source_attr="label:com.docker.compose.service",
                record_ref=f"discovery-report.json:workloads[{w_name}]",
                observed_at=obs_ts,
                rationale="Logical service grouped from Docker container labels; no OTel metrics collected for this service",
                missing_info=["application_telemetry_metrics", "runtime_communication_edges"],
                properties={"service.name": svc_name, "deployment.project": project},
            )
            if project_node_id:
                gb.upsert_edge(
                    source=svc_node_id,
                    target=project_node_id,
                    relation="BELONGS_TO_PROJECT",
                    edge_category="containment",
                    evidence_classification="discovery_only",
                    evidence_source="workload_discovery",
                    source_attr="compose.service + compose.project",
                    record_ref=f"discovery-report.json:workloads[{w_name}]",
                    observed_at=obs_ts,
                    rationale="Logical service belongs to discovered Compose project",
                )

        if inst_node_id in gb.nodes:
            node = gb.nodes[inst_node_id]
            node["evidence_source"] = "combined"
            node["properties"]["state"] = w.get("state")
            node["properties"]["health_status"] = w.get("health_status")
            node["properties"]["replica_number"] = w.get("replica_number")
            node["properties"]["classification_confidence"] = w.get("confidence")
            node["properties"]["classification_evidence"] = w.get("evidence")
            node["properties"]["integration_status"] = diag.get("bucket")
        else:
            gb.upsert_node(
                node_id=inst_node_id,
                label=w_name,
                category=_classify_node_category(tech),
                technology=tech,
                incomplete=True,
                evidence_classification="discovery_only",
                evidence_source="workload_discovery",
                source_attr="docker.container_inspect",
                record_ref=f"discovery-report.json:workloads[{w_name}]",
                observed_at=obs_ts,
                rationale="Discovered via Docker API; excluded from OTel telemetry collection (application-layer workload without Phase 01 receiver)",
                missing_info=["runtime_telemetry_metrics", "http_grpc_dependency_edges"],
                properties={
                    "container.id": wid,
                    "container.name": w_name,
                    "container.image.name": w.get("image"),
                    "state": w.get("state"),
                    "health_status": w.get("health_status"),
                    "replica_number": w.get("replica_number"),
                    "command": w.get("command"),
                    "classification_confidence": w.get("confidence"),
                    "classification_evidence": w.get("evidence"),
                    "integration_status": diag.get("bucket"),
                    "integration_reason": diag.get("reason"),
                },
            )
            if host_node_id:
                gb.upsert_edge(
                    source=host_node_id,
                    target=inst_node_id,
                    relation="HOSTS",
                    edge_category="containment",
                    evidence_classification="discovery_only",
                    evidence_source="workload_discovery",
                    source_attr="docker.container_list",
                    record_ref=f"discovery-report.json:workloads[{w_name}]",
                    observed_at=obs_ts,
                    rationale="Container running on Docker host",
                )
            gb.upsert_edge(
                source=inst_node_id,
                target=svc_node_id,
                relation="INSTANCE_OF",
                edge_category="containment",
                evidence_classification="discovery_only",
                evidence_source="workload_discovery",
                source_attr="label:com.docker.compose.service",
                record_ref=f"discovery-report.json:workloads[{w_name}]",
                observed_at=obs_ts,
                rationale="Container instance belongs to logical service",
            )

        # Add all discovered container network attachments (not just the primary collector network)
        for net_name in w.get("networks", []):
            if not net_name:
                continue
            net_node_id = f"network:{net_name}"
            if net_node_id in gb.nodes:
                gb.nodes[net_node_id]["evidence_source"] = "combined"
            else:
                gb.upsert_node(
                    node_id=net_node_id,
                    label=net_name,
                    category="network",
                    technology="docker-network",
                    evidence_classification="discovery_only",
                    evidence_source="workload_discovery",
                    source_attr="docker.network_settings",
                    record_ref=f"discovery-report.json:workloads[{w_name}]",
                    observed_at=obs_ts,
                    rationale="Docker network attached to discovered container",
                    properties={"network.name": net_name},
                )
            edge_id = f"{inst_node_id}--[CONNECTED_TO_NETWORK]-->{net_node_id}"
            if edge_id in gb.edges:
                gb.edges[edge_id]["evidence_source"] = "combined"
            else:
                gb.upsert_edge(
                    source=inst_node_id,
                    target=net_node_id,
                    relation="CONNECTED_TO_NETWORK",
                    edge_category="configuration",
                    evidence_classification="discovery_only",
                    evidence_source="workload_discovery",
                    source_attr="docker.network_settings",
                    record_ref=f"discovery-report.json:workloads[{w_name}]",
                    observed_at=obs_ts,
                    rationale="Container attached to Docker network in runtime metadata (does not imply runtime traffic)",
                )

        # Add discovered exposed/published endpoints
        for ep in w.get("endpoints", []):
            ip = ep.get("ip") or w_name
            port = ep.get("port")
            if not port:
                continue
            ep_label = f"{ip}:{port}"
            ep_node_id = f"endpoint:{ep_label}"
            if ep_node_id not in gb.nodes:
                gb.upsert_node(
                    node_id=ep_node_id,
                    label=ep_label,
                    category="endpoint",
                    technology=tech,
                    internal=True,
                    evidence_classification="discovery_only",
                    evidence_source="workload_discovery",
                    source_attr="docker.ports / exposed_ports",
                    record_ref=f"discovery-report.json:workloads[{w_name}]",
                    observed_at=obs_ts,
                    rationale="Endpoint discovered from container port bindings/image EXPOSE",
                    properties={
                        "ip": ep.get("ip"),
                        "port": port,
                        "public_port": ep.get("public_port"),
                        "protocol": ep.get("protocol"),
                        "network": ep.get("network"),
                        "aliases": ep.get("aliases"),
                    },
                )
            gb.upsert_edge(
                source=inst_node_id,
                target=ep_node_id,
                relation="EXPOSES_ENDPOINT",
                edge_category="configuration",
                evidence_classification="discovery_only",
                evidence_source="workload_discovery",
                source_attr="docker.ports",
                record_ref=f"discovery-report.json:workloads[{w_name}]",
                observed_at=obs_ts,
                rationale="Container exposes network endpoint",
            )

    return {
        "mode": "mode_b_combined_discovery_and_telemetry",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "telemetry_file": mode_a_graph.get("input_file"),
            "discovery_report_file": str(discovery_report_path),
        },
        "summary": {
            "node_count": len(gb.nodes),
            "edge_count": len(gb.edges),
            "telemetry_only_nodes": sum(1 for n in gb.nodes.values() if n.get("evidence_source") == "telemetry"),
            "discovery_only_nodes": sum(1 for n in gb.nodes.values() if n.get("evidence_source") == "workload_discovery"),
            "combined_nodes": sum(1 for n in gb.nodes.values() if n.get("evidence_source") == "combined"),
        },
        "nodes": list(gb.nodes.values()),
        "edges": list(gb.edges.values()),
    }


def compare_mode_a_vs_mode_b(mode_a: dict[str, Any], mode_b: dict[str, Any]) -> dict[str, Any]:
    a_nodes = {n["id"]: n for n in mode_a.get("nodes", [])}
    b_nodes = {n["id"]: n for n in mode_b.get("nodes", [])}
    a_edges = {e["id"]: e for e in mode_a.get("edges", [])}
    b_edges = {e["id"]: e for e in mode_b.get("edges", [])}

    new_nodes = [
        {"id": nid, "label": b_nodes[nid]["label"], "category": b_nodes[nid]["category"], "technology": b_nodes[nid]["technology"]}
        for nid in sorted(set(b_nodes) - set(a_nodes))
    ]
    new_edges = [
        {"id": eid, "relation": b_edges[eid]["relation"], "source": b_edges[eid]["source"], "target": b_edges[eid]["target"]}
        for eid in sorted(set(b_edges) - set(a_edges))
    ]

    a_services = sorted({n["label"] for n in a_nodes.values() if n["category"] == "logical_service"})
    b_services = sorted({n["label"] for n in b_nodes.values() if n["category"] == "logical_service"})
    a_networks = sorted({n["label"] for n in a_nodes.values() if n["category"] == "network"})
    b_networks = sorted({n["label"] for n in b_nodes.values() if n["category"] == "network"})

    return {
        "mode_a_counts": {"nodes": len(a_nodes), "edges": len(a_edges), "logical_services": len(a_services), "networks": len(a_networks)},
        "mode_b_counts": {"nodes": len(b_nodes), "edges": len(b_edges), "logical_services": len(b_services), "networks": len(b_networks)},
        "gained_in_mode_b": {
            "logical_services": sorted(set(b_services) - set(a_services)),
            "networks": sorted(set(b_networks) - set(a_networks)),
            "new_nodes_count": len(new_nodes),
            "new_edges_count": len(new_edges),
            "new_nodes_sample": new_nodes[:25],
        },
        "still_missing_in_both_modes": [
            "Synchronous service-to-service HTTP/REST and gRPC call edges",
            "Attribution of database/cache/broker clients to specific application services",
            "Async message producer-to-broker-to-consumer end-to-end lineage",
            "Dormant external third-party API invocations",
            "Declared resilience parameters (timeouts, retries, circuit breakers, fallbacks)",
        ],
    }
