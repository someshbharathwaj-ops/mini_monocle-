# Mini-Datadog Dependency Plan

For the initial modules, **Go's standard library is sufficient** (`os`, `net`, `net/http`, `encoding/json`, `context`, `sync`, `time`, `path/filepath`, `io`, `strings`, `regexp`, `runtime`).

This document records candidate external Go dependencies for later stages so `go.mod` stays minimal until each capability is needed.

## Standard Library Capabilities (Stage 1)

| Capability | Standard Library Packages |
|---|---|
| Operating system & filesystem inspection | `runtime`, `os`, `path/filepath`, `io/fs` |
| Linux `/proc` process & network discovery | `os`, `strconv`, `strings`, `bufio` |
| HTTP requests & Docker Engine Unix socket API | `net`, `net/http` (custom `DialContext` over `unix` socket), `context` |
| JSON parsing & output formatting | `encoding/json`, `text/tabwriter`, `fmt` |
| Concurrency & lifecycle scheduling | `sync`, `context`, `time`, `os/signal` |

## Potential Future Dependencies (Do Not Add Until Needed)

| Capability | Candidate Package | When to Introduce |
|---|---|---|
| Cross-platform process inspection | `github.com/shirou/gopsutil/v4` | Only if Windows/macOS process metrics are needed beyond Linux `/proc` |
| Docker Engine official SDK | `github.com/docker/docker/client` | Only after experimenting with raw Unix socket HTTP calls to `/var/run/docker.sock` |
| containerd runtime inspection | `github.com/containerd/containerd/v2` | Only if inspecting containerd gRPC socket directly |
| Kubernetes API client | `k8s.io/client-go` | Only when adding Kubernetes Pod/Service/Node discovery (`kubectl` phase) |
| eBPF kernel probes | `github.com/cilium/ebpf` | Future Linux kernel-level socket/syscall observation |
| OpenTelemetry export | `go.opentelemetry.io/otel` | Future telemetry correlation phase |
