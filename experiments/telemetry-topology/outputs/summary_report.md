# Telemetry-Based Infrastructure Reconstruction Report

## Research Question
Mini-Datadog's current telemetry (5 infrastructure OTel receivers enriched with container/host resource attributes) accurately reconstructs the data, storage, and messaging tier—including hosts, deployment projects, logical datastore/broker services, internal databases, tables, indexes, MongoDB collections, RabbitMQ vhosts/queues, Kafka topics/partitions/consumer groups, and operational health signals—and detects nonzero client activity. However, telemetry alone cannot see uninstrumented application microservices or attribute database/broker traffic to caller services. Combining Docker workload discovery (Mode B) recovers all application services, replicas, runtimes, and network memberships, while reconstructing true runtime service-to-service dependency edges requires eBPF/OBI socket correlation, distributed traces, or application/proxy logs.

## Mode A — Telemetry-Only Summary
- Nodes reconstructed: `41`
- Edges reconstructed: `49`
- Metric datapoints processed: `338`
- Observed OTel receiver scopes: `github.com/open-telemetry/opentelemetry-collector-contrib/receiver/kafkametricsreceiver, github.com/open-telemetry/opentelemetry-collector-contrib/receiver/mongodbreceiver, github.com/open-telemetry/opentelemetry-collector-contrib/receiver/postgresqlreceiver, github.com/open-telemetry/opentelemetry-collector-contrib/receiver/rabbitmqreceiver, github.com/open-telemetry/opentelemetry-collector-contrib/receiver/redisreceiver`

## Mode B — Combined Discovery + Telemetry Summary
- Nodes: `90` (telemetry-only: `28`, discovery-only: `46`, combined: `16`)
- Edges: `132`
- Logical services gained from discovery: `analytics-service, api-gateway, auth-service, background-worker, external-mock-api, inventory-service, notification-service, order-service, payment-service, product-service, recommendation-service`
- Networks gained from discovery: `mini-monocle-full_app_net, mini-monocle-full_edge_net`

## Mode C — Ground-Truth Validation Summary
- **Mode A Entity Recall:** `5/16` (`0.3125`), Precision: `1.0`
- **Mode B Entity Recall:** `16/16` (`1.0`), Precision: `1.0`
- **Mode A Dependency Relationship Recall:** `0/26` (`0.0`)
- **Mode B Dependency Relationship Recall:** `0/26` (`0.0`)

## Nine-Layer Coverage Overview
### 1. Application and service layer
- **Reconstructed:** 1 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** OpenTelemetry traces (HTTP/gRPC spans & DB client spans), Application structured logs with trace/request IDs, OBI / eBPF HTTP & gRPC socket-level instrumentation

### 2. Communication and network layer
- **Reconstructed:** 4 item(s)
- **Unavailable:** 3 item(s)
- **Additional evidence required:** OBI / eBPF TCP connect/accept/sendmsg socket correlation, OpenTelemetry distributed traces with net.peer.name / server.address, Reverse proxy access logs & configuration analysis (Nginx config)

### 3. Messaging and eventing layer
- **Reconstructed:** 3 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** OpenTelemetry messaging spans (messaging.system, messaging.destination.name, messaging.operation), Broker configuration inspection / RabbitMQ definitions API, Application logs or eBPF AMQP/Kafka wire parsing

### 4. Data and storage layer
- **Reconstructed:** 4 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** OpenTelemetry DB client spans (db.statement / db.system), PostgreSQL pg_stat_activity / MongoDB currentOp / Redis CLIENT LIST or eBPF wire capture, Docker container inspect mounts / volume metrics

### 5. Compute and runtime layer
- **Reconstructed:** 3 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** Container metrics (cAdvisor / dockerstatsreceiver), Host metrics (hostmetricsreceiver) & /proc process discovery, Language runtime metrics (Python/Node.js/Go runtime instrumentation)

### 6. Orchestration and deployment layer
- **Reconstructed:** 1 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** Docker Compose / Kubernetes runtime metadata & labels, Kubernetes API / kube-state-metrics (Mode C)

### 7. Security and identity layer
- **Reconstructed:** 0 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** Configuration analysis (Nginx, Docker internal networks, TLS flags), Application auth logs and HTTP authorization span attributes

### 8. Observability and control layer
- **Reconstructed:** 2 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** OTel Collector internal telemetry endpoint (:8888), Application log collection (filelogreceiver / Docker logs)

### 9. Reliability and traffic management layer
- **Reconstructed:** 2 item(s)
- **Unavailable:** 2 item(s)
- **Additional evidence required:** OpenTelemetry distributed traces (retries, error spans, latency histograms), Nginx / API Gateway access logs (429/503 status codes) & application logs, Configuration analysis of timeout/retry/circuit-breaker policies
