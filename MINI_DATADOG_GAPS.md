# Mini-Datadog ΓÇö Gaps, Untested Functionality & Defect Register

**Workspace:** `d:\college\software\mini_monocle-`  
**Branch:** `mini-datadog`  
**Scope:** Gap analysis and future recommendations only (no code or config changes applied).

---

## 1. Missing Capabilities

### 1.1 Application-Level Observability (Phase 02+ Scope)
- **No Application Metric Receivers:** `nginx`, `python`, `nodejs`, `go`, and `mysql` workloads are classified (partially) by `technology/`, but `resolver/template.go` and `resolver/receiver.go` only configure 5 infrastructure receivers (`redis`, `postgresql`, `mongodb`, `rabbitmq`, `kafkametrics`). All application services are placed in `ResolutionPlan.Unsupported`.
- **No Distributed Tracing:** `output/otel.go` only emits `metrics/instance_X` pipelines. There is no `otlp` receiver, trace pipeline, or span exporter.
- **No Log Collection:** There is no `filelogreceiver`, Docker JSON-file log scraper, or `logs` pipeline.
- **No Container / Host Resource Telemetry:** Neither `dockerstatsreceiver` (container CPU, memory, network I/O, disk I/O) nor `hostmetricsreceiver` is configured.
- **No Runtime Service-to-Service Dependency Attribution:** Without distributed traces, eBPF/OBI socket correlation, or proxy/app logs, Mini-Datadog cannot identify *which* banking service calls PostgreSQL/MongoDB/Redis/RabbitMQ/Kafka or calls another microservice over HTTP/gRPC (Mode A can only emit `unknown_client` placeholder nodes).

### 1.2 Non-Docker Runtime Discovery
- **Kubernetes Discovery (`detector/kubernetes.go`, `listener/kubernetes.go`, `collector/pod.go`):** Only checks `KUBECONFIG`, `KUBERNETES_SERVICE_HOST`, and `KUBERNETES_SERVICE_PORT` env vars; `KubernetesListener` and `PodCollectorConfig` are empty struct stubs.
- **Direct Containerd Discovery (`detector/containerd.go`, `detector/capabilities.go`):** Despite its filename, `detector/containerd.go` uses the Docker Engine API (`github.com/moby/moby/client`), not containerd's gRPC socket.
- **Native Host Process Discovery (`listener/process.go`, `collector/process.go`):** Empty struct stubs; no Linux `/proc` or Windows process tree enumeration exists.

### 1.3 Integration & Classification Coverage Gaps
- **MySQL Integration Missing:** `technology/database.go` classifies `mysql` / `mariadb`, but no `MySQLBuilder` or template exists in `resolver/`.
- **Go Service Classification Too Narrow (`technology/application.go:63-78`):** Relies on `inventory-service` in command, `golang` in image name, or port `50051` (gRPC). Compiled Go services in Alpine/Scratch images exposing HTTP ports (e.g., `8080`, `8000`) will classify as `unknown`.
- **Docker `*_FILE` Secrets Unsupported (`resolver/template.go`):** Credentials stored in mounted secret files (`POSTGRES_PASSWORD_FILE`, `RABBITMQ_DEFAULT_PASS_FILE`, etc.) are not read.
- **TLS Client Certificates in `docker` CLI (`collector/`):** Remote Docker endpoints requiring `DOCKER_TLS_VERIFY` / `DOCKER_CERT_PATH` are supported in `detector/docker.go`'s Moby Go client, but those TLS env vars are not passed to `docker` CLI commands in `collector/`.

---

## 2. Untested Functionality

All 6 existing Go tests in `tests/phase01_test.go` are **unit tests using synthetic structs or synthetic JSON**. The following areas have **zero automated test coverage**:

1. **Live Docker Engine Discovery & Inspection:** `detector.NewDockerClient`, `readActiveDockerContext`, `DetectEnvironment`, `DetectContainersWithClient`, `cli.NetworkList`, `cli.ContainerInspect`.
2. **4 of 5 Receiver Builders & Auth Paths:** `RedisBuilder`, `MongoDBBuilder`, `RabbitMQBuilder`, `KafkaMetricsBuilder` YAML generation; `redis`, `mongodb`, `rabbitmq`, `kafka` SASL, `POSTGRES_HOST_AUTH_METHOD=trust`, `SOFY_*` env overrides, and `configs/integrations.yaml` parsing (`LoadIntegrationSettings`).
3. **Host Reachability & Normalization Fallbacks:** `ValidateHostReachability`, `ExposedPorts` fallback, K8s label identity fallback, label-less container name parsing, and `IsSensitiveEnvKey()` unit cases.
4. **OTel Validation & Collector Container Lifecycle:** `ValidateOTelConfig`, `Manager.Reconcile`, `startManagedContainer`, `removeManagedContainer`, `Manager.Stop`, and `AttachNetworks`.
5. **Discovery Report & Console Output:** `WriteDiscoveryReport`, `PrintConsoleSummary`.
6. **Scheduler Loops & Docker Event Stream:** `Runner.Run` in `snapshot`, `periodic`, and `continuous` modes, plus `DockerListener.Watch`.
7. **Live Telemetry Collection & Parsing Assertions:** End-to-end scraping against real containers, plus assertions on `MetricCount`, `DataPointCount`, `SampleMetrics`, and `ResourceSummary` in `ParseTelemetrySummary`.
8. **Conditional Python Tests:** `test_real_telemetry_mode_a_b_c_and_coverage` and `test_http_server_endpoints` skip whenever `output/telemetry.json` is absent, and `test_real_telemetry_*` asserts Mini-Monocle-specific names rather than generic invariants.

---

## 3. Known Defects Register

| ID | Severity | Location | Description |
|---|---|---|---|
| **BUG-01** | **High** | `scheduler/scheduler.go:126-128` | **Dry-run skips config validation:** `if colErr == nil && r.cfg.DryRun` is an empty block with only a comment; `collector.ValidateOTelConfig` is never invoked in `-dry-run`. |
| **BUG-02** | **Medium** | `main.go:20-23`, `scheduler/scheduler.go:39-51` | **CLI defaults override `configs/integrations.yaml`:** `-mode` (`"snapshot"`), `-discovery-interval` (`15s`), and `-collection-interval` (`"10s"`) always pass non-empty defaults to `NewRunner`, silently ignoring values in `configs/integrations.yaml`. |
| **BUG-03** | **Medium** | `output/json.go:69-75, 120-124` | **Non-string OTLP resource attributes ignored:** `otlpFilePayload` only parses `stringValue`, dropping `intValue`, `doubleValue`, `boolValue`, and `arrayValue` attributes. |
| **BUG-04** | **Medium** | `output/json.go:139-142` | **`DataPointCount` miscounts metrics as datapoints:** Increments `stats.DataPointCount++` once per `Metric` struct instead of counting elements in `sum.dataPoints`, `gauge.dataPoints`, and `histogram.dataPoints`. |
| **BUG-05** | **Medium** | `output/json.go:133-135` | **`ResourceSummary` overwritten per block:** Overwrites `stats.ResourceSummary = resAttrs` on each `resourceMetrics` entry for the same scope, discarding attributes from earlier DBs/tables/queues. |
| **BUG-06** | **Medium** | `resolver/matcher.go:103-113`, `resolver/resolver.go:181-196` | **False `unreachable` on host-port check:** Dials `127.0.0.1:<PublicPort>` whenever `PublicPort > 0`; containers bound to non-loopback IPs or remote Docker hosts fail this check even when reachable by the collector on the Docker bridge network. |
| **BUG-07** | **Medium** | `collector/network.go:11-20`, `collector/collector.go:22-30` | **TLS settings not forwarded to `docker` CLI:** `ManagerOptions` only passes `DockerHost` (not `DOCKER_TLS_VERIFY`/`DOCKER_CERT_PATH`) and appends `DOCKER_HOST=` without stripping an existing `DOCKER_HOST` entry. |
| **BUG-08** | **Low** | `resolver/receiver.go:80-82` | **`tls.insecure: true` forced on empty TLS block:** `buildTLSBlock` sets `insecure: true` when `len(block) == 0`, even if `tls.enabled: true` was set to use system CAs without custom file paths. |
| **BUG-09** | **Low** | `scheduler/scheduler.go:71-77, 178-207` | **Continuous mode self-triggering & stale `env`:** `env` is captured once at startup; starting/connecting `mini-datadog-otel` emits Docker events that trigger an extra `runCycle()`. |
| **BUG-10** | **Low** | `workload/entity.go:82-111` | **Incomplete `WorkLoad.Fingerprint()`:** Omits `Networks`, `Entrypoint`, `ExposedPorts`, `ReplicaNumber`, and `secretEnv`, so secret rotations or network-only changes report `unchanged`. |
| **BUG-11** | **Low** | `scheduler/scheduler.go:108-110` | **No telemetry rotation in `periodic`/`continuous` modes:** `telemetry.json` grows unbounded across cycles and `ParseTelemetrySummary` re-parses the entire file each cycle. |
| **BUG-12** | **Low** | `detector/permissions.go:23` | **Windows elevation undetected:** `IsElevated` only checks `os.Geteuid() == 0` when `runtime.GOOS != "windows"`. |
| **BUG-13** | **Low** | `go.mod:3`, `docs/dependencies.md` | **Toolchain/doc drift:** `go.mod` specifies `go 1.27.5`, and `docs/dependencies.md` still states no third-party Go dependencies are used despite `moby/moby/client` and `yaml/v3` in `go.mod`. |
| **BUG-14** | **Low** | `experiments/telemetry-topology/coverage_analyzer.py` | **Hardcoded Mini-Monocle assumptions in coverage text:** `analyze_nine_layers` unconditionally asserts Redis/MongoDB network metrics and `build_missing_evidence_report` references `minimonocle-analytics`. |

---

## 4. Recommended Future Improvements (Prioritized)

1. **Fix Immediate Correctness Bugs Before Phase 02:**
   - Invoke `collector.ValidateOTelConfig` inside `-dry-run` (`scheduler/scheduler.go`) so dry-run genuinely validates receiver schemas.
   - Respect `configs/integrations.yaml` settings unless CLI flags are explicitly set (`flag.Visit` in `main.go`).
   - Fix `output/json.go` (`ParseTelemetrySummary`) to count actual `dataPoints[]`, decode all OTLP attribute types, and merge/list resource attributes cleanly.
   - Make `ValidateHostReachability` a warning (or skip when internal container DNS network is selected) rather than blocking collector startup.
   - Filter out `mini-datadog-otel` container events in `DockerListener` / `scheduler.go` to eliminate self-triggering in `continuous` mode.

2. **Expand Automated Test Coverage:**
   - Add unit tests for `RedisBuilder`, `MongoDBBuilder`, `RabbitMQBuilder`, `KafkaMetricsBuilder`, `IsSensitiveEnvKey`, `LoadIntegrationSettings`, and `ParseTelemetrySummary` (including `DataPointCount` and non-string attributes).
   - Gate opt-in live Docker/OTel integration tests behind a build tag (e.g., `//go:build integration`) so CI can run unit tests cleanly and developers can run full E2E checks on demand.
   - Parameterize `test_topology_reconstruction.py` so real-telemetry tests validate schema invariants rather than hardcoding Mini-Monocle service names.

3. **Add Application, Container & Dependency Telemetry (Phase 02):**
   - Add `dockerstatsreceiver` (and optional `hostmetricsreceiver`) for compute/network metrics across all banking services (`python`, `nodejs`, `go`, `nginx`).
   - Add an `otlp` receiver + `traces` pipeline for instrumented services, and `filelogreceiver` / Docker log collection for uninstrumented services (especially Nginx/API gateway access logs).
   - Introduce eBPF/OBI socket-level correlation (on Linux/WSL2) or proxy/trace correlation to resolve `unknown_client` nodes into true service-to-service dependency edges.
   - Add a `MySQLBuilder` (`mysqlreceiver`) and improve `technology/application.go` heuristics for compiled Go/Node/Python containers (e.g., inspecting `PORT`, `GIN_MODE`, `PYTHONPATH`, `NODE_ENV`, or ELF/binary metadata).

4. **Clean Up Workspace Hygiene:**
   - Verify or adjust `go 1.27.5` in `go.mod` to match the team's standard Go toolchain version.
   - Update `docs/dependencies.md` to reflect `moby/moby/client` and `go.yaml.in/yaml/v3`.
   - Remove or move untracked `services/try.py` out of the repo root if it was a temporary local probe.
