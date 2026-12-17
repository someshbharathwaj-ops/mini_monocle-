# Mini-Datadog

Automatic container environment detection, workload normalization, technology classification, and OpenTelemetry Collector orchestration framework (Sofyengine Phase 01).

## Quick Start

```powershell
cd mini-DataDog
. .\scripts\activate.ps1
go test -v -race ./...
go run . -collect-wait 18s
```

## Supported Discovery Modes

- `snapshot` (default): discovers infrastructure once, validates and launches a managed OTel Collector container across resolved networks, exports enriched telemetry to `output/telemetry.json` and `output/discovery-report.json`, and shuts down the collector cleanly.
- `periodic`: rediscovers workloads every `-discovery-interval` and reconciles the collector only when configuration hashes change.
- `continuous`: listens to Docker container/network lifecycle events (`listener/docker.go`) with periodic safety resync.

## Documentation

- [Phase 01 Plan](docs/phase01-plan.md)
- [Phase 01 Implementation Report](docs/phase01-report.md)
- [Phase 01 Task Status](docs/phase01-status.md)
- [Dependency Plan](docs/dependencies.md)
