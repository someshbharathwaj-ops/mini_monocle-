# Sofyengine Phase 01 — Mini-Datadog Implementation Report

## 1. Retained & Reused Components

- `detector/os.go` (`OSinfo`, `DetectOS`)
- `detector/docker.go` (`DockerInfo`, `DetectDocker`)
- `detector/containerd.go` (`ContainerInfo`, `PortInfo`, `DetectContainer`)
- `workload/entity.go` & `workload/registry.go` (`EndPoint`, `WorkLoad`, `NormalizeContainers`)
- `technology/detector.go` (`DetectTechnology`, `ClassifyWorkloads`)
- `resolver/resolver.go` & `resolver/receiver.go` (`CollectorConfig`, `ReceiverBuilder`, `RedisBuilder`, `ResolveCollectors`)
- `output/otel.go` & `output/launcher.go` (`GenerateOTelConfig`, `StartOTel`)

## 2. New & Extended Components

| Component | Files | Responsibility |
|---|---|---|
| **Environment & Docker Endpoint Resolver** | `detector/docker.go`, `detector/environment.go`, `detector/capabilities.go`, `detector/permissions.go`, `detector/kubernetes.go`, `detector/containerd.go` | Resolves Docker API endpoints (`DOCKER_HOST`, `SOFY_DOCKER_ENDPOINT`, active `~/.docker` CLI context, Windows pipes, Linux/macOS sockets), inspects containers (`Env`, `Entrypoint`, `ExposedPorts`, network aliases/internal flags), and captures host/capability diagnostics. |
| **Workload Normalization, Grouping & Stateful Registry** | `workload/entity.go`, `workload/metadata.go`, `workload/registry.go` | Sanitizes sensitive env values into in-memory-only `secretEnv`, groups replicas into `LogicalService` entities, and reconciles `Added`/`Modified`/`Unchanged`/`Removed` deltas safely with `sync.RWMutex`. |
| **Evidence-Based Technology Classifier** | `technology/detector.go`, `technology/database.go`, `technology/messaging.go`, `technology/application.go`, `technology/protocol.go` | Scores image metadata, labels, commands/entrypoints, ports, and `ConfigHints` to classify technologies with `Confidence`, `Evidence`, and `Status` (`classified`, `ambiguous`, `unknown`). |
| **Integration Templates, Builders & Network Resolver** | `resolver/template.go`, `resolver/receiver.go`, `resolver/matcher.go`, `resolver/resolver.go` | Implements `BuilderRegistry` (`redis`, `postgresql`, `mongodb`, `rabbitmq`, `kafkametrics`), secret reference generation (`${env:SOFY_SECRET_*}`), multi-network endpoint selection, Kafka advertised-listener checks, duplicate prevention, and `Configured`/`Blocked`/`Unreachable` diagnostics. |
| **OTel Config & Telemetry Reporting** | `output/otel.go`, `output/json.go`, `output/console.go`, `output/launcher.go` | Generates multi-receiver YAML with per-pipeline `resource` processors for semantic identity enrichment, parses NDJSON `output/telemetry.json`, and writes `output/discovery-report.json`. |
| **Collector Lifecycle, Events & Scheduler** | `collector/collector.go`, `collector/container.go`, `collector/network.go`, `listener/docker.go`, `scheduler/scheduler.go`, `scheduler/lifecycle.go`, `main.go` | Validates configs with `otelcol-contrib validate`, manages single `mini-datadog-otel` container (`sofyengine.managed=true`), connects multiple Docker networks, reconciles config hashes, supports `snapshot` (default), `periodic`, and `continuous` modes, and gracefully cleans up on shutdown. |

## 3. Core Architecture & Engineering Concepts to Study

1. **Docker Context & Multi-OS Endpoint Resolution (`detector/docker.go`):** Reading `~/.docker/config.json` and hashing `currentContext` with SHA-256 to locate `~/.docker/contexts/meta/<sha256>/meta.json`, then validating candidates via `cli.Ping` with diagnostic trails.
2. **Secret Redaction via OTel `${env:...}` Indirection (`workload/entity.go`, `resolver/template.go`, `collector/container.go`):** Separating public `ConfigHints` from unexported `secretEnv` (`json:"-"`) and injecting secrets solely into the collector container process environment so plaintext passwords never touch `configs/otel-config.yaml` or `output/discovery-report.json`.
3. **Deterministic Network Selection & Kafka Advertised Listeners (`resolver/matcher.go`, `collector/network.go`):** Preferring DNS aliases on internal bridge networks (required for Kafka's `advertised.listeners` metadata resolution) and deduplicating by `(WorkloadID, Receiver, Signal)`.
4. **State Reconciliation via Fingerprinting (`workload/registry.go`, `collector/collector.go`):** Using SHA-256 fingerprints (`WorkLoad.Fingerprint()` and `OTelBundle.ConfigHash`) so repeated discovery cycles detect real deltas without duplicate records or unnecessary collector restarts.
5. **Per-Pipeline Resource Enrichment (`output/otel.go`):** Wiring `resource/instance_X` processors per receiver pipeline so OTel-exported metrics carry `service.name`, `service.instance.id`, `container.id`, `deployment.project`, `db.system`, and `sofyengine.*` attributes ready for Phase 02 correlation.

## 4. Remaining Limitations

- **Native Linux `/proc` & Pod Collectors:** `collector/process.go`, `collector/pod.go`, `listener/process.go`, and `listener/kubernetes.go` are structured extension points for subsequent phases (`Phase 02+`), not full host/K8s collectors.
- **Application-Layer Receivers:** Microservice containers (`python`, `nodejs`, `go`, `nginx`) are discovered, grouped into logical services/replicas, and classified, while Phase 01 telemetry receivers focus on the 5 infrastructure datastores/brokers (`redis`, `postgresql`, `mongodb`, `rabbitmq`, `kafkametrics`).

## 5. Commands to Run & Validate

```powershell
# 1. Activate project-local Go caches
cd mini-DataDog
. .\scripts\activate.ps1

# 2. Run static checks and race-enabled tests
go vet ./...
go test -v -race ./...

# 3. Start target Mini-Monocle stack (in ..\mini-monocle)
docker compose up -d

# 4. Run Mini-Datadog (snapshot mode by default; no DOCKER_HOST needed)
go run . -collect-wait 18s

# Optional modes:
go run . -mode periodic -discovery-interval 15s
go run . -mode continuous -discovery-interval 30s
go run . -dry-run
```
