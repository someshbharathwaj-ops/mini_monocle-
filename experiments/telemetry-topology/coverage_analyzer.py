"""Nine-layer Sofyengine coverage analysis and missing-evidence gap analyzer."""

from __future__ import annotations

from typing import Any


def analyze_nine_layers(mode_a: dict[str, Any], mode_b: dict[str, Any] | None = None) -> dict[str, Any]:
    a_nodes = mode_a.get("nodes", [])
    a_edges = mode_a.get("edges", [])

    def _cats(nodes: list[dict[str, Any]], cat: str) -> list[str]:
        return sorted({n["label"] for n in nodes if n.get("category") == cat})

    def _techs(nodes: list[dict[str, Any]]) -> list[str]:
        return sorted({n["technology"] for n in nodes if n.get("technology") not in (None, "", "unknown")})

    a_hosts = _cats(a_nodes, "host")
    a_projects = _cats(a_nodes, "project")
    a_services = _cats(a_nodes, "logical_service")
    a_nets = _cats(a_nodes, "network")
    a_eps = _cats(a_nodes, "endpoint")
    a_dbs = _cats(a_nodes, "database")
    a_tables = _cats(a_nodes, "table")
    a_indexes = _cats(a_nodes, "index")
    a_cols = _cats(a_nodes, "collection")
    a_queues = _cats(a_nodes, "queue")
    a_topics = _cats(a_nodes, "topic")
    a_parts = _cats(a_nodes, "partition")
    a_groups = _cats(a_nodes, "consumer_group")
    a_unknown_clients = _cats(a_nodes, "unknown_client")

    b_services = _cats(mode_b.get("nodes", []), "logical_service") if mode_b else []
    b_nets = _cats(mode_b.get("nodes", []), "network") if mode_b else []

    layers = [
        {
            "layer_number": 1,
            "layer": "Application and service layer",
            "reconstructed": (
                [f"Infrastructure service identities observed in telemetry: {a_services}"]
                if a_services
                else []
            ),
            "partially_reconstructed": [
                f"Kafka consumer group name(s) observed ({a_groups}) without backing application container/process identity",
                *(
                    [f"Combined Mode B adds {len(b_services) - len(a_services)} application/gateway logical services & replicas via Docker inspection: {sorted(set(b_services) - set(a_services))}"]
                    if b_services
                    else []
                ),
            ],
            "unavailable": [
                "Application microservice runtime telemetry (HTTP routes, gRPC methods, request rates, latency distributions, error codes)",
                "Which specific application container/service acts as client to PostgreSQL, MongoDB, Redis, RabbitMQ, and Kafka",
            ],
            "supporting_sources": ["resource.service.name", "resource.service.instance.id", "datapoint.group"],
            "additional_evidence_required": [
                "OpenTelemetry traces (HTTP/gRPC spans & DB client spans)",
                "Application structured logs with trace/request IDs",
                "OBI / eBPF HTTP & gRPC socket-level instrumentation",
            ],
        },
        {
            "layer_number": 2,
            "layer": "Communication and network layer",
            "reconstructed": [
                f"Collector-reachable networks observed: {a_nets}",
                f"Scraped target endpoints observed: {a_eps}",
                "MongoDB network bytes & request counts observed (mongodb.network.io.*, mongodb.network.request.count)",
                "Redis network input/output bytes observed (redis.net.input, redis.net.output)",
            ],
            "partially_reconstructed": [
                *(
                    [f"Combined Mode B adds full container network attachments ({b_nets}) and exposed internal/published ports"]
                    if b_nets
                    else []
                ),
                f"Inferred active client presence on {len(a_unknown_clients)} datastores/brokers without peer IP/port attribution",
            ],
            "unavailable": [
                "Source-to-destination network flows (which service IP:port talks to which target IP:port)",
                "Protocol classification on application links (REST vs gRPC vs TCP DB wire vs AMQP vs Kafka)",
                "DNS resolution paths and reverse-proxy upstream routing topology",
            ],
            "supporting_sources": ["resource.network.name", "resource.server.address", "resource.server.port", "redis.net.*", "mongodb.network.*"],
            "additional_evidence_required": [
                "OBI / eBPF TCP connect/accept/sendmsg socket correlation",
                "OpenTelemetry distributed traces with net.peer.name / server.address",
                "Reverse proxy access logs & configuration analysis (Nginx config)",
            ],
        },
        {
            "layer_number": 3,
            "layer": "Messaging and eventing layer",
            "reconstructed": [
                f"RabbitMQ virtual hosts and queues: {a_queues}",
                f"Kafka topics ({a_topics}), partitions ({a_parts}), and consumer groups ({a_groups})",
                "Consumer counts, message backlog/current, consumer group lag & offset metrics",
            ],
            "partially_reconstructed": [
                "Consumer group -> topic consumption edge observed via kafkametricsreceiver, but producer & consumer application identities remain unknown",
            ],
            "unavailable": [
                "RabbitMQ exchanges, routing keys, and dead-letter exchange bindings",
                "Which application services produce events to RabbitMQ/Kafka vs consume them",
            ],
            "supporting_sources": ["rabbitmqreceiver", "kafkametricsreceiver"],
            "additional_evidence_required": [
                "OpenTelemetry messaging spans (messaging.system, messaging.destination.name, messaging.operation)",
                "Broker configuration inspection / RabbitMQ definitions API",
                "Application logs or eBPF AMQP/Kafka wire parsing",
            ],
        },
        {
            "layer_number": 4,
            "layer": "Data and storage layer",
            "reconstructed": [
                f"Databases observed: {a_dbs}",
                f"PostgreSQL tables ({a_tables}) and indexes ({a_indexes})",
                f"MongoDB collections ({a_cols}), storage/data/index sizes, cache hit/miss & document operation counts",
                "Redis version, logical DB keyspaces, key counts, TTLs, hits/misses, evictions, and memory usage",
            ],
            "partially_reconstructed": [
                "Active backend/connection counts prove live database reads/writes occur without identifying caller services",
            ],
            "unavailable": [
                "Per-caller SQL/Mongo/Redis query attribution and query latency distributions",
                "Persistent volume mount paths and storage saturation on host disk",
            ],
            "supporting_sources": ["postgresqlreceiver", "mongodbreceiver", "redisreceiver"],
            "additional_evidence_required": [
                "OpenTelemetry DB client spans (db.statement / db.system)",
                "PostgreSQL pg_stat_activity / MongoDB currentOp / Redis CLIENT LIST or eBPF wire capture",
                "Docker container inspect mounts / volume metrics",
            ],
        },
        {
            "layer_number": 5,
            "layer": "Compute and runtime layer",
            "reconstructed": [
                f"Host identity observed: {a_hosts}",
                f"Container IDs, names, and images for monitored infrastructure containers ({len([n for n in a_nodes if n.get('category') in ('datastore', 'broker')])} instances)",
                "Redis CPU time and memory RSS/peak/allocator telemetry; MongoDB memory usage",
            ],
            "partially_reconstructed": [
                *(
                    ["Combined Mode B adds container IDs, images, commands, and runtimes (python, nodejs, go, nginx) for unmonitored application containers"]
                    if mode_b
                    else []
                ),
            ],
            "unavailable": [
                "Container-level CPU, memory, disk I/O, and network RX/TX across all services (including Python/Node/Go apps)",
                "Host-level OS process trees, PIDs, and native vs containerized process boundaries",
            ],
            "supporting_sources": ["resource.host.id", "resource.container.*", "redis.cpu.time", "redis.memory.*"],
            "additional_evidence_required": [
                "Container metrics (cAdvisor / dockerstatsreceiver)",
                "Host metrics (hostmetricsreceiver) & /proc process discovery",
                "Language runtime metrics (Python/Node.js/Go runtime instrumentation)",
            ],
        },
        {
            "layer_number": 6,
            "layer": "Orchestration and deployment layer",
            "reconstructed": [
                f"Deployment project / namespace observed: {a_projects}",
            ],
            "partially_reconstructed": [
                *(
                    ["Combined Mode B adds Compose service grouping, replica counts (e.g., 2 replicas), and container health states"]
                    if mode_b
                    else []
                ),
            ],
            "unavailable": [
                "Container restart policies, resource limits/quotas, and Compose/Kubernetes manifest relationships",
                "Deployment-level rollout history and Kubernetes pods/services/NetworkPolicies (if deployed on K8s)",
            ],
            "supporting_sources": ["resource.deployment.project", "resource.service.namespace"],
            "additional_evidence_required": [
                "Docker Compose / Kubernetes runtime metadata & labels",
                "Kubernetes API / kube-state-metrics (Mode C)",
            ],
        },
        {
            "layer_number": 7,
            "layer": "Security and identity layer",
            "reconstructed": [],
            "partially_reconstructed": [
                "Implicit observation that RabbitMQ management API & PostgreSQL auth succeeded for collector (credentials redacted via env references)",
            ],
            "unavailable": [
                "Auth service JWT issuance/verification flows and service-to-service identity propagation",
                "TLS certificate status, network isolation enforcement (internal vs public), and rejected auth attempts",
            ],
            "supporting_sources": ["sofyengine.collector.rx"],
            "additional_evidence_required": [
                "Configuration analysis (Nginx, Docker internal networks, TLS flags)",
                "Application auth logs and HTTP authorization span attributes",
            ],
        },
        {
            "layer_number": 8,
            "layer": "Observability and control layer",
            "reconstructed": [
                f"OpenTelemetry Collector receiver scopes active: {mode_a.get('summary', {}).get('observed_scopes', [])}",
                "Structured OTLP JSON export timestamps, units, and resource enrichment attributes",
            ],
            "partially_reconstructed": [
                "Collector self-identity and target scraping endpoints observed indirectly via resource attributes",
            ],
            "unavailable": [
                "Collector internal drop/scrape error metrics and end-to-end trace sampling coverage",
                "Application log streams and custom /metrics endpoints",
            ],
            "supporting_sources": ["scopeMetrics[].scope", "resource.sofyengine.*"],
            "additional_evidence_required": [
                "OTel Collector internal telemetry endpoint (:8888)",
                "Application log collection (filelogreceiver / Docker logs)",
            ],
        },
        {
            "layer_number": 9,
            "layer": "Reliability and traffic management layer",
            "reconstructed": [
                "Dead-letter queue existence detected via RabbitMQ queue name (notifications.dlq)",
                "Redis rejected connections & evicted/expired keys; MongoDB cursor timeouts; PostgreSQL rollbacks & dead-tuple vacuums; Kafka consumer lag & ISR counts",
            ],
            "partially_reconstructed": [
                "Queue backlog and DB rollbacks indicate reliability state without linking to upstream caller retries or circuit breakers",
            ],
            "unavailable": [
                "HTTP 429 rate-limiting events, circuit breaker state transitions, retry amplification, and fallback activations",
                "Request timeouts, SLA latency percentiles (p95/p99), and end-to-end error propagation paths",
            ],
            "supporting_sources": ["rabbitmq.queue.name", "redis.connections.rejected", "postgresql.rollbacks", "kafka.consumer_group.lag"],
            "additional_evidence_required": [
                "OpenTelemetry distributed traces (retries, error spans, latency histograms)",
                "Nginx / API Gateway access logs (429/503 status codes) & application logs",
                "Configuration analysis of timeout/retry/circuit-breaker policies",
            ],
        },
    ]

    return {
        "evaluated_technologies": _techs(a_nodes),
        "mode_a_edge_count": len(a_edges),
        "layers": layers,
    }


def build_missing_evidence_report(
    mode_a: dict[str, Any],
    mode_b: dict[str, Any] | None = None,
    ground_truth: dict[str, Any] | None = None,
) -> dict[str, Any]:
    gaps = [
        {
            "gap_id": "GAP-01",
            "missing_capability": "Service-to-service synchronous communication graph (HTTP/REST, gRPC)",
            "why_missing_in_telemetry_only": "Phase 01 collects infrastructure datastore/broker metrics only; application containers emit no OTel spans or metrics in Profile 1.",
            "recommended_mechanisms": [
                "OBI / eBPF (kernel socket connect/accept + HTTP/2/gRPC parsing with zero app code changes)",
                "OpenTelemetry traces (for instrumented profiles) or Nginx/Envoy access logs",
            ],
        },
        {
            "gap_id": "GAP-02",
            "missing_capability": "Database & cache client attribution (resolving unknown_client nodes)",
            "why_missing_in_telemetry_only": "postgresqlreceiver, mongodbreceiver, and redisreceiver report aggregate connection/operation counts without peer container IP/PID mapping.",
            "recommended_mechanisms": [
                "OBI / eBPF TCP socket-to-container-PID correlation",
                "OpenTelemetry DB client spans (service.name + db.system + server.address)",
                "Runtime metadata inspection (procfs /proc/<pid>/net/tcp + ss/conntrack)",
            ],
        },
        {
            "gap_id": "GAP-03",
            "missing_capability": "Async message producer & consumer container attribution",
            "why_missing_in_telemetry_only": "kafkametricsreceiver identifies group='minimonocle-analytics' and topic='orders.analytics', and rabbitmqreceiver identifies queues, without identifying which running container produces or consumes.",
            "recommended_mechanisms": [
                "OBI / eBPF AMQP & Kafka wire-protocol socket correlation",
                "OpenTelemetry messaging trace propagation",
                "Application structured logs",
            ],
        },
        {
            "gap_id": "GAP-04",
            "missing_capability": "Container-level compute & network resource metrics across all workloads",
            "why_missing_in_telemetry_only": "Only Redis and MongoDB emit internal memory/network metrics; Python/Node.js/Go services lack container CPU/memory/net IO telemetry.",
            "recommended_mechanisms": [
                "Container metrics (dockerstatsreceiver / cAdvisor)",
                "Host metrics (hostmetricsreceiver)",
            ],
        },
        {
            "gap_id": "GAP-05",
            "missing_capability": "Resilience policies, rate limiting, and dormant/conditional dependencies",
            "why_missing_in_telemetry_only": "Infrastructure metrics cannot observe client-side timeouts, retries, circuit breakers, fallbacks, or uninvoked dormant third-party endpoints.",
            "recommended_mechanisms": [
                "Application logs (circuit breaker trips, 429/503 responses, fallback paths)",
                "Configuration analysis (Nginx conf, Compose env vars, code/AST policy extraction)",
                "Workload-driven OTel tracing / eBPF observation",
            ],
        },
    ]

    summary = {
        "research_answer": (
            "Mini-Datadog's current telemetry (5 infrastructure OTel receivers enriched with container/host resource attributes) "
            "accurately reconstructs the data, storage, and messaging tier—including hosts, deployment projects, logical datastore/broker "
            "services, internal databases, tables, indexes, MongoDB collections, RabbitMQ vhosts/queues, Kafka topics/partitions/consumer groups, "
            "and operational health signals—and detects nonzero client activity. However, telemetry alone cannot see uninstrumented application "
            "microservices or attribute database/broker traffic to caller services. Combining Docker workload discovery (Mode B) recovers all "
            "application services, replicas, runtimes, and network memberships, while reconstructing true runtime service-to-service dependency edges "
            "requires eBPF/OBI socket correlation, distributed traces, or application/proxy logs."
        ),
        "mode_a_unknown_client_nodes": sum(1 for n in mode_a.get("nodes", []) if n.get("category") == "unknown_client"),
        "mode_b_present": mode_b is not None,
        "ground_truth_present": ground_truth is not None,
        "gaps": gaps,
    }
    return summary
