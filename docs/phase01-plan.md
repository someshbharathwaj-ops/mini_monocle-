# Sofyengine Phase 01 — Mini-Datadog Implementation Plan

## 1. Reusable Existing Components

- `detector/os.go`: `OSinfo`, `DetectOS()` — preserved and extended with `HostID` / runtime environment metadata (`detector/environment.go`, `detector/permissions.go`, `detector/capabilities.go`).
- `detector/docker.go`: `DockerInfo`, `DetectDocker()` — preserved and extended with multi-source Docker API endpoint resolution (`DOCKER_HOST`, CLI context, Windows named pipes, Linux/macOS Unix sockets, authenticated remote).
- `detector/containerd.go`: `ContainerInfo`, `PortInfo`, `DetectContainer()` — preserved and enriched with `ContainerInspect` details (`Env`, `ExposedPorts`, `Mounts`, network aliases, Compose labels) while safely ignoring invalid `netip.Addr` zero-values.
- `workload/entity.go` & `workload/registry.go`: `EndPoint`, `WorkLoad`, `NormalizeContainers()` — preserved and extended into a thread-safe stateful `Registry` with logical service/replica grouping and change deltas (`added`, `modified`, `unchanged`, `removed`).
- `technology/detector.go`: `DetectTechnology()`, `ClassifyWorkloads()` — preserved and upgraded to weighted evidence-based classification (`Confidence`, `Evidence`, `Status`: `classified|ambiguous|unknown`).
- `resolver/resolver.go` & `resolver/receiver.go`: `CollectorConfig`, `ReceiverBuilder`, `RedisBuilder`, `ResolveCollectors()` — preserved and extended with `BuilderRegistry`, `PostgreSQLBuilder`, `MongoDBBuilder`, `RabbitMQBuilder`, `KafkaMetricsBuilder`, template specs, secret reference resolution, and multi-network reachability validation.
- `output/otel.go` & `output/launcher.go`: `GenerateOTelConfig()`, `StartOTel()` — preserved and extended with per-pipeline `resource` processor identity enrichment, `${env:...}` secret references, and multi-network container attachment.

## 2. Dependency-Ordered Implementation Sequence

1. **SOF-01-05 (Docker Endpoint Resolution) & Environment Detection (`detector/`):**
   - Implement endpoint resolver (`DOCKER_HOST`, `~/.docker` active context, OS sockets/pipes, remote TLS) + Docker client validation + diagnostics.
   - Enrich `ContainerInfo` via `ContainerInspect` (network aliases/gateways, Compose labels, sanitized env metadata, exposed ports).
2. **SOF-01-08 & SOF-01-09 (Logical Services, Replicas & Stateful Registry) (`workload/`):**
   - Model `LogicalService`, `HostInfo`, `WorkloadIdentity`, `ChangeSet` (`Added`, `Modified`, `Unchanged`, `Removed`), `LastSeen` timestamps, and mutex-protected `Registry` lookups (`ByID`, `ByTechnology`, `ByService`, `Snapshot`).
3. **SOF-01-07 (Evidence-Based Technology Classification) (`technology/`):**
   - Implement modular classifiers (`database.go`, `messaging.go`, `application.go`, `protocol.go`) evaluating image metadata, OCI/Compose labels, commands/entrypoints, exposed ports, and authorized config evidence.
4. **SOF-01-01..04, SOF-01-06, SOF-01-10 (Receiver Registry, Templates & Network Resolution) (`resolver/`):**
   - Implement `BuilderRegistry` and builders for `redis`, `postgresql`, `mongodb`, `rabbitmq`, and `kafkametrics` matching `otel/opentelemetry-collector-contrib:0.167.0` schemas.
   - Resolve authorized secret references (`configs/`, env overrides, inspected container env -> `${env:SOFY_SECRET_*}` without writing plaintext secrets to YAML/logs).
   - Resolve collector-to-workload networks, detect Kafka advertised listener mismatches, validate TCP/HTTP reachability, deduplicate receivers, and classify `configured` / `blocked` / `unreachable`.
5. **SOF-01-11 & Structured Output (`collector/`, `scheduler/`, `output/`, `main.go`):**
   - Implement managed OTel collector lifecycle (start, health/status, config-hash reconciliation, multi-network connect, graceful stop, cleanup without disturbing target workloads).
   - Support `snapshot` (default), `periodic`, and `continuous` (Docker events) discovery modes (`scheduler/` + `listener/`).
   - Enrich OTel `resourceMetrics` via `resource` processor and emit structured JSON & console integration reports (`output/json.go`, `output/console.go`).
6. **SOF-01-12 (Testing & Live End-to-End Validation) (`tests/`, `docs/`):**
   - Write unit & integration tests (`go test -race ./...`), validate configs with `otelcol-contrib validate`, and run end-to-end validation against the live `mini-monocle` Compose stack verifying non-empty metrics for all 5 receivers.
