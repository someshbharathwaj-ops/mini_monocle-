"""Mode A: Telemetry-Only Infrastructure Reconstructor.

Reconstructs hosts, deployment projects, logical services, containers,
networks, endpoints, datastores, messaging entities, and behavioral metrics
exclusively from OpenTelemetry JSON/NDJSON exports without any prior knowledge
of the target system.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _decode_attr_value(val_obj: dict[str, Any]) -> Any:
    if not isinstance(val_obj, dict):
        return val_obj
    for key in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if key in val_obj:
            return val_obj[key]
    if "arrayValue" in val_obj:
        return [_decode_attr_value(v) for v in val_obj["arrayValue"].get("values", [])]
    return val_obj


def _attrs_to_dict(attr_list: list[dict[str, Any]] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in attr_list or []:
        k = item.get("key")
        if k:
            out[k] = _decode_attr_value(item.get("value", {}))
    return out


def _ns_to_iso(ns_raw: Any) -> str | None:
    if ns_raw in (None, "", 0, "0"):
        return None
    try:
        ns = int(ns_raw)
    except (TypeError, ValueError):
        return str(ns_raw)
    # Handle synthetic or real unix nanoseconds safely
    secs = ns / 1_000_000_000.0
    try:
        return datetime.fromtimestamp(secs, tz=timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return str(ns_raw)


def _extract_dp_value(dp: dict[str, Any]) -> Any:
    if "asInt" in dp:
        try:
            return int(dp["asInt"])
        except (TypeError, ValueError):
            return dp["asInt"]
    if "asDouble" in dp:
        return float(dp["asDouble"])
    return None


def _parse_otel_records(telemetry_path: Path) -> list[tuple[str, dict[str, Any]]]:
    text = telemetry_path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    records: list[tuple[str, dict[str, Any]]] = []
    if text.startswith("{"):
        try:
            doc = json.loads(text)
            records.append(("line:1", doc))
            return records
        except json.JSONDecodeError:
            pass
    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        records.append((f"line:{idx}", json.loads(stripped)))
    return records


class GraphBuilder:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[str, dict[str, Any]] = {}

    def upsert_node(
        self,
        node_id: str,
        label: str,
        category: str,
        technology: str = "unknown",
        parent: str | None = None,
        internal: bool = False,
        incomplete: bool = False,
        evidence_classification: str = "telemetry_direct",
        evidence_source: str = "telemetry",
        source_attr: str = "",
        record_ref: str = "",
        observed_at: str | None = None,
        rationale: str = "",
        missing_info: list[str] | None = None,
        properties: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        existing = self.nodes.get(node_id)
        if existing is None:
            node = {
                "id": node_id,
                "label": label,
                "category": category,
                "technology": technology or "unknown",
                "parent": parent,
                "internal": internal,
                "incomplete": incomplete,
                "evidence_classification": evidence_classification,
                "evidence_source": evidence_source,
                "evidence": {
                    "source_attribute_or_metric": source_attr,
                    "record_refs": [record_ref] if record_ref else [],
                    "first_observed_at": observed_at,
                    "last_observed_at": observed_at,
                    "classification": evidence_classification,
                    "rationale": rationale,
                    "missing_information": list(missing_info or []),
                },
                "properties": dict(properties or {}),
                "metrics": {},
            }
            self.nodes[node_id] = node
            return node

        if parent and not existing.get("parent"):
            existing["parent"] = parent
        if technology and technology != "unknown" and existing.get("technology") == "unknown":
            existing["technology"] = technology
        ev = existing["evidence"]
        if record_ref and record_ref not in ev["record_refs"] and len(ev["record_refs"]) < 12:
            ev["record_refs"].append(record_ref)
        if observed_at:
            if not ev["first_observed_at"] or observed_at < ev["first_observed_at"]:
                ev["first_observed_at"] = observed_at
            if not ev["last_observed_at"] or observed_at > ev["last_observed_at"]:
                ev["last_observed_at"] = observed_at
        for k, v in (properties or {}).items():
            if v not in (None, "", []):
                existing["properties"].setdefault(k, v)
        for m in missing_info or []:
            if m not in ev["missing_information"]:
                ev["missing_information"].append(m)
        return existing

    def upsert_edge(
        self,
        source: str,
        target: str,
        relation: str,
        edge_category: str = "containment",
        evidence_classification: str = "telemetry_direct",
        evidence_source: str = "telemetry",
        source_attr: str = "",
        record_ref: str = "",
        observed_at: str | None = None,
        rationale: str = "",
        missing_info: list[str] | None = None,
        properties: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        edge_id = f"{source}--[{relation}]-->{target}"
        existing = self.edges.get(edge_id)
        if existing is None:
            edge = {
                "id": edge_id,
                "source": source,
                "target": target,
                "relation": relation,
                "edge_category": edge_category,
                "evidence_classification": evidence_classification,
                "evidence_source": evidence_source,
                "evidence": {
                    "source_attribute_or_metric": source_attr,
                    "record_refs": [record_ref] if record_ref else [],
                    "first_observed_at": observed_at,
                    "last_observed_at": observed_at,
                    "classification": evidence_classification,
                    "rationale": rationale,
                    "missing_information": list(missing_info or []),
                },
                "properties": dict(properties or {}),
            }
            self.edges[edge_id] = edge
            return edge

        ev = existing["evidence"]
        if record_ref and record_ref not in ev["record_refs"] and len(ev["record_refs"]) < 12:
            ev["record_refs"].append(record_ref)
        if observed_at:
            if not ev["first_observed_at"] or observed_at < ev["first_observed_at"]:
                ev["first_observed_at"] = observed_at
            if not ev["last_observed_at"] or observed_at > ev["last_observed_at"]:
                ev["last_observed_at"] = observed_at
        for k, v in (properties or {}).items():
            if v not in (None, "", []):
                existing["properties"].setdefault(k, v)
        return existing


def reconstruct_from_telemetry(telemetry_path: Path) -> dict[str, Any]:
    """Reconstruct infrastructure graph exclusively from OpenTelemetry JSON/NDJSON."""
    records = _parse_otel_records(telemetry_path)
    gb = GraphBuilder(mode="mode_a_telemetry_only")

    # Track per-node latest metric snapshots (avoid summing across repeated scrapes!)
    client_activity_signals: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total_metric_points = 0
    observed_scopes: set[str] = set()
    observed_timestamps: list[str] = []

    for rec_label, doc in records:
        for rm_idx, rm in enumerate(doc.get("resourceMetrics", [])):
            ref = f"{rec_label}/rm:{rm_idx}"
            res_attrs = _attrs_to_dict(rm.get("resource", {}).get("attributes", []))

            # Determine earliest/latest timestamp inside this resourceMetrics block
            rm_timestamps: list[str] = []
            for sm in rm.get("scopeMetrics", []):
                for m in sm.get("metrics", []):
                    for kind in ("sum", "gauge", "histogram"):
                        for dp in m.get(kind, {}).get("dataPoints", []):
                            ts = _ns_to_iso(dp.get("timeUnixNano"))
                            if ts:
                                rm_timestamps.append(ts)
                                observed_timestamps.append(ts)
            obs_ts = max(rm_timestamps) if rm_timestamps else None

            host_id = str(res_attrs.get("host.id") or "")
            project_name = str(res_attrs.get("deployment.project") or res_attrs.get("service.namespace") or "")
            svc_name = str(res_attrs.get("service.name") or "")
            instance_id = str(res_attrs.get("service.instance.id") or res_attrs.get("container.id") or "")
            container_id = str(res_attrs.get("container.id") or "")
            container_name = str(res_attrs.get("container.name") or "")
            image_name = str(res_attrs.get("container.image.name") or "")
            tech = str(res_attrs.get("sofyengine.technology") or res_attrs.get("db.system") or "unknown")
            net_name = str(res_attrs.get("network.name") or "")
            srv_addr = str(res_attrs.get("server.address") or "")
            srv_port = str(res_attrs.get("server.port") or "")

            # Resolve parent container/instance ID cleanly even if standard OTel attributes are partial
            if not instance_id:
                if srv_addr and srv_port:
                    instance_id = f"{srv_addr}:{srv_port}"
                elif svc_name:
                    instance_id = svc_name
                else:
                    instance_id = f"unknown-instance-{rm_idx}"

            inst_node_id = f"workload:{instance_id}"
            inst_incomplete = not bool(container_id and svc_name)
            inst_missing = []
            if not host_id:
                inst_missing.append("host.id")
            if not container_id:
                inst_missing.append("container.id")

            # Host node
            host_node_id = None
            if host_id:
                host_node_id = f"host:{host_id}"
                gb.upsert_node(
                    node_id=host_node_id,
                    label=f"Host {host_id[:12]}",
                    category="host",
                    technology="docker-host",
                    source_attr="resource.host.id",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Directly observed via resource attribute host.id",
                    properties={"host.id": host_id},
                )

            # Deployment project node
            project_node_id = None
            if project_name:
                project_node_id = f"project:{project_name}"
                gb.upsert_node(
                    node_id=project_node_id,
                    label=project_name,
                    category="project",
                    technology="deployment",
                    source_attr="resource.deployment.project",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Directly observed via resource attribute deployment.project",
                    properties={"deployment.project": project_name},
                )
                if host_node_id:
                    gb.upsert_edge(
                        source=host_node_id,
                        target=project_node_id,
                        relation="HOSTS",
                        edge_category="containment",
                        source_attr="resource.host.id + deployment.project",
                        record_ref=ref,
                        observed_at=obs_ts,
                        rationale="Workload belonging to project reported on this host",
                    )

            # Logical service node
            svc_node_id = None
            if svc_name:
                svc_node_id = f"service:{project_name or 'default'}:{svc_name}"
                gb.upsert_node(
                    node_id=svc_node_id,
                    label=svc_name,
                    category="logical_service",
                    technology=tech,
                    source_attr="resource.service.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Directly observed via resource attribute service.name",
                    properties={"service.name": svc_name, "deployment.project": project_name},
                )
                if project_node_id:
                    gb.upsert_edge(
                        source=svc_node_id,
                        target=project_node_id,
                        relation="BELONGS_TO_PROJECT",
                        edge_category="containment",
                        source_attr="resource.service.name + deployment.project",
                        record_ref=ref,
                        observed_at=obs_ts,
                        rationale="Service attributes reference deployment project",
                    )

            # Container / workload instance node
            inst_label = container_name or svc_name or instance_id
            inst_props = {
                "container.id": container_id,
                "container.name": container_name,
                "container.image.name": image_name,
                "service.instance.id": instance_id,
                "db.system": res_attrs.get("db.system"),
                "redis.version": res_attrs.get("redis.version"),
                "rabbitmq.node.name": res_attrs.get("rabbitmq.node.name"),
                "collection_source": res_attrs.get("sofyengine.collection.src"),
                "collector_receiver": res_attrs.get("sofyengine.collector.rx"),
            }
            inst_node = gb.upsert_node(
                node_id=inst_node_id,
                label=inst_label,
                category="datastore" if tech in ("postgresql", "mongodb", "redis") else ("broker" if tech in ("rabbitmq", "kafka") else "workload"),
                technology=tech,
                incomplete=inst_incomplete,
                source_attr="resource.container.id / service.instance.id",
                record_ref=ref,
                observed_at=obs_ts,
                rationale="Directly observed in OpenTelemetry resourceMetrics",
                missing_info=inst_missing,
                properties=inst_props,
            )

            if host_node_id:
                gb.upsert_edge(
                    source=host_node_id,
                    target=inst_node_id,
                    relation="HOSTS",
                    edge_category="containment",
                    source_attr="resource.host.id + container.id",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Resource metrics report container running on host",
                )
            if svc_node_id:
                gb.upsert_edge(
                    source=inst_node_id,
                    target=svc_node_id,
                    relation="INSTANCE_OF",
                    edge_category="containment",
                    source_attr="resource.service.instance.id + service.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Instance attributes bind workload instance to logical service",
                )

            # Network & endpoint entities
            if net_name:
                net_node_id = f"network:{net_name}"
                gb.upsert_node(
                    node_id=net_node_id,
                    label=net_name,
                    category="network",
                    technology="docker-network",
                    source_attr="resource.network.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Directly observed via resource attribute network.name",
                    properties={"network.name": net_name},
                )
                gb.upsert_edge(
                    source=inst_node_id,
                    target=net_node_id,
                    relation="CONNECTED_TO_NETWORK",
                    edge_category="configuration",
                    source_attr="resource.network.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Collector reached workload via declared network",
                )

            if srv_addr and srv_port:
                ep_label = f"{srv_addr}:{srv_port}"
                ep_node_id = f"endpoint:{ep_label}"
                gb.upsert_node(
                    node_id=ep_node_id,
                    label=ep_label,
                    category="endpoint",
                    technology=tech,
                    internal=True,
                    source_attr="resource.server.address + server.port",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Endpoint scraped by OpenTelemetry receiver",
                    properties={"server.address": srv_addr, "server.port": srv_port, "network.name": net_name},
                )
                gb.upsert_edge(
                    source=inst_node_id,
                    target=ep_node_id,
                    relation="EXPOSES_ENDPOINT",
                    edge_category="configuration",
                    source_attr="resource.server.address + server.port",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Receiver scraped this endpoint directly",
                )

            # PostgreSQL sub-resources (database, table, index)
            pg_db = res_attrs.get("postgresql.database.name")
            pg_table = res_attrs.get("postgresql.table.name")
            pg_index = res_attrs.get("postgresql.index.name")
            if pg_db:
                db_id = f"pgdb:{instance_id}:{pg_db}"
                gb.upsert_node(
                    node_id=db_id,
                    label=f"db:{pg_db}",
                    category="database",
                    technology="postgresql",
                    internal=True,
                    source_attr="resource.postgresql.database.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Observed via postgresqlreceiver database resource attributes",
                    properties={"database": pg_db},
                )
                gb.upsert_edge(
                    source=inst_node_id,
                    target=db_id,
                    relation="CONTAINS_DATABASE",
                    edge_category="containment",
                    source_attr="resource.postgresql.database.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="PostgreSQL server hosts this database",
                )
                if pg_table:
                    tbl_id = f"pgtable:{instance_id}:{pg_db}:{pg_table}"
                    gb.upsert_node(
                        node_id=tbl_id,
                        label=f"table:{pg_table}",
                        category="table",
                        technology="postgresql",
                        internal=True,
                        source_attr="resource.postgresql.table.name",
                        record_ref=ref,
                        observed_at=obs_ts,
                        rationale="Observed via postgresqlreceiver table metrics",
                        properties={"database": pg_db, "table": pg_table},
                    )
                    gb.upsert_edge(
                        source=db_id,
                        target=tbl_id,
                        relation="CONTAINS_TABLE",
                        edge_category="containment",
                        source_attr="resource.postgresql.table.name",
                        record_ref=ref,
                        observed_at=obs_ts,
                        rationale="Database contains table",
                    )
                    if pg_index:
                        idx_id = f"pgindex:{instance_id}:{pg_db}:{pg_table}:{pg_index}"
                        gb.upsert_node(
                            node_id=idx_id,
                            label=f"index:{pg_index}",
                            category="index",
                            technology="postgresql",
                            internal=True,
                            source_attr="resource.postgresql.index.name",
                            record_ref=ref,
                            observed_at=obs_ts,
                            rationale="Observed via postgresqlreceiver index metrics",
                            properties={"index": pg_index, "table": pg_table},
                        )
                        gb.upsert_edge(
                            source=tbl_id,
                            target=idx_id,
                            relation="CONTAINS_INDEX",
                            edge_category="containment",
                            source_attr="resource.postgresql.index.name",
                            record_ref=ref,
                            observed_at=obs_ts,
                            rationale="Table contains index",
                        )

            # RabbitMQ sub-resources (vhost, queue)
            rmq_vhost = res_attrs.get("rabbitmq.vhost.name")
            rmq_queue = res_attrs.get("rabbitmq.queue.name")
            if rmq_vhost is not None and rmq_vhost != "":
                vhost_id = f"rmqvhost:{instance_id}:{rmq_vhost}"
                gb.upsert_node(
                    node_id=vhost_id,
                    label=f"vhost:{rmq_vhost}",
                    category="vhost",
                    technology="rabbitmq",
                    internal=True,
                    source_attr="resource.rabbitmq.vhost.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="Observed via rabbitmqreceiver vhost resource attributes",
                    properties={"vhost": rmq_vhost, "node": res_attrs.get("rabbitmq.node.name")},
                )
                gb.upsert_edge(
                    source=inst_node_id,
                    target=vhost_id,
                    relation="CONTAINS_VHOST",
                    edge_category="containment",
                    source_attr="resource.rabbitmq.vhost.name",
                    record_ref=ref,
                    observed_at=obs_ts,
                    rationale="RabbitMQ broker contains virtual host",
                )
                if rmq_queue:
                    q_id = f"rmqqueue:{instance_id}:{rmq_vhost}:{rmq_queue}"
                    gb.upsert_node(
                        node_id=q_id,
                        label=f"queue:{rmq_queue}",
                        category="queue",
                        technology="rabbitmq",
                        internal=True,
                        source_attr="resource.rabbitmq.queue.name",
                        record_ref=ref,
                        observed_at=obs_ts,
                        rationale="Observed via rabbitmqreceiver queue metrics",
                        properties={"queue": rmq_queue, "vhost": rmq_vhost},
                    )
                    gb.upsert_edge(
                        source=vhost_id,
                        target=q_id,
                        relation="CONTAINS_QUEUE",
                        edge_category="containment",
                        source_attr="resource.rabbitmq.queue.name",
                        record_ref=ref,
                        observed_at=obs_ts,
                        rationale="Virtual host contains queue",
                    )

            # Parse scopeMetrics & dataPoints
            for sm in rm.get("scopeMetrics", []):
                scope_name = sm.get("scope", {}).get("name", "unknown")
                observed_scopes.add(scope_name)
                for m in sm.get("metrics", []):
                    m_name = m.get("name", "")
                    m_unit = m.get("unit", "")
                    m_desc = m.get("description", "")

                    for kind in ("sum", "gauge", "histogram"):
                        if kind not in m:
                            continue
                        kind_block = m[kind]
                        is_monotonic = kind_block.get("isMonotonic")
                        temporality = kind_block.get("aggregationTemporality")

                        for dp in kind_block.get("dataPoints", []):
                            total_metric_points += 1
                            dp_attrs = _attrs_to_dict(dp.get("attributes", []))
                            dp_val = _extract_dp_value(dp)
                            dp_ts = _ns_to_iso(dp.get("timeUnixNano")) or obs_ts

                            # Choose best entity to attach the metric record to
                            target_metric_node = inst_node
                            if pg_table and tech == "postgresql":
                                target_metric_node = gb.nodes.get(f"pgtable:{instance_id}:{pg_db}:{pg_table}", inst_node)
                            elif pg_db and tech == "postgresql":
                                target_metric_node = gb.nodes.get(f"pgdb:{instance_id}:{pg_db}", inst_node)
                            elif rmq_queue and tech == "rabbitmq":
                                target_metric_node = gb.nodes.get(f"rmqqueue:{instance_id}:{rmq_vhost}:{rmq_queue}", inst_node)

                            # MongoDB database & collection discovery from datapoint attributes
                            mongo_db = dp_attrs.get("db.namespace")
                            mongo_col = dp_attrs.get("collection")
                            if tech == "mongodb" and mongo_db:
                                mdb_id = f"mongodb:{instance_id}:{mongo_db}"
                                gb.upsert_node(
                                    node_id=mdb_id,
                                    label=f"db:{mongo_db}",
                                    category="database",
                                    technology="mongodb",
                                    internal=True,
                                    source_attr="datapoint.db.namespace",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="Observed via mongodbreceiver datapoint attribute db.namespace",
                                    properties={"database": mongo_db},
                                )
                                gb.upsert_edge(
                                    source=inst_node_id,
                                    target=mdb_id,
                                    relation="CONTAINS_DATABASE",
                                    edge_category="containment",
                                    source_attr="datapoint.db.namespace",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="MongoDB server reports metrics for database namespace",
                                )
                                target_metric_node = gb.nodes[mdb_id]
                                if mongo_col:
                                    mcol_id = f"mongocol:{instance_id}:{mongo_db}:{mongo_col}"
                                    gb.upsert_node(
                                        node_id=mcol_id,
                                        label=f"collection:{mongo_col}",
                                        category="collection",
                                        technology="mongodb",
                                        internal=True,
                                        source_attr="datapoint.collection",
                                        record_ref=ref,
                                        observed_at=dp_ts,
                                        rationale="Observed via mongodbreceiver datapoint attribute collection",
                                        properties={"database": mongo_db, "collection": mongo_col},
                                    )
                                    gb.upsert_edge(
                                        source=mdb_id,
                                        target=mcol_id,
                                        relation="CONTAINS_COLLECTION",
                                        edge_category="containment",
                                        source_attr="datapoint.collection",
                                        record_ref=ref,
                                        observed_at=dp_ts,
                                        rationale="MongoDB database contains collection",
                                    )
                                    target_metric_node = gb.nodes[mcol_id]

                            # Redis logical db keyspace discovery
                            redis_db = dp_attrs.get("db")
                            if tech == "redis" and redis_db is not None:
                                rdb_id = f"redisdb:{instance_id}:db{redis_db}"
                                gb.upsert_node(
                                    node_id=rdb_id,
                                    label=f"redis-db:{redis_db}",
                                    category="database",
                                    technology="redis",
                                    internal=True,
                                    source_attr="datapoint.db",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="Observed via redisreceiver keyspace attribute db",
                                    properties={"db_index": str(redis_db)},
                                )
                                gb.upsert_edge(
                                    source=inst_node_id,
                                    target=rdb_id,
                                    relation="CONTAINS_DATABASE",
                                    edge_category="containment",
                                    source_attr="datapoint.db",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="Redis instance reports keyspace metrics for logical DB",
                                )
                                target_metric_node = gb.nodes[rdb_id]

                            # Kafka topic, partition, and consumer group discovery
                            topic = dp_attrs.get("topic")
                            partition = dp_attrs.get("partition")
                            group = dp_attrs.get("group")
                            if tech == "kafka" and topic:
                                topic_id = f"kafkatopic:{instance_id}:{topic}"
                                gb.upsert_node(
                                    node_id=topic_id,
                                    label=f"topic:{topic}",
                                    category="topic",
                                    technology="kafka",
                                    internal=True,
                                    source_attr="datapoint.topic",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="Observed via kafkametricsreceiver datapoint attribute topic",
                                    properties={"topic": topic},
                                )
                                gb.upsert_edge(
                                    source=inst_node_id,
                                    target=topic_id,
                                    relation="CONTAINS_TOPIC",
                                    edge_category="containment",
                                    source_attr="datapoint.topic",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="Kafka broker cluster hosts topic",
                                )
                                target_metric_node = gb.nodes[topic_id]
                                if partition is not None:
                                    part_id = f"kafkapart:{instance_id}:{topic}:{partition}"
                                    gb.upsert_node(
                                        node_id=part_id,
                                        label=f"partition:{partition}",
                                        category="partition",
                                        technology="kafka",
                                        internal=True,
                                        source_attr="datapoint.partition",
                                        record_ref=ref,
                                        observed_at=dp_ts,
                                        rationale="Observed via kafkametricsreceiver partition metrics",
                                        properties={"topic": topic, "partition": str(partition)},
                                    )
                                    gb.upsert_edge(
                                        source=topic_id,
                                        target=part_id,
                                        relation="CONTAINS_PARTITION",
                                        edge_category="containment",
                                        source_attr="datapoint.partition",
                                        record_ref=ref,
                                        observed_at=dp_ts,
                                        rationale="Kafka topic contains partition",
                                    )
                                    target_metric_node = gb.nodes[part_id]

                            if tech == "kafka" and group:
                                grp_id = f"kafkagroup:{instance_id}:{group}"
                                gb.upsert_node(
                                    node_id=grp_id,
                                    label=f"consumer-group:{group}",
                                    category="consumer_group",
                                    technology="kafka",
                                    incomplete=True,
                                    source_attr="datapoint.group",
                                    record_ref=ref,
                                    observed_at=dp_ts,
                                    rationale="Consumer group name observed in Kafka metrics; backing application container/process is unknown in telemetry-only mode",
                                    missing_info=["backing_application_service", "backing_container_id"],
                                    properties={"group": group},
                                )
                                if topic:
                                    gb.upsert_edge(
                                        source=grp_id,
                                        target=f"kafkatopic:{instance_id}:{topic}",
                                        relation="CONSUMES_TOPIC",
                                        edge_category="runtime_behaviour",
                                        source_attr="datapoint.group + topic",
                                        record_ref=ref,
                                        observed_at=dp_ts,
                                        rationale="Observed consumer group offset/lag metrics on topic",
                                    )
                                target_metric_node = gb.nodes[grp_id]

                            # Store latest behavioral metric entry (never summing repeated snapshots)
                            attr_suffix = ",".join(f"{k}={v}" for k, v in sorted(dp_attrs.items()))
                            m_key = f"{m_name}[{attr_suffix}]" if attr_suffix else m_name
                            prev_metric = target_metric_node["metrics"].get(m_key)
                            if prev_metric is None or (dp_ts and (not prev_metric["timestamp"] or dp_ts >= prev_metric["timestamp"])):
                                target_metric_node["metrics"][m_key] = {
                                    "name": m_name,
                                    "value": dp_val,
                                    "unit": m_unit,
                                    "metric_type": kind,
                                    "is_monotonic": is_monotonic,
                                    "aggregation_temporality": temporality,
                                    "attributes": dp_attrs,
                                    "timestamp": dp_ts,
                                    "scope": scope_name,
                                    "description": m_desc,
                                    "record_ref": ref,
                                }

                            # Record behavioral evidence of active unknown clients (without fabricating identities!)
                            if dp_val is not None and isinstance(dp_val, (int, float)) and dp_val > 0:
                                if m_name in (
                                    "postgresql.backends",
                                    "postgresql.operations",
                                    "postgresql.commits",
                                    "redis.clients.connected",
                                    "redis.keyspace.hits",
                                    "mongodb.connection.count",
                                    "mongodb.operation.count",
                                    "rabbitmq.consumer.count",
                                    "rabbitmq.message.current",
                                ):
                                    client_activity_signals[inst_node_id].append(
                                        {
                                            "metric": m_name,
                                            "value": dp_val,
                                            "timestamp": dp_ts,
                                            "record_ref": ref,
                                            "tech": tech,
                                        }
                                    )

    # Represent unattributed active client activity explicitly as unknown client nodes (dashed amber inferred edges)
    for target_id, signals in client_activity_signals.items():
        target_node = gb.nodes[target_id]
        latest_sig = signals[-1]
        unknown_id = f"unknown_client:{target_id}"
        gb.upsert_node(
            node_id=unknown_id,
            label=f"Unknown Client ({target_node['label']})",
            category="unknown_client",
            technology="unknown",
            incomplete=True,
            evidence_classification="inferred_telemetry",
            source_attr=latest_sig["metric"],
            record_ref=latest_sig["record_ref"],
            observed_at=latest_sig["timestamp"],
            rationale=f"Active connections/operations observed via {latest_sig['metric']}={latest_sig['value']}, but client service identity is absent from infrastructure metrics",
            missing_info=["client_service_name", "client_container_id", "source_ip_and_pid", "trace_or_ebpf_socket_correlation"],
            properties={"observed_signals": [s["metric"] for s in signals[:5]]},
        )
        gb.upsert_edge(
            source=unknown_id,
            target=target_id,
            relation="ACTIVE_CLIENT_OBSERVED",
            edge_category="inferred_communication",
            evidence_classification="inferred_telemetry",
            source_attr=latest_sig["metric"],
            record_ref=latest_sig["record_ref"],
            observed_at=latest_sig["timestamp"],
            rationale=f"Inferred active client interaction because {latest_sig['metric']} reported nonzero activity ({latest_sig['value']}); client identity remains unknown without traces, logs, or eBPF",
            missing_info=["client_identity", "call_direction_protocol_trace"],
        )

    return {
        "mode": "mode_a_telemetry_only",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_file": str(telemetry_path),
        "summary": {
            "total_records": len(records),
            "total_metric_datapoints": total_metric_points,
            "observed_scopes": sorted(observed_scopes),
            "node_count": len(gb.nodes),
            "edge_count": len(gb.edges),
            "time_window": {
                "earliest": min(observed_timestamps) if observed_timestamps else None,
                "latest": max(observed_timestamps) if observed_timestamps else None,
            },
        },
        "nodes": list(gb.nodes.values()),
        "edges": list(gb.edges.values()),
    }
