# Mini-Monocle — Distributed System Discovery Testbed

Mini-Monocle extends the original chaos experiment planning prototype into a heterogeneous, multi-language distributed microservice testbed designed to benchmark **Mini-Datadog**, an independent automatic environment and dependency discovery engine.

> **Important:** Mini-Monocle does **not** expose architecture metadata to Mini-Datadog (outside the preserved legacy `/dependencies` endpoint used strictly by the original `main.py` planner). Mini-Datadog must independently discover processes, containers, networks, protocols, datastores, and dependencies.

---

## Architecture Overview

```mermaid
flowchart LR
    Client["Workload Generator / Client"] -->|"HTTP/REST (8080)"| GW["API Gateway (Nginx)"]
    GW -->|"Reverse Proxy"| AUTH["Auth Service (Node.js :8004)"]
    GW -->|"Reverse Proxy"| ORDER["Order Service (Python/FastAPI :8000)"]
    GW -->|"Reverse Proxy"| PROD["Product Service x2 (Node.js :8005)"]
    GW -->|"Reverse Proxy"| PAY["Payment Service (Python/FastAPI :8001)"]
    GW -->|"Reverse Proxy"| REC["Recommendation Service x2 (Python/FastAPI :8002)"]

    ORDER -->|"REST + JWT"| AUTH
    ORDER -->|"REST"| PROD
    ORDER -->|"gRPC / HTTP2 (:50051)"| INV["Inventory Service (Go :50051 / :8003)"]
    ORDER -->|"REST + Idempotency + Circuit Breaker"| PAY
    ORDER -->|"REST + Fallback"| REC
    ORDER -->|"AMQP Publish"| RMQ[("RabbitMQ (:5672)")]
    ORDER -->|"Kafka Produce"| KAFKA[("Kafka KRaft (:9092)")]

    PAY -->|"TCP Pool (PostgreSQL)"| PG[("PostgreSQL 16 (:5432)")]
    PROD -->|"MongoDB Wire Pool"| MONGO[("MongoDB 7 (:27017)")]
    REC -->|"RESP Cache"| REDIS[("Redis 7 (:6379)")]

    RMQ -->|"AMQP Consumer + ACK/DLQ"| NOTIF["Notification Service (Python :8006)"]
    KAFKA -->|"Kafka Consumer Group"| ANALYTICS["Analytics Service (Python :8007)"]

    WORKER["Background Worker (Python :8008)"] -.->|"Scheduled Health Poll"| ORDER
    WORKER -.->|"Scheduled Health Poll"| PAY
    WORKER -.->|"Scheduled Cache Warm"| REC
    WORKER -.->|"RESP Heartbeat"| REDIS

    PAY -.->|"Dormant (amount >= 1000 / X-Fraud-Check)"| EXT["External Mock API (:8099)"]
    NOTIF -.->|"Dormant (notify_webhook=true)"| EXT
    WORKER -.->|"Dormant (audit=true)"| EXT
```

---

## Services & Infrastructure

| Component | Technology | Ports | Role / Communication |
|---|---|---|---|
| **API Gateway** | Nginx 1.27 | `8080` | Reverse proxy, rate limiting (`20r/s`), request IDs, `/nginx_status` |
| **Order Service** | Python / FastAPI | `8000` | End-to-end orchestrator (REST, gRPC, RabbitMQ, Kafka) + preserved `/dependencies` |
| **Payment Service** | Python / FastAPI | `8001` | PostgreSQL connection pool, `Idempotency-Key`, dormant fraud API |
| **Recommendation Service** | Python / FastAPI | `8002` | Redis read-through cache with fallback |
| **Inventory Service** | Go 1.22 / gRPC | `50051` (gRPC), `8003` (HTTP) | Thread-safe stock reservation/release over HTTP/2 Protobuf |
| **Auth Service** | Node.js / Express | `8004` | HS256 JWT issue/verify, sliding-window rate limiter |
| **Product Service** | Node.js / Express | `8005` | Product catalog CRUD backed by MongoDB |
| **Notification Service** | Python / Pika | `8006` | RabbitMQ consumer with manual ACKs & Dead-Letter Queue (`notifications.dlq`) |
| **Analytics Service** | Python / Kafka | `8007` | Kafka KRaft consumer aggregating order counts and revenue |
| **Background Worker** | Python / Asyncio | `8008` | Scheduled health probes, Redis cache warming, dormant audit export |
| **External Mock API** | Python / FastAPI | `8099` | Simulated third-party fraud/webhook/audit service (dormant by default) |
| **Datastores & Brokers** | Postgres 16, Mongo 7, Redis 7, RabbitMQ 3.13, Kafka 3.8 (KRaft) | Internal in Compose Full | Named volumes, internal-only `data_net` in Docker Compose |

---

## Controlled Resilience & Architectural Weaknesses

- **Resilience mechanisms:** Circuit breaker (`Order -> Payment`), configurable exponential-backoff retries (`Order -> Inventory`), fallback (`Order -> Recommendation`, `Recommendation -> baseline` when Redis is down), connection pooling (`Payment -> Postgres`, `Product -> MongoDB`), rate limiting (`Nginx`, `Auth`), RabbitMQ manual ACKs + DLQ, `Idempotency-Key` in `Payment`, graceful shutdown & `/health` checks.
- **Controlled weaknesses (local testbed only):**
  - `Payment` outage or PostgreSQL failure returns `503` with **no local fallback** on the critical path.
  - `INVENTORY_MAX_RETRIES` can be increased (e.g. `INVENTORY_MAX_RETRIES=6`) to simulate excessive retry storms.

---

## Deployment Modes & Resource Estimates

### Estimated Resource Requirements

| Profile / Mode | Running Containers / Processes | Est. RAM | Est. vCPU | Est. Disk (Images + Volumes) |
|---|---|---|---|---|
| **Minimal Profile** (`docker-compose.minimal.yml`) | 7 containers (`api-gateway`, `order`, `payment`, `recommendation`, `auth`, `postgres`, `redis`) | ~1.0–1.5 GB | 1–2 vCPU | ~1.5 GB |
| **Full Profile** (`docker-compose.yml`) | 18 containers (all 11 services incl. x2 replicas + 5 datastores/brokers) | ~3.5–4.5 GB | 2–4 vCPU | ~4.5 GB |
| **Mode A (Native + Mixed)** | 5 infra containers + 10 native processes | ~2.5–3.5 GB | 2–4 vCPU | ~2.5 GB |
| **Mode C (Kubernetes Kind/Minikube)** | 4 namespaces, 5 StatefulSets, 11 Deployments (13 pods) | ~4.5–6.0 GB | 4 vCPU | ~5.0 GB |
| **Obs Profile 3 Overlay** | Adds `otel-collector`, `jaeger`, `prometheus` | +0.8–1.2 GB | +1 vCPU | +1.0 GB |

### Mode A — Native and Mixed Execution (Linux / macOS)

```bash
# Start containerized Postgres, MongoDB, Redis, RabbitMQ, Kafka + native app processes:
./deploy/native/start-mixed.sh full     # or: ./deploy/native/start-mixed.sh minimal
./deploy/native/status.sh
./deploy/native/stop-mixed.sh --with-infra
```

### Mode B — Docker Compose

```bash
# Minimal profile (resource-constrained hosts)
docker compose -f docker-compose.minimal.yml up -d --build

# Full profile (Uninstrumented — default Profile 1)
docker compose up -d --build
```

### Mode C — Kubernetes (Kind / Minikube)

```bash
./deploy/k8s/deploy.sh                   # Profile 1 (Uninstrumented)
./deploy/k8s/deploy.sh --with-observability
./deploy/k8s/teardown.sh
```

---

## Observability Profiles

1. **Profile 1 — Uninstrumented (default, `OBSERVABILITY_PROFILE=uninstrumented`):** No OpenTelemetry SDK initialized, no `/metrics` endpoints exposed, no Prometheus/Jaeger deployed.
2. **Profile 2 — Infrastructure (`deploy/compose/docker-compose.obs-infra.yml`):** Structured JSON logs, `/metrics` endpoints enabled, Prometheus + Postgres/Redis exporters:
   ```bash
   docker compose -f docker-compose.yml -f deploy/compose/docker-compose.obs-infra.yml up -d --build
   ```
3. **Profile 3 — Fully Instrumented (`deploy/compose/docker-compose.obs-full.yml`):** Installs `requirements-otel.txt`, enables OTLP tracing to `otel-collector` -> Jaeger (`:16686`) + Prometheus (`:9090`):
   ```bash
   docker compose -f docker-compose.yml -f deploy/compose/docker-compose.obs-full.yml up -d --build
   ```

---

## Workload Generator & Dynamic Topology Scripts

### Generate Workloads

```bash
python scripts/workload/generator.py --base-url http://localhost:8080 --scenario all
# Individual scenarios: normal | concurrent | bursty | cache-mix | db-heavy | async | dormant | background
```

### Trigger Controlled Topology Changes

```bash
python scripts/topology/topology_ops.py scale-service --mode compose --service product-service --replicas 3
python scripts/topology/topology_ops.py introduce-database --mode compose --port 6380
python scripts/topology/topology_ops.py change-endpoint --mode native --service recommendation-service --port 8012
# Add --dry-run to preview any command without mutating the environment.
```

---

## Original Mini-Monocle Chaos Planner

With `order-service` running on port `8000`, the preserved planner pipeline runs unchanged:

```bash
python main.py
```

---

## Ground Truth Isolation & Validation

- Ground-truth datasets live in `validation/` (`infrastructure_inventory.json`, `service_inventory.json`, `technology_classifications.json`, `communication_protocols.json`, `dependency_graph.json`, `workload_lifecycle_changes.json`, `deployment_modes_expected.json`, `test_workloads.json`).
- `validation/` is excluded from `.dockerignore` and never mounted in Compose, Kubernetes, or application endpoints.
- Validate datasets and isolation invariants:
  ```bash
  python validation/validate_ground_truth.py
  ```

---

## Smoke & Integration Tests

```bash
python -m unittest discover -s tests -v
```

---

## Assumptions & Unsupported Capabilities

- **Test-only credentials:** Default passwords and JWT secrets in `.env.example` and `deploy/k8s/01-config-secrets.yaml` are strictly for local discovery testing.
- **Host toolchain notes:** Building/running Go (`services/inventory`), Docker Compose (`Mode B`), Kubernetes (`Mode C`), and Linux-native bash scripts (`Mode A`) requires Docker, Go 1.22+, and `kubectl`/Kind/Minikube on a Linux/Docker host (not executed on a Windows host lacking Docker/Go/Kubernetes).

---

## Team Collaboration & Branch Workflow

```text
main
├── somesh
├── teammate-1
├── teammate-2
└── teammate-3
```

- `main` is the shared, protected integration branch.
- Each contributor works on a dedicated branch (`somesh`, `teammate-1`, etc.) and merges via reviewed pull requests.
