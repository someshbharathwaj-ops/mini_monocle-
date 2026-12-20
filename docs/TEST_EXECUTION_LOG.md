# Mini-Datadog — Test Execution Log

| Field | Value |
|---|---|
| System under test | Mini-Datadog (`mini-datadog` branch) |
| Execution dates | 2026-12-18 to 2026-12-20 |
| Last revised | 2026-12-20 |
| Scope | Entries 1–24: static and unit tests, manual live integration experiments, Campaigns A–D, and December 20 verification runs |
| Log status | Updated through 2026-12-20; records completed experiments and verification performed through that date |

This log records the tests and experiments actually executed, their observed results, evidence locations and limitations. It distinguishes successful observations from failures, incomplete checks, inspections and tests that were not run. A verdict applies only to the stated scenario and evidence; it is not generalized to untested receivers or failure modes. Defects and observations are recorded separately in the Defect Register and Observations table. Changes to previously recorded verdicts and labels are listed in the Revision History.

### How to use this log

Start with the Executive Summary for the overall outcome, then use the Summary Table and Defect Register to locate individual results and unresolved findings. The detailed experiment entries contain the commands, observations, evidence references and limitations behind those summaries. This document is a historical record of experiments performed through the date shown above; it is not a live test checklist or an indication that every recorded defect has been fixed.

## Executive Summary

The recorded work includes Go static and unit checks, Python topology tests, live Docker discovery and Collector experiments, receiver failure/recovery scenarios, and topology reconstruction using saved telemetry.

- **Go checks:** `go vet ./...` and the six Go tests with the race detector passed.
- **Live receiver collection:** Redis, PostgreSQL, MongoDB and Kafka telemetry were observed in the recorded live campaigns. RabbitMQ was configured, but RabbitMQ telemetry was not observed; the cause was not established.
- **Failure and recovery:** Redis, PostgreSQL and Kafka failure/restart scenarios produced the results and limitations documented in their individual entries. The December 20 Redis experiment observed Redis becoming unavailable and returning to `PONG`, Redis-specific telemetry after recovery, and a Collector that remained running with `RestartCount=0`; the exact first successful scrape time was not captured.
- **Python topology tests:** the initial December 18 run passed its synthetic test and skipped two tests. The December 20 rerun passed the synthetic and HTTP endpoint tests but failed the real-telemetry test at a service-label assertion. The failure did not establish an algorithm defect.
- **Parser findings:** DEF-01 and DEF-02 were identified by code inspection and later reproduced with synthetic input. Neither defect was fixed in the recorded work.

The detailed entries below remain the source of truth for commands, timestamps, evidence paths, per-scenario outcomes and limitations.

---

## Execution Status and Evidence Policy

### Status terminology

| Status | Meaning |
|---|---|
| `PASS` | The stated objective was executed, the expected result was observed, and the recorded evidence supports the claim made. Notes about what was *not* tested (scope) do not change this status. |
| `PASS WITH LIMITATIONS` | The expected result was observed, but part of the claimed outcome is not directly evidenced, evidence is indirect or partial, planned checks were skipped, or the test surfaced a behaviour it could not diagnose. The limitations travel with the verdict. |
| `FAIL` | The expected result was not observed. |
| `INCONCLUSIVE` | The test ran, but the evidence can neither support nor refute the objective. |
| `NOT RUN` | Not executed (including tests that were skipped). No verdict. |
| `INVALIDATED` | An attempt was executed but is void because of an external or environmental fault. Its observations must not be used as evidence. |

Read-only inspections (e.g. Test 13) are not tests and are recorded as `N/A (inspection)`.

### Evidence classes

- **A — Automated static/unit:** `go vet`, `go test -race`, Python `unittest` (the Python suite includes a synthetic test and tests that depend on saved telemetry; their execution status is recorded separately for each run).
- **M — Manual live integration experiment:** operator-run steps against disposable Docker containers, evidenced by command output, container logs and output files. These are **not** an automated suite and are not repeatable without following the recorded steps.
- **S — Manual synthetic reproduction:** an operator-run controlled input used to reproduce a parser behaviour without live Docker or Collector services.
- **I — Read-only inspection** of code or documents.

**Evidence availability:** Paths under `output/` (including `output/backups/`) refer to artifacts retained in the original experiment environment. These local files are not included in the Git repository and may not exist in a fresh clone. The paths document where evidence was stored at the time; they do not imply that the files are available to every repository user.

**No automated live Docker/Collector end-to-end suite exists.** This is supported by `MINI_DATADOG_CAPABILITY_AUDIT.md` (§1, rows 15–17 and 20–23; §2, which lists the six Go tests and three Python tests as synthetic or conditional). Live Docker/Collector experiments are class **M**; the synthetic parser reproduction is class **S**. Manual results do not change the automated-coverage statements in that document.

### Behaviour layers

| Layer | Meaning |
|---|---|
| **IMPL** | Mini-Datadog implementation behaviour: this repository's Go code, including discovery, classification, resolution, configuration generation, Collector lifecycle management and reporting. |
| **OTEL** | OpenTelemetry Collector receiver/export behaviour (upstream `otelcol-contrib` `0.167.0`: scraping, retry, error logging and file export). It occurs once a configuration is running, regardless of Mini-Datadog. |
| **E2E** | End-to-end integration: Mini-Datadog discovery → configuration → managed Collector → telemetry file → report, in one run. |

**Naming note:** Mini-Datadog is the system under test in this log. Where the Python topology experiment or its audit refers to a separate target application named "Mini-Monocle", that name refers to the target application, not this repository's implementation. A result is credited to IMPL only where Mini-Datadog code made a decision or produced an artifact that the test observed. A Collector-only observation is credited to OTEL even when Mini-Datadog started that Collector.

### Evidence rules

1. A verdict may not be upgraded without new recorded evidence. Relabelling may be neutral or downward only.
2. Scope limits travel with the verdict; a result for one receiver or scenario is not generalized to others.
3. While `DEF-01` is open, datapoint counts in `discovery-report.json` are not evidence of datapoint volume; use raw-telemetry counts.
4. `Date` is the entry date as recorded. Where UTC stamps are given they govern ordering; the entry date can differ from the UTC date because of local offset (C06 records `+05:30`). Missing dates are stated as not recorded, not inferred.
5. Original test IDs are retained. No record exists for IDs `C01` and `C10`; no status is assigned to them.
6. Information that was not recorded is described as "not recorded", never inferred.
7. Defects are tracked by ID in the Defect Register, not inside test verdicts.

---

## Summary Table

| Log # | Test ID | Scenario | Primary area tested | Layer | Evidence | Status |
|---:|---|---|---|---|---|---|
| 1 | — | `go vet ./...` | Static/build correctness | IMPL | A | `PASS` |
| 2 | — | Go unit suite with `-race` (6 tests) | Normalization, registry, classification, resolution, parser (synthetic) | IMPL | A | `PASS` |
| 3 | — | Python topology suite (3 tests, 2 skipped) | Topology reconstruction (synthetic input) | IMPL | A | `PASS WITH LIMITATIONS` |
| 4 | — | Redis dry-run discovery | Docker discovery, classification, resolution | IMPL | M | `PASS` |
| 5 | — | Redis snapshot collection | Config generation → validation → managed Collector → export | E2E | M | `PASS` |
| 6 | C02 | Redis unreachable | Failure handling and reporting | E2E | M | `PASS WITH LIMITATIONS` |
| 7 | C03 | Redis late start | Receiver automatic recovery | OTEL | M | `PASS` |
| 8 | C04 | Redis stop/restart, continuous mode | Continuous-mode reconciliation (tested scenario only) | IMPL | M | `PASS` |
| 9 | C05 | Multi-network attachment | Network resolution/attachment and collection | E2E | M | `PASS` |
| 10 | Stage 5 | PostgreSQL + Redis together | Secret indirection, multi-receiver collection | E2E | M | `PASS` |
| 11 | Stage 6 | PostgreSQL pause/unpause | Receiver failure and recovery | OTEL | M | `PASS` |
| 12 | C06 | PostgreSQL network disconnect/reconnect | Receiver DNS failure and recovery | OTEL | M | `PASS WITH LIMITATIONS` |
| 13 | — | Parser and data-point counting audit | Code inspection | IMPL | I | `N/A (inspection)` |
| 14 | C07 | PostgreSQL `statement_timeout` | Receiver partial-scrape degradation and recovery | OTEL | M | `PASS` |
| 15 | C08 | Two PostgreSQL instances + Redis; pause of one | Multi-instance isolation | OTEL | M | `PASS WITH LIMITATIONS` (attempt 1 `INVALIDATED`) |
| 16 | C09 | Three pause/unpause cycles | Repeated recovery | OTEL | M | `PASS WITH LIMITATIONS` |
| 17 | C11 | PostgreSQL down before Collector start | Receiver startup tolerance | OTEL | M | `PASS` |
| 18 | Campaign A | Dry-run discovery, classification and resolution across 21 disposable containers | Classification, resolution buckets, label fallback, replica grouping | IMPL | M | `PASS WITH LIMITATIONS` |
| 19a | Campaign B | Live collection: PostgreSQL, Redis, MongoDB, Kafka | Config generation → managed Collector → export (four receivers) | E2E | M | `PASS WITH LIMITATIONS` |
| 19b | Campaign B | Live collection: RabbitMQ | Config generation → managed Collector → export | E2E | M | `FAIL` (metrics not observed; root cause undetermined) |
| 20 | C-A | MongoDB wrong-password authentication | Receiver authentication failure | OTEL | M | `NOT RUN` |
| 20 | C-B | Kafka stop ~20 s and start | Collector stability / receiver recovery | OTEL | M | `PASS WITH LIMITATIONS` |
| 20 | C-C | Kafka restart | Collector stability / receiver recovery | OTEL | M | `PASS WITH LIMITATIONS` |
| 21 | D1 | Raw telemetry and discovery-report audit (saved Campaign B data) | Python exporter counts, receiver scopes | IMPL | M | `PASS WITH LIMITATIONS` |
| 21 | D2a | Periodic mode with container stop/start | Periodic reconciliation, Collector replacement | IMPL | M | `PASS` |
| 21 | D2b | Continuous mode with Kafka stop/start | Docker event detection, reconciliation | IMPL | M | `PASS WITH LIMITATIONS` |
| 21 | D3 | Python topology reconstruction (saved Campaign B data) | Topology from telemetry and discovery data | IMPL | M | `PASS WITH LIMITATIONS` |
| 22 | — | Python topology test suite rerun against saved telemetry | Synthetic, HTTP endpoint and real-telemetry tests | IMPL | A | `FAIL` (2 passed, 1 failed) |
| 23 | — | Synthetic reproduction of DEF-01 and DEF-02 | Telemetry summary parser | IMPL | S | `PASS` (both defects reproduced; no fix) |
| 24 | — | Redis timestamped failure and recovery | Redis receiver recovery and Collector stability | OTEL | M | `PASS WITH LIMITATIONS` |
| — | C01, C10 | No record in this log | — | — | — | No status assigned |

---

## Completed Tests

### 1. Go Static Analysis (`go vet`)
- **Date:** 2026-12-18
- **Test Name & Objective:** Go Static Checks — verify all Go packages compile and pass `go vet` without static warnings.
- **Exact Command:** `go vet ./...`
- **Test Type:** Static analysis / build check
- **Expected Result:** Exit code `0` with zero vet diagnostics across all packages.
- **Actual Result:** Completed with no errors (`PASS`).
- **Status:** `PASS`
- **Layer attribution:** IMPL — static/build check only. No runtime behaviour exercised.
- **Relevant Evidence / Output Location:** Observed command execution result (`go vet ./...` — PASS).
- **Notes & Limitations:** Verifies static Go correctness only; does not test runtime Docker Engine calls or OpenTelemetry Collector behavior.

---

### 2. Go Unit Test Suite with Race Detector
- **Date:** 2026-12-18
- **Test Name & Objective:** Phase 01 Go Unit Tests — verify Docker endpoint env resolution, workload normalization & logical service grouping, thread-safe registry reconciliation, evidence-based technology classification, receiver config generation & secret redaction, and telemetry summary parsing under `-race`.
- **Exact Command:** `go test -v -race ./...`
- **Test Type:** Unit test suite (with Go race detector)
- **Expected Result:** All 6 test functions in `tests/phase01_test.go` pass with zero data races.
- **Actual Result:** All 6 Go test functions passed (`TestDockerEndpointResolution`, `TestNormalizationLogicalServicesAndReplicas`, `TestStatefulWorkloadRegistryAndConcurrency`, `TestEvidenceBasedTechnologyClassification`, `TestReceiverBuildersResolutionRedactionAndNetworks`, `TestTelemetryParserAndLifecycleModes`). Race detector completed without errors.
- **Status:** `PASS`
- **Layer attribution:** IMPL — unit tests on synthetic in-memory data. Not a live Docker or Collector test (see Evidence Policy).
- **Relevant Evidence / Output Location:** `tests/phase01_test.go`
- **Notes & Limitations:** Uses synthetic in-memory structs and synthetic JSON; does not exercise live Docker Engine APIs, `ValidateOTelConfig`, multi-network attachment, or live metric collection.

---

### 3. Python Telemetry Topology Test Suite
- **Date:** 2026-12-18
- **Test Name & Objective:** Telemetry Topology Reconstruction Tests — verify Mode A synthetic OTel parsing and conditional integration tests for real telemetry and HTTP server endpoints.
- **Exact Command:** `python -m unittest discover -s experiments/telemetry-topology/tests -v`
- **Test Type:** Unit + conditional integration tests
- **Expected Result:** Synthetic Mode A test passes; real-telemetry and HTTP server tests run if `output/telemetry.json` exists or skip cleanly if absent.
- **Actual Result:** 1 test passed (`test_generalizability_with_synthetic_non_monocle_otel`); 2 tests skipped (`test_real_telemetry_mode_a_b_c_and_coverage`, `test_http_server_endpoints`) because `output/telemetry.json` was not available at execution time. Overall: `PASS` with 2 skipped.
- **Status:** `PASS WITH LIMITATIONS` — 1 of 3 tests executed and passed; 2 of 3 are `NOT RUN` (skipped because `output/telemetry.json` was absent at execution time).
- **Layer attribution:** IMPL — Python topology experiment on synthetic input only.
- **Evidence note:** The two skipped tests were not re-run after `output/telemetry.json` was produced by later live runs.
- **Relevant Evidence / Output Location:** `experiments/telemetry-topology/tests/test_topology_reconstruction.py`
- **Notes & Limitations:** Because `output/telemetry.json` did not exist when this command ran, real-telemetry Mode A/B/C generation and `server.py` HTTP endpoints were not verified by this run.

---

### 4. Live Redis Dry-Run Discovery & Integration Resolution
- **Date:** 2026-12-18
- **Test Name & Objective:** Isolated Redis Dry-Run Discovery — verify Docker Engine discovery, Redis classification, and integration resolution against a running Redis container without starting the OTel Collector.
- **Exact Command:** `go run . -dry-run` *(with temporary container `mini-datadog-probe-running` running)*
- **Test Type:** Integration test (live Docker Engine API, read-only dry-run)
- **Expected Result:** Discovers 1 running Redis container, classifies it as `redis`, and resolves 1 configured integration without starting `mini-datadog-otel`.
- **Actual Result:** Discovery identified 1 Redis container (`mini-datadog-probe-running`). Redis technology classification succeeded. Integration resolution reported `1 configured, 0 blocked, 0 unreachable, 0 unsupported`.
- **Status:** `PASS`
- **Layer attribution:** IMPL — discovery, classification and resolution against the live Docker Engine API. No Collector was started. Target was the disposable Redis probe, not the banking stack.
- **Relevant Evidence / Output Location:** Live command execution output (and matching workload/resolution metadata reflected in `output/discovery-report.json`).
- **Notes & Limitations:** Due to `DEF-03` (previously referenced as `BUG-01`) in `scheduler/scheduler.go:126-128`, `-dry-run` does not run `otelcol-contrib validate`. Tested unauthenticated Redis on the default `bridge` network only.

---

### 5. Live Redis End-to-End Telemetry Collection
- **Date:** 2026-12-18
- **Test Name & Objective:** Isolated Redis Snapshot Collection — verify OTel config generation, `otelcol-contrib validate`, managed `mini-datadog-otel` startup, Redis metric scraping, OTLP JSON export, and collector cleanup.
- **Exact Command:** `go run . -collect-wait 18s` *(after manually pulling `otel/opentelemetry-collector-contrib:0.167.0` and with `mini-datadog-probe-running` running)*
- **Test Type:** End-to-end integration test (live Docker + OTel Collector + Redis)
- **Expected Result:** Validates `configs/otel-config.yaml`, starts `mini-datadog-otel`, collects Redis metrics into `output/telemetry.json`, updates `output/discovery-report.json`, and stops/removes `mini-datadog-otel`.
- **Actual Result:** Collector validation and execution succeeded after manually pulling the Collector image. `mini-datadog-otel` (`9cc074957ef2...`) exported `2` telemetry batches into `output/telemetry.json`, and `output/discovery-report.json` reported `26` unique Redis metrics and `52` datapoints under scope `github.com/open-telemetry/opentelemetry-collector-contrib/receiver/redisreceiver`. Redis resource metadata (`service.name: "redis-probe"`, `deployment.project: "probe"`, `container.name: "mini-datadog-probe-running"`, `db.system: "redis"`, `redis.version: "7.4.12"`, `network.name: "bridge"`, `server.address: "172.17.0.2"`, `server.port: "6379"`, `sofyengine.*`) and metric values (`redis.clients.connected`, `redis.commands.processed`, `redis.memory.*`, `redis.net.*`, `redis.cpu.time`, `redis.uptime`, etc.) were confirmed in `output/telemetry.json`. Collector container `mini-datadog-otel` was cleaned up after collection.
- **Status:** `PASS`
- **Layer attribution:** E2E — IMPL (config generation, validation, managed startup/cleanup, report) plus OTEL (Redis scrape and file export). Manual live experiment; not an automated E2E test.
- **Evidence note:** The reported `52` datapoints is a metric-object count produced under `DEF-01`; the `62` figure is from direct inspection of the raw telemetry. Both numbers are as recorded.
- **Relevant Evidence / Output Location:**
  - `output/telemetry.json` (2 OTLP NDJSON batches)
  - `output/discovery-report.json` (`generated_at: 2026-12-18T15:28:53.6895798Z`)
  - `configs/otel-config.yaml` (`redis/instance_0` -> `172.17.0.2:6379`)
- **Notes & Limitations:**
  - Required manually pulling `otel/opentelemetry-collector-contrib:0.167.0` before collector validation/startup succeeded.
  - Temporary Redis container `mini-datadog-probe-running` (`redis:7-alpine`, ID `c8ed843a3bb5...`) was **still running** at the last verification (not removed).
  - Note on datapoint count: `output/discovery-report.json` reports `data_point_count: 52` (`26` metrics x `2` batches) whereas `output/telemetry.json` actually contains `62` datapoints (`redis.cpu.time` emits `6` `state` datapoints per batch), reflecting the known metric-vs-datapoint counting bug in `output/json.go:139-142` (`DEF-01`).
  - Covers unauthenticated Redis on `bridge` only; `REDIS_PASSWORD` auth was not tested.

---

### 6. C02 — Redis Unreachable (Live Edge-Case Integration Test)
- **Date:** 2026-12-18
- **Test Name & Objective:** C02 — Redis Unreachable — verify Mini-Datadog's behaviour when Redis is discovered by Docker (`mini-datadog-probe-running`) but cannot be reached by the OpenTelemetry Collector (`mini-datadog-otel`).
- **Exact Command:** `go run . -collect-wait 18s -keep-collector`
- **Test Type:** Integration test (live Docker + OTel Collector + ICC-isolated network)
- **Test Setup:**
  - Used isolated Redis probe container `mini-datadog-probe-running` (`redis:7-alpine`), initially running on Docker's default `bridge` network.
  - Created temporary bridge network `mini-datadog-noicc-net` with `com.docker.network.bridge.enable_icc=false`, connected `mini-datadog-probe-running` to it, and verified that the network option was set to `false`.
  - Verified that a separate client container could not reach Redis at `172.18.0.2:6379` (connection timed out).
- **Expected Result:** Redis container and `redis-server` process remain running; Mini-Datadog discovers Redis and starts the OTel Collector, which encounters a connection/scraping error so Mini-Datadog's failure handling and reporting can be observed.
- **Actual Result:**
  - **Discovery & Resolution:** Discovered containers: `1`; Logical services: `1` (`redis-probe`); Technology: `redis`; Configured receivers: `1` (`Blocked: 0`, `Unreachable: 0`, `Unsupported: 0`); Redis receiver endpoint: `redis-probe:6379`; Collector container `mini-datadog-otel` started and reported as running.
  - **Collector Logs:** Collector logged `Everything is ready. Begin running and processing data.`, then Redis scraping failed repeatedly with `redis: connection pool: failed to dial after 5 attempts: dial tcp: lookup redis-probe: i/o timeout` and `Error scraping metrics`. The failure was caused by hostname resolution (`lookup redis-probe`) timing out on the isolated network (not merely a TCP connection-refused error).
  - **Discovery Report (`output/discovery-report.json`):** Reported Collector `running: true`, Redis receiver configured at `redis-probe:6379`, and `telemetry_summary.total_batches: 0`, without exposing the Redis receiver's scrape error or explaining why zero batches were collected.
- **Status:** `PASS WITH LIMITATIONS` *(scenario reproduced as expected; exposes the reporting limitation below; failure root cause only partly evidenced — see evidence notes.)*
- **Layer attribution:** E2E — OTEL: the Redis receiver failed to scrape and logged errors. IMPL: discovery, receiver configuration and Collector start worked, but the discovery report did not surface the scrape failure (`OBS-01`).
- **Evidence note:** The entry records the observed Collector error text (`lookup redis-probe: i/o timeout`). The Collector's network attachments were not recorded for this run, so the underlying cause (isolated-network configuration versus Collector attachment) is not independently verified.
- **Evidence note:** The resolver reported `Unreachable: 0` and `Blocked: 0` while the Collector could not scrape. Per the capability audit, `unreachable` comes from a pre-start host-port check; this entry does not show that check being applicable to this setup, so no defect is asserted here beyond `OBS-01`.
- **Relevant Evidence / Output Location:**
  - `mini-datadog-otel` container logs (observed during `-keep-collector` run prior to cleanup)
  - `output/discovery-report.json` (from C02 execution)
- **Notes, Limitations & Cleanup:**
  - **Observed Finding / Limitation (Not Fixed):** Collector process health (`running: true`) is represented, but individual receiver scrape health is not. Zero telemetry batches indicate collection did not succeed, yet `output/discovery-report.json` does not explain the cause. No source-code fix has been implemented.
  - **Cleanup Performed:** Stopped and removed `mini-datadog-otel`; disconnected `mini-datadog-probe-running` from `mini-datadog-noicc-net`; removed `mini-datadog-noicc-net`; verified `mini-datadog-probe-running` was connected only to its original `bridge` network (`172.17.0.2`) and healthy (`redis-cli PING` returned `PONG`). `mini-datadog-probe-running` was intentionally left running, and banking application containers were not touched.

---

### 7. C03 — Redis Late Start / Automatic Recovery
- **Date:** 2026-12-19 *(UTC event timestamps: 2026-12-18 18:55 UTC)*
- **Test Name & Objective:** C03 — Redis Late Start / Automatic Recovery — determine whether the OpenTelemetry Collector (`mini-datadog-otel`) automatically recovers and starts collecting Redis metrics when Redis becomes available after initially being unavailable, without restarting the Collector or Mini-Datadog.
- **Exact Command:** `go run . -collect-wait 75s -keep-collector`
- **Test Type:** Integration test (live Docker + OTel Collector + delayed-startup Redis container)
- **Test Setup:**
  - Created temporary Docker bridge network `mini-datadog-c03-net`.
  - Created temporary Redis container `mini-datadog-c03-redis` with Docker network alias `redis-late` and startup delayed by 35 seconds.
  - Existing `mini-datadog-probe-running` container remained running and untouched.
- **Expected Result:** Mini-Datadog discovers both Redis containers (`redis-late` and `redis-probe`), starts `mini-datadog-otel` across both networks, logs initial scrape errors while `mini-datadog-c03-redis` is still starting, and automatically begins exporting `mini-datadog-c03-redis` telemetry once Redis becomes ready—all with `RestartCount: 0`.
- **Actual Result:**
  - **Discovery & Configuration:** Discovered two Redis containers (`redis-late` in project `c03`, `redis-probe` in project `probe`). Configured both receivers (`mini-datadog-c03-redis` → `redis-late:6379`, `mini-datadog-probe-running` → `172.17.0.2:6379`). Collector started and attached to both Docker networks (`bridge` and `mini-datadog-c03-net`).
  - **Initial Scrape Failures (Collector Logs):** `18:55:39 UTC` and `18:55:49 UTC` logged connection refused at `172.18.0.2:6379` with `Error scraping metrics`.
  - **Collector Identity & Restart Verification:** Container ID `5550ac7d51ecf851c18bb690e75f76eaccc2e007f106455973b208af1bb4c9e9`; `RestartCount: 0`; Collector was not restarted during the experiment.
  - **Telemetry Recovery:** Telemetry was subsequently observed for `mini-datadog-c03-redis`, with the first observed delayed-Redis batch at `18:55:59 UTC`. `redis.uptime` increased from `10` seconds to `170` seconds across subsequent batches, and each displayed Redis telemetry batch contained `31` datapoints. Meanwhile, `redis-probe` continued producing telemetry throughout the experiment.
- **Status:** `PASS` *(Scenario reproduced)*
- **Layer attribution:** OTEL (primary) — Redis receiver retry and automatic recovery. IMPL (supporting) — discovery of both Redis containers and attachment of the Collector to both networks.
- **Relevant Evidence / Output Location:**
  - `mini-datadog-otel` container logs and `docker inspect` (`ID: 5550ac7d51ecf851c18bb690e75f76eaccc2e007f106455973b208af1bb4c9e9`, `RestartCount: 0`)
  - `output/telemetry.json` and `output/discovery-report.json` (from C03 run)
- **Notes, Limitations & Cleanup:**
  - **Scope Limitation:** Demonstrates automatic recovery for the tested Redis receiver scenario (`connection refused` on periodic `10s` scrapes); it does not establish identical recovery behavior for every receiver or failure type.
  - **Cleanup Performed:** Stopped and removed `mini-datadog-otel`; stopped and removed `mini-datadog-c03-redis`; removed `mini-datadog-c03-net`. Final `docker ps` confirmed that only `mini-datadog-probe-running` remained running.

---

### 8. C04 — Redis Runtime Failure and Recovery
- **Date:** 2026-12-19 *(UTC event timestamps: 2026-12-18 19:17 UTC)*
- **Test Name & Objective:** C04 — Redis Runtime Failure and Recovery — verify that Mini-Datadog continuous discovery detects a running Redis container stopping and restarting, reconciles the OpenTelemetry Collector configuration, and resumes telemetry collection without manually restarting Mini-Datadog.
- **Exact Command:** `go run . -mode continuous -discovery-interval 15s`
- **Test Type:** Integration test (live Docker + OTel Collector + continuous discovery and Docker events)

- **Test Setup:**
  - Created an isolated Docker bridge network `mini-datadog-c04-net`.
  - Started temporary Redis container `mini-datadog-c04-redis` (`redis:7-alpine`) on that network, with alias `redis-c04`.
  - Kept the existing `mini-datadog-probe-running` Redis container running and untouched.
  - Started Mini-Datadog in continuous mode with a 15-second discovery interval.

- **Expected Result:** Mini-Datadog should initially discover both Redis containers and configure two Redis receivers. When the temporary Redis container stops, its receiver should disappear from the generated configuration while the original probe receiver remains. When the same Redis container restarts, Mini-Datadog should rediscover it, restore its receiver, and resume collecting its metrics without manually restarting Mini-Datadog.

- **Actual Result:**
  - **Initial Discovery & Configuration:** Mini-Datadog discovered `mini-datadog-c04-redis` and `mini-datadog-probe-running`, configured two Redis receivers, and started the Collector successfully.
  - **Redis Runtime Stop:** Stopped `mini-datadog-c04-redis`. Continuous discovery detected the changed Docker environment. The generated configuration no longer contained the temporary Redis endpoint (`redis-c04:6379`), while the original probe endpoint (`172.17.0.2:6379`) remained.
  - **First Collector Replacement:** Collector container ID changed from `2b29004e...` to `a3158ee0...`, confirming that the Collector was replaced after the configuration changed.
  - **Redis Restart & Rediscovery:** Restarted the same `mini-datadog-c04-redis` container. Mini-Datadog rediscovered it and restored both Redis receiver configurations.
  - **Second Collector Replacement:** Collector container ID changed from `a3158ee0...` to `86eac170...`, confirming another Collector replacement after the configuration changed.
  - **Telemetry Recovery:** Collector logs showed that the new Collector instance became ready and exported Redis metrics. Telemetry records for `mini-datadog-c04-redis` contained successive `redis.uptime` values of `76`, `86`, `96`, `106`, and `116` seconds, confirming repeated metric collection after recovery.

- **Status:** `PASS` *(C04 runtime stop/restart scenario reproduced successfully.)*
- **Layer attribution:** IMPL (primary) — continuous-mode reconciliation and Collector replacement; E2E — telemetry resumed after recovery.
- **Evidence note:** **Scope:** C04 demonstrates continuous-mode reconciliation for the tested Redis stop/start scenario only (`-mode continuous -discovery-interval 15s`, one temporary Redis container). The entry does not record whether each reconciliation cycle was triggered by a Docker event (`DockerListener.Watch`) or by the 15 s discovery interval, so C04 is not evidence of event-stream, debounce, network-event or self-event behaviour.

- **Relevant Evidence / Output Location:**
  - Docker container inspection showing the Collector container ID changes across the stop and restart phases.
  - Generated `configs/otel-config.yaml` showing the Redis receiver endpoint disappearing after the stop and returning after the restart.
  - `mini-datadog-otel` logs showing Collector startup and metric exports after recovery.
  - `output/telemetry.json` containing resource attributes for `mini-datadog-c04-redis` and successive `redis.uptime` values.

- **Notes, Limitations & Cleanup:**
  - **Observed Finding:** Continuous discovery and reconciliation handled the tested Redis stop/restart lifecycle. The Collector was replaced when its receiver configuration changed, and telemetry collection resumed after Redis restarted.
  - **Scope Limitation:** This experiment verifies the tested Redis lifecycle scenario only. It does not establish equivalent behavior for every supported receiver or every possible container failure.
  - **Cleanup Performed:** Stopped Mini-Datadog continuous mode with `Ctrl+C`; verified that the managed `mini-datadog-otel` Collector container was removed; removed `mini-datadog-c04-redis` and `mini-datadog-c04-net`; verified that the original `mini-datadog-probe-running` container remained running.
  - **Safety:** No banking application containers were affected.

---

### 9. C05 — Multi-Network Attachment
- **Date:** 2026-12-19
- **Test Name & Objective:** C05 — Multi-Network Attachment — verify that Mini-Datadog can discover Redis containers attached to separate Docker networks, determine all required networks, attach its managed OpenTelemetry Collector (`mini-datadog-otel`) to those networks, and successfully collect telemetry from every Redis instance.
- **Exact Commands:**
  - `go run . -dry-run`
  - `go run . -collect-wait 18s -keep-collector`
  - `docker inspect mini-datadog-otel --format '{{json .NetworkSettings.Networks}}'`
- **Test Type:** Integration test (live Docker + OTel Collector + multiple isolated Docker bridge networks, including an internal network)

- **Test Environment:**
  - Created two temporary Docker bridge networks:
    - `mini-datadog-mn-net-a` — Driver: `bridge`, Internal: `false`.
    - `mini-datadog-mn-net-b` — Driver: `bridge`, Internal: `true`.
  - Created two temporary Redis containers:
    - `mini-datadog-mn-redis-a` — Image: `redis:7-alpine`, Network: `mini-datadog-mn-net-a`, Network alias: `redis-net-a`, Compose project label: `mn`, Service label: `redis-net-a`.
    - `mini-datadog-mn-redis-b` — Image: `redis:7-alpine`, Network: `mini-datadog-mn-net-b`, Network alias: `redis-net-b`, Compose project label: `mn`, Service label: `redis-net-b`.
  - Existing `mini-datadog-probe-running` Redis container remained on the default `bridge` network and was not modified.

- **Expected Result:** Mini-Datadog should discover all three Redis containers across their separate networks, list `bridge`, `mini-datadog-mn-net-a`, and `mini-datadog-mn-net-b` as required networks, attach `mini-datadog-otel` to all three (including the internal network), and export telemetry for every Redis instance.

- **Actual Result:**
  - **Discovery & Integration Resolution (`go run . -dry-run`):**
    - Discovered containers: `3`; Logical services: `3`; Configured: `3`; Blocked: `0`; Unreachable: `0`; Unsupported: `0`.
    - Configured endpoints:
      - `mini-datadog-mn-redis-a` → `redis-net-a:6379` → `mini-datadog-mn-net-a`
      - `mini-datadog-mn-redis-b` → `redis-net-b:6379` → `mini-datadog-mn-net-b`
      - `mini-datadog-probe-running` → `172.17.0.2:6379` → `bridge`
    - Required networks reported in `output/discovery-report.json`: `bridge`, `mini-datadog-mn-net-a`, `mini-datadog-mn-net-b`.
  - **Live Collector Execution (`go run . -collect-wait 18s -keep-collector`):**
    - Collector: `mini-datadog-otel`; Running: `true`.
    - Attached networks: `bridge`, `mini-datadog-mn-net-a`, `mini-datadog-mn-net-b`.
    - Reported summary: Telemetry batches exported: `6`; Unique metrics: `26`; Reported datapoints: `156`.
  - **Docker Network Attachment Verification (`docker inspect mini-datadog-otel`):**
    - `bridge`: `172.17.0.3`
    - `mini-datadog-mn-net-a`: `172.18.0.3`
    - `mini-datadog-mn-net-b`: `172.19.0.3`
    - Confirmed attachment to all three networks, including the internal network `mini-datadog-mn-net-b`.
  - **Per-Container Telemetry Verification (`output/telemetry.json`, counted via Python script by `container.name`):**

    | Container | Batches | Datapoints |
    |---|---:|---:|
    | `mini-datadog-mn-redis-a` | 10 | 310 |
    | `mini-datadog-mn-redis-b` | 10 | 310 |
    | `mini-datadog-probe-running` | 10 | 310 |

    All three Redis containers successfully produced telemetry.

- **Status:** `PASS`
- **Layer attribution:** IMPL (network resolution and Collector attachment, including an `--internal` network) plus E2E (telemetry from all three Redis instances).
- **Evidence note:** The Go summary above (`6` batches, `156` datapoints) and the per-container Python counts (`10` batches / `310` datapoints per container) differ. The original entry does not record when each count was taken. With `-keep-collector` the Collector may have kept exporting after the report was written, but that is not recorded as the cause. The reported `156` equals 26 metrics × 6 batches, i.e. a metric-object count affected by `DEF-01`; use the per-container counts for datapoint volume.

- **Relevant Evidence / Output Location:**
  - `output/discovery-report.json` (required networks, 3 configured receivers, reported summary).
  - `docker inspect mini-datadog-otel --format '{{json .NetworkSettings.Networks}}'` (IPs on all 3 networks).
  - `output/telemetry.json` (per-container batch and datapoint counts verified via Python script).

- **Notes, Limitations & Cleanup:**
  - **Final Conclusion:** Mini-Datadog discovered all three Redis containers across separate Docker networks (including an `--internal` bridge network), resolved all required networks, attached `mini-datadog-otel` to every required network, and collected telemetry from all three Redis instances.
  - **Cleanup Performed:** Removed temporary resources `mini-datadog-otel`, `mini-datadog-mn-redis-a`, `mini-datadog-mn-redis-b`, `mini-datadog-mn-net-a`, and `mini-datadog-mn-net-b`. Final `docker ps` confirmed `mini-datadog-probe-running` remained running; final `docker network ls` showed only `bridge`, `host`, and `none`.
  - **Safety:** Original `mini-datadog-probe-running` remained untouched, and no banking application containers were affected.

---

### 10. Stage 5 — PostgreSQL Live Collection Alongside Redis
- **Date:** 2026-12-19
- **Test Name & Objective:** Stage 5 — PostgreSQL Live Collection Alongside Redis — verify that Mini-Datadog can discover and collect telemetry from PostgreSQL and Redis simultaneously using one managed OpenTelemetry Collector (`mini-datadog-otel`) across separate Docker networks, with PostgreSQL credentials referenced via `${env:SOFY_SECRET_*}`.
- **Exact Commands:**
  - `docker exec mini-datadog-pg-test pg_isready -U sofy_test_user -d sofy_test_db`
  - `go run . -dry-run`
  - `go run . -collect-wait 18s -keep-collector`
  - `docker inspect mini-datadog-otel --format '{{json .NetworkSettings.Networks}}'`
- **Test Type:** Integration test (live Docker + OTel Collector + PostgreSQL + Redis across separate Docker networks)

- **Test Environment:**
  - **PostgreSQL:**
    - Image: `postgres:16-alpine`
    - Container: `mini-datadog-pg-test`
    - Database: `sofy_test_db`
    - Username: `sofy_test_user`
    - Service alias: `pg-stage5`
    - Docker network: `mini-datadog-pg-net`
    - Internal port: `5432`
  - **Redis:**
    - Container: `mini-datadog-probe-running`
    - Docker network: `bridge`
    - Internal port: `6379`
  - **OpenTelemetry Collector:**
    - Container: `mini-datadog-otel`

- **Expected Result:** Mini-Datadog discovers both PostgreSQL and Redis across their separate networks, references PostgreSQL credentials via `${env:SOFY_SECRET_POSTGRESQL_PG_STAGE5}` without leaking the disposable test password into YAML or discovery reports, attaches `mini-datadog-otel` to both `bridge` and `mini-datadog-pg-net`, and collects metrics from both receivers simultaneously.

- **Actual Result:**
  - **PostgreSQL Readiness:**
    - `pg_isready` returned `/run/postgresql:5432 - accepting connections`.
  - **Dry-Run Discovery (`go run . -dry-run`):**
    - Discovered containers: `2`; Logical services: `2`; Added: `2`; Modified: `0`; Unchanged: `0`; Removed: `0`.
    - Configured integrations: `2`; Blocked: `0`; Unreachable: `0`; Unsupported: `0`.
    - PostgreSQL: Technology `postgresql`, Receiver `postgresql`, Endpoint `pg-stage5:5432`, Network `mini-datadog-pg-net`.
    - Redis: Technology `redis`, Receiver `redis`, Endpoint `172.17.0.2:6379`, Network `bridge`.
  - **Credential Handling:**
    - Generated Collector config referenced `${env:SOFY_SECRET_POSTGRESQL_PG_STAGE5}`.
    - The disposable test password value was not found in `configs/otel-config.yaml` or `output/discovery-report.json`.
  - **Live Collection (`go run . -collect-wait 18s -keep-collector`):**
    - Discovered containers: `2`; Logical services: `2`; Configured integrations: `2`; Blocked: `0`; Unreachable: `0`.
    - Collector running: `true`; Collector networks: `bridge`, `mini-datadog-pg-net`; Telemetry batches exported: `4`.
    - PostgreSQL (`postgresqlreceiver`): `12` unique metrics, `23` datapoints reported by Mini-Datadog.
    - Redis (`redisreceiver`): `26` unique metrics, `52` datapoints reported by Mini-Datadog.
  - **Exported Telemetry Inspection (`output/telemetry.json`, via Python script):**
    - `mini-datadog-pg-test` (`postgresqlreceiver`): `12` resource metric blocks, `12` unique metrics.
    - `mini-datadog-probe-running` (`redisreceiver`): `6` resource metric blocks.
    - PostgreSQL sample metrics: `postgresql.backends`, `postgresql.bgwriter.buffers.allocated`, `postgresql.bgwriter.buffers.writes`, `postgresql.bgwriter.checkpoint.count`, `postgresql.bgwriter.duration`, `postgresql.bgwriter.maxwritten`, `postgresql.commits`, `postgresql.connection.max`, `postgresql.database.count`, `postgresql.db_size`.
    - PostgreSQL resource attributes included: `container.name=mini-datadog-pg-test`, `container.image.name=postgres:16-alpine`, `db.system=postgresql`, `deployment.project=pgtest`, `network.name=mini-datadog-pg-net`, `server.address=pg-stage5`, `server.port=5432`, `service.name=pg-stage5`, `service.namespace=pgtest`, `sofyengine.collector.rx=postgresql`, `sofyengine.technology=postgresql`.
  - **Collector Network Inspection (`docker inspect mini-datadog-otel`):**
    - Confirmed attachment to both `bridge` and `mini-datadog-pg-net`.
  - **Collector Logs:**
    - Logged `Everything is ready. Begin running and processing data.` and repeated metric export messages for both receivers.

- **Status:** `PASS`
- **Layer attribution:** E2E — IMPL (discovery, endpoint selection, `${env:SOFY_SECRET_*}` indirection, two-network attachment) plus OTEL (PostgreSQL and Redis scraping/export).
- **Evidence note:** Reported datapoints (`23` PostgreSQL, `52` Redis) come from the parser affected by `DEF-01`. The report's `4` batches and the Python inspection's `12` PostgreSQL / `6` Redis resource-metric blocks were not necessarily captured at the same moment; the original entry does not record when each was taken.

- **Relevant Evidence / Output Location:**
  - `configs/otel-config.yaml` (`${env:SOFY_SECRET_POSTGRESQL_PG_STAGE5}` reference, no plaintext disposable password).
  - `output/discovery-report.json` (2 configured integrations, reported counts, no plaintext disposable password).
  - `output/telemetry.json` (12 PostgreSQL resource metric blocks, 6 Redis resource metric blocks, verified via Python script).
  - `docker inspect mini-datadog-otel --format '{{json .NetworkSettings.Networks}}'` and `mini-datadog-otel` container logs.

- **Observations & Limitations:**
  - **Non-blocking Collector warnings observed:**
    - PostgreSQL receiver feature gate `receiver.postgresql.separateSchemaAttr` is not enabled.
    - The Collector `batch` processor is deprecated.
    - Neither warning prevented the observed telemetry collection.
  - **Scope Limitation:** Verifies simultaneous live telemetry collection from PostgreSQL and Redis in this test setup only. Does not test PostgreSQL failure recovery, chaos experiments, or application-level dependency behavior.

- **Conclusion:**
  - Mini-Datadog successfully discovered PostgreSQL and Redis across separate Docker networks, configured both receivers using secret env-var indirection (`${env:SOFY_SECRET_POSTGRESQL_PG_STAGE5}`), attached `mini-datadog-otel` to both `bridge` and `mini-datadog-pg-net`, and collected live metrics from both receivers simultaneously.

---

### 11. Stage 6 — PostgreSQL Runtime Failure and Recovery
- **Date:** 2026-12-19 *(UTC event timestamps: 2026-12-18 20:10–20:13 UTC)*
- **Test Name & Objective:** Stage 6 — PostgreSQL Runtime Failure and Recovery — verify whether the existing running OpenTelemetry Collector (`mini-datadog-otel`) handles PostgreSQL (`mini-datadog-pg-test`) becoming temporarily unavailable via reversible `docker pause` / `docker unpause`, preserves Redis (`mini-datadog-probe-running`) telemetry throughout, and automatically resumes PostgreSQL telemetry collection upon recovery without restarting the Collector or disturbing unrelated containers.
- **Test Type:** Controlled integration test (live Docker pause/unpause + running Stage 5 OTel Collector + PostgreSQL + Redis)
- **Environment:**
  - **PostgreSQL:** `mini-datadog-pg-test` (`postgres:16-alpine`), DB `sofy_test_db`, user `sofy_test_user`, alias `pg-stage5`, network `mini-datadog-pg-net`, port `5432` (credentials omitted).
  - **Redis:** `mini-datadog-probe-running` (`redis:7-alpine`), network `bridge`, port `6379` (untouched).
  - **OpenTelemetry Collector:** `mini-datadog-otel` (`ID: 26512961050abb4a7a5cdf429fbada7507fb9f4be75e05f15ad8382de2eb7afb`), attached to `bridge` (`172.17.0.3`) and `mini-datadog-pg-net` (`172.18.0.3`).
- **Exact Commands Used:**
  - Baseline: `docker inspect ...`, `docker exec mini-datadog-pg-test pg_isready -U sofy_test_user -d sofy_test_db`, `docker exec mini-datadog-probe-running redis-cli PING`
  - Failure injection: `docker pause mini-datadog-pg-test`
  - Mid-pause inspection: `docker logs --since 2026-12-18T20:11:05Z mini-datadog-otel` and Python inspection of `output/telemetry.json`
  - Recovery: `docker unpause mini-datadog-pg-test`
  - Post-recovery verification: `docker ps`, `docker inspect ...`, `docker logs --since 2026-12-18T20:12:15Z mini-datadog-otel`, `pg_isready`, `redis-cli PING`, and Python inspection of `output/telemetry.json`
- **Baseline Results (`2026-12-18T20:10:52Z`):**
  - `mini-datadog-otel`: `Status=running`, `RestartCount=0`, attached to `bridge` (`172.17.0.3`) and `mini-datadog-pg-net` (`172.18.0.3`).
  - `mini-datadog-pg-test`: `Status=running`, `Paused=false`, `RestartCount=0`, `pg_isready` returned `/run/postgresql:5432 - accepting connections`.
  - `mini-datadog-probe-running`: `redis-cli PING` returned `PONG`.
  - `output/telemetry.json`: `76` NDJSON lines total — `mini-datadog-pg-test` (`postgresqlreceiver`: `76` `rm_blocks`, `latest_ts=2026-12-18T20:10:46.744992+00:00`), `mini-datadog-probe-running` (`redisreceiver`: `38` `rm_blocks`, `latest_ts=2026-12-18T20:10:46.748453+00:00`).
- **Failure Injection Results (`docker pause` at `2026-12-18T20:11:08.300Z`, inspected at `20:12:01.488Z`):**
  - `mini-datadog-pg-test`: `Status=paused`, `Paused=true`.
  - `mini-datadog-otel`: remained `Status=running`, `RestartCount=0`.
  - `mini-datadog-probe-running`: `redis-cli PING` returned `PONG`.
  - **PostgreSQL telemetry stopped during pause:** At `20:12:01Z`, `after_pause_blocks=0` (last exported PG timestamp remained `2026-12-18T20:11:06.744665+00:00`), and no scrape error had been logged yet while the in-flight query hung on the frozen container.
  - **Redis telemetry continuity:** `redisreceiver` continued exporting every `10s` (`after_pause_blocks=6` by `20:12:01Z`, `rm_blocks: 38 → 46`, `latest_ts=2026-12-18T20:12:06.746614+00:00`).
- **Recovery Results (`docker unpause` at `2026-12-18T20:12:18.043Z`, verified through `20:13:06Z`):**
  - `mini-datadog-pg-test`: `Status=running`, `Paused=false`, `RestartCount=0`, `pg_isready` returned `/run/postgresql:5432 - accepting connections`.
  - **Unpause / scrape-timeout error surfaced:** Right as PostgreSQL resumed (`20:12:17.829Z–20:12:17.836Z` in Collector logs), the previously hung scrape logged:
    - `Errors encountered while fetching database size`: `pq: canceling statement due to user request (57014)`
    - `Error scraping metrics`: `pq: canceling statement due to user request (57014); context deadline exceeded; ... unable to determine latest WAL age: context deadline exceeded; unable to query pg_stat_replication: context deadline exceeded`
    - Followed by a partial flush (`resource metrics: 4, metrics: 14, data points: 19` at `20:12:18.038Z`).
  - **Automatic PostgreSQL telemetry resumption:** Starting on the very next `10s` tick (`first_recovery_ts=2026-12-18T20:12:26.744596+00:00`), `postgresqlreceiver` resumed full exports (`2 resource metrics, 12 metrics, 17 data points`) at `20:12:26Z`, `20:12:36Z`, `20:12:46Z`, `20:12:56Z`, and `20:13:06Z` (`after_unpause=10` `rm_blocks`, `total=94`).
  - **Redis continuity confirmed:** `during_pause=7` `rm_blocks`, `after_unpause=5` `rm_blocks` (`total=52`, `latest_ts=2026-12-18T20:13:06.746151+00:00`), `redis-cli PING` returned `PONG`.
  - **Collector stability:** Same container ID `26512961050abb4a7a5cdf429fbada7507fb9f4be75e05f15ad8382de2eb7afb`, `Status=running`, `RestartCount=0`, attached to both `bridge` and `mini-datadog-pg-net`.
- **Status:** `PASS` *(Demonstrates Collector-level PostgreSQL pause failure, error logging, automatic telemetry recovery, and Redis continuity with zero Collector restart. See scope limitation below regarding Mini-Datadog continuous-mode discovery.)*
- **Layer attribution:** OTEL — Collector-level receiver failure and recovery. The Mini-Monocle process was not running (the existing Stage 5 Collector was used directly and `output/discovery-report.json` was not regenerated), so no claim is made about Mini-Monocle behaviour.
- **Relevant Evidence / Output Location:**
  - `output/telemetry.json` (`98` NDJSON lines total after recovery).
  - `mini-datadog-otel` container logs (`--since 2026-12-18T20:11:05Z` and `--since 2026-12-18T20:12:15Z`).
  - `docker inspect` for `mini-datadog-otel` and `mini-datadog-pg-test`.
- **Observations & Limitations:**
  - **Delayed error visibility on `docker pause`:** While `mini-datadog-pg-test` was frozen, PostgreSQL telemetry stopped immediately, but `postgresqlreceiver` did not log `context deadline exceeded` / `canceling statement (57014)` until PostgreSQL was unpaused and the hung query returned.
  - **Mini-Datadog continuous-mode discovery not re-run:** This test exercised the already-running Stage 5 `mini-datadog-otel` container directly (without running `go run . -mode continuous`), because launching a new Mini-Datadog process would have replaced/recreated `mini-datadog-otel`. Therefore, `output/discovery-report.json` was not regenerated during Stage 6.
  - **Infrastructure preserved:** `mini-datadog-pg-test`, `mini-datadog-probe-running`, `mini-datadog-otel`, and `mini-datadog-pg-net` all remain running/attached in their original state.

---

### 12. C06 — PostgreSQL Network Disconnection and Recovery
- **Date:** 2026-12-19 *(local failure timestamp: `2026-12-19 02:06:48.157 +05:30`; recovery export timestamps: `20:39–20:41 UTC`)*
- **Test Name & Objective:** C06 — PostgreSQL Network Disconnection and Recovery — verify that when only PostgreSQL (`mini-datadog-pg-test`) is disconnected from its Docker network (`mini-datadog-pg-net`) while remaining running, the OpenTelemetry Collector logs DNS resolution failures and PostgreSQL telemetry stops advancing while Redis continues uninterrupted, and that reconnecting PostgreSQL with its original alias restores telemetry collection without restarting the Collector or PostgreSQL.
- **Test Type:** Controlled integration test (live Docker network disconnect/reconnect + running Stage 5 OTel Collector + PostgreSQL + Redis)
- **Setup:**
  - **PostgreSQL:** `mini-datadog-pg-test`
  - **Network:** `mini-datadog-pg-net`
  - **DNS alias:** `pg-stage5`
  - **Collector:** `mini-datadog-otel`
  - **Redis:** `mini-datadog-probe-running`
- **Failure Injection:**
  - Disconnected only PostgreSQL using: `docker network disconnect mini-datadog-pg-net mini-datadog-pg-test`
  - Local timestamp: `2026-12-19 02:06:48.157 +05:30`
  - PostgreSQL remained running with `RestartCount=0`; its network attachments became `{}`.
  - Collector remained running with `RestartCount=0`.
  - Redis continued returning `PONG`.
- **Failure Evidence:**
  - Collector logged Docker DNS resolution failure: `lookup pg-stage5 on 127.0.0.11:53: server misbehaving`
  - PostgreSQL telemetry stopped advancing (its latest timestamp did not advance during the failure).
  - Redis telemetry continued advancing.
- **Recovery:**
  - Reconnected PostgreSQL using: `docker network connect --alias pg-stage5 mini-datadog-pg-net mini-datadog-pg-test`
  - Confirmed alias `pg-stage5` and IP `172.18.0.2` restored.
  - PostgreSQL and Collector remained running with `RestartCount=0`.
  - Redis continued returning `PONG`.
  - Last observed PostgreSQL scrape error: `20:39:38 UTC`.
  - Successful PostgreSQL export resumed at `20:39:46 UTC`, with `2` resource metrics, `12` metrics, and `17` datapoints.
  - Subsequent PostgreSQL exports continued at approximately 10-second intervals through `20:41:36 UTC`.
- **Telemetry Snapshots:**

  | Measurement | Before | During failure | After recovery |
  |---|---:|---:|---:|
  | PostgreSQL blocks | 372 | 378 | 398 |
  | PostgreSQL datapoints | 3146 | 3197 | 3352 |
  | Redis blocks | 191 | 208 | 219 |
  | Redis datapoints | 5921 | 6448 | 6789 |

  *Note:* The PostgreSQL count increase in the "During failure" snapshot (`372 → 378` blocks; `3146 → 3197` datapoints) may include previously collected or buffered data. Its latest timestamp did not advance during the failure.
- **Status:** `PASS WITH LIMITATIONS` *(PostgreSQL network isolation and automatic telemetry recovery verified; interruption evidence relies on latest timestamps and reconnect time was not captured.
- **Layer attribution:** OTEL — Collector DNS-resolution failure and receiver recovery. Mini-Monocle was not involved in the failure or recovery.
- **Evidence note:** The claim that PostgreSQL telemetry stopped advancing rests on the latest-timestamp observation. Aggregate counts in the snapshot table **increased** between "Before" and "During failure" (PostgreSQL +6 blocks / +51 datapoints; Redis +17 blocks / +527 datapoints), so counts alone neither confirm nor refute the interruption. For reference only, +6 blocks / +51 datapoints equals three exports of the shape recorded elsewhere in this log for healthy PostgreSQL scrapes (2 resource metrics, 12 metrics, 17 data points per export; Stage 6). The capture times of the snapshots were not recorded, so this entry cannot show whether those exports occurred before or after the disconnect.
- **Evidence note:** The reconnect time was not captured; recovery latency is unknown.
- **Relevant Evidence / Output Location:**
  - `mini-datadog-otel` container logs (`lookup pg-stage5 on 127.0.0.11:53: server misbehaving`, last error at `20:39:38 UTC`, resumed exports from `20:39:46 UTC` through `20:41:36 UTC`).
  - `output/telemetry.json` (before, during-failure, and after-recovery snapshot counts).
  - `docker inspect` for `mini-datadog-pg-test` (attachments `{}`, then restored alias `pg-stage5` and IP `172.18.0.2`, `RestartCount=0`) and `mini-datadog-otel` (`RestartCount=0`).
- **Limitations:**
  - Exact reconnect timestamp was not captured, so precise recovery latency cannot be calculated.
  - Recovery was inferred from successful exports and advancing telemetry timestamps.
  - No source code or Collector configuration was changed.

---

### 13. Telemetry Parser Inspection and Data-Point Counting Audit
- **Date:** 2026-12-19
- **Test Name & Objective:** Telemetry Parser Inspection and Data-Point Counting Audit — inspect `output/json.go` and `tests/phase01_test.go` to determine how OpenTelemetry data points, metric types, and resource attributes are parsed and explain the Redis count discrepancy (`52` reported vs. `62` observed directly).
- **Test Type:** **READ-ONLY CODE INSPECTION / PARSER AUDIT** (not a chaos experiment)
- **Status:** `N/A (inspection)` — no pass/fail verdict applies to a read-only inspection. Findings confirmed by read-only inspection (see Defect Register).
- **Layer attribution:** IMPL — code and test-file inspection. No runtime behaviour was exercised.
- **Evidence note:** Findings are tracked in the Defect Register as `DEF-01`, `DEF-02`, `DEF-06`, `DEF-07` and `OBS-03`.

- **1. Confirmed Data-Point Counting Bug:**
  - **File:** `output/json.go` (`L91–L164`, specifically `L139–L142`)
  - **Function:** `ParseTelemetrySummary`
  - **Current logic:** `stats.DataPointCount++` executes once per metric object (`for _, m := range sm.Metrics`) rather than counting elements inside nested `dataPoints` arrays.
  - **Distinction:** Metric count (number of `metrics[]` objects) and data-point count (number of elements inside nested `dataPoints[]` arrays) are different measurements.

- **2. OTLP Metric Type Handling (`otlpFilePayload`, `output/json.go:66–88`):**

  | Metric type | Current handling |
  |---|---|
  | Sum | `json.RawMessage` declared (`L82`), not parsed |
  | Gauge | `json.RawMessage` declared (`L83`), not parsed |
  | Histogram | `json.RawMessage` declared (`L84`), not parsed |
  | Exponential Histogram | Not declared or parsed |
  | Summary | Not declared or parsed |

  Nested `dataPoints` arrays are not extracted or counted for any of the five OTLP metric types.

- **3. Redis Discrepancy — Evidence (from Test 5 baseline):**
  - `2` NDJSON batches exported.
  - `26` metric objects per batch.
  - Mini-Datadog reported **`52`** data points (`26 × 2`).
  - Direct telemetry inspection found **`31`** actual data points per batch (`redis.cpu.time` contributed `6` state-series data points instead of `1`).
  - Actual total: **`62`** (`31 × 2`).
  - Difference: **`10`** data points.
  - **Conclusion:** This discrepancy is directly explained by `ParseTelemetrySummary` counting metric objects instead of nested `dataPoints[]`.

- **4. Additional Parser Findings (`output/json.go`):**
  - **Non-string resource attributes ignored (`L69–L75`, `L120–L124`):** Decodes only `Value.StringValue`; other OTLP attribute value types (`intValue`, `doubleValue`, `boolValue`, `arrayValue`) are not handled.
  - **`ResourceSummary` overwritten (`L133–L135`):** `stats.ResourceSummary = resAttrs` replaces earlier `resourceMetrics` blocks under the same scope, potentially losing earlier resource attributes.
  - **NDJSON scanner buffer (`L105`):** Uses a `10 MiB` max token limit (`scanner.Buffer(make([]byte, 64*1024), 10*1024*1024)`). Recorded as a boundary/edge-case concern (not a confirmed failure in current runs).

- **5. Existing Test Coverage (`tests/phase01_test.go:247–271`):**
  - **Function:** `TestTelemetryParserAndLifecycleModes`
  - The synthetic metric (`postgresql.commits`) has no `sum`/`gauge`/`histogram`/`dataPoints` payload at all.
  - Existing assertions check only `summary.TotalBatches == 1` and `len(summary.ByScope) == 1` — not `DataPointCount`, `MetricCount`, `SampleMetrics`, or `ResourceSummary`.
  - **Missing coverage:** All five OTLP metric types (`sum`, `gauge`, `histogram`, `exponentialHistogram`, `summary`), multiple data points per metric, empty `dataPoints: []` arrays, multiple `resourceMetrics` blocks in the same scope, non-string resource attributes, malformed NDJSON lines, and oversized lines (>10 MiB).

- **6. Classification:**
  - **Confirmed bug:** `DataPointCount` counts metric objects instead of actual nested data points (`output/json.go:139–142`).
  - **Confirmed parser limitation:** All five OTLP metric types are uninspected for nested `dataPoints` arrays (`output/json.go:66–88`).
  - **Potential data-loss bug:** `ResourceSummary` overwrites earlier resource attributes for subsequent `resourceMetrics` blocks in the same scope (`output/json.go:133–135`).
  - **Confirmed parser limitation:** Non-string resource attributes are ignored (`output/json.go:69–75, 120–124`).
  - **Test coverage gap:** Missing assertions and edge-case tests in `TestTelemetryParserAndLifecycleModes` (`tests/phase01_test.go:247–271`).

- **7. Impact and Scope:**
  - Inaccurate data-point totals can make Mini-Datadog telemetry summaries misleading.
  - This does **not** indicate that the underlying OpenTelemetry Collector failed to collect those data points; the issue is strictly in Mini-Datadog's summary parser (`output/json.go`).

- **8. Audit Outcome:**
  - **Status:** `FINDINGS CONFIRMED — READ-ONLY INSPECTION`.
  - No source code, tests, configuration, telemetry files, Docker containers, or networks were modified.
  - No fixes were implemented.
  - C06 / Test 12 and all prior entries remain unchanged.

---

### 14. C07 — PostgreSQL Slow Response / Query Timeout
- **Date:** 2026-12-19 *(UTC event timestamps: `2026-12-18 20:59–21:02 UTC`)*
- **Test Name & Objective:** C07 — PostgreSQL Slow Response / Query Timeout — verify how the existing `postgresqlreceiver` inside `mini-datadog-otel` handles server-side PostgreSQL query timeouts (`statement_timeout`, SQLSTATE `57014`) without restarting the Collector or affecting Redis (`mini-datadog-probe-running`).
- **Test Type:** Controlled integration test (live `ALTER SYSTEM SET statement_timeout` + `pg_reload_conf()` against disposable `mini-datadog-pg-test` only)
- **Status:** `PASS` *(Demonstrates server-side `57014` query cancellation, partial scrape degradation, uninterrupted Redis telemetry, and clean automatic recovery after rollback with `RestartCount=0`. Note: Mini-Datadog itself still does not surface receiver errors in `output/discovery-report.json`.)*
- **Layer attribution:** OTEL — PostgreSQL receiver behaviour under server-side `statement_timeout` (SQLSTATE `57014`). Mini-Monocle's report was not regenerated and does not expose these errors (`OBS-01`).
- **Evidence note:** The listed `57014` error timestamps (21:00:36.789Z, 21:00:46.786Z, 21:00:56.788Z) and the listed partial-export timestamps (21:00:26.990Z, 21:00:46.867Z, 21:00:56.903Z) do not pair one-to-one in the original entry: no partial export is listed for the :36 error and no error is listed for the :26 partial export. The entry does not say whether either list is complete, so this is recorded as an unreconciled detail. The overall finding (partial-scrape degradation under `statement_timeout`, full recovery after rollback) is unchanged.
- **Safety Review & Timeout Choice:**
  - Verified `pg_settings`: `statement_timeout` was `0 ms` (`context=user`, `source=default`, `reset_val=0`, `sourcefile=""`).
  - Verified `pg_db_role_setting`: `0` rows (no role/database overrides).
  - Verified persistent Collector sessions from `172.18.0.3` (`pid 80, 380, 381, 383`, all `idle`).
  - Timed read-only baseline queries: `pg_database_size` took `39.910 ms`, `pg_stat_database` took `6.719 ms`.
  - Selected `statement_timeout = '5ms'` (less aggressive than `1ms`, allowing lightweight admin commands while reliably cancelling slower receiver queries) and protected all admin/rollback commands with `PGOPTIONS="-c statement_timeout=0"`.
- **Execution & Rollback Details:**
  - **Baseline (`20:59:20Z`):** `mini-datadog-pg-test` (`rm_blocks=618`, `dps=5222`, `latest_ts=20:59:16.746Z`), `mini-datadog-probe-running` (`rm_blocks=329`, `dps=10199`, `latest_ts=20:59:16.747Z`).
  - **Applied (`2026-12-18T20:59:52.886Z`):** `ALTER SYSTEM SET statement_timeout = '5ms';` + `SELECT pg_reload_conf();` — verified `setting=5`, `unit=ms`, `source=configuration file` in a plain session.
  - **Rollback (`2026-12-18T21:01:24.277Z`):** `ALTER SYSTEM RESET statement_timeout;` + `SELECT pg_reload_conf();` — verified `setting=0`, `unit=ms`, `source=default`, `reset_val=0`, `sourcefile=""`.
- **Observed Errors & Telemetry Behaviour:**
  - **Collector logs during timeout window:** Logged `Error scraping metrics` with **`"error": "pq: canceling statement due to statement timeout (57014)"`** at `21:00:36.789Z`, `21:00:46.786Z`, and `21:00:56.788Z` (distinct from Stage 6's `context deadline exceeded`).
  - **Partial scrape degradation:** Instead of `12 metrics / 17 data points`, failing PostgreSQL scrapes exported partial batches (`10 metrics / 15 data points` at `21:00:26.990Z`; `11 metrics / 16 data points` at `21:00:46.867Z` and `21:00:56.903Z`).
  - **During timeout snapshot (`21:01:08Z`):** PostgreSQL `rm_blocks=640`, `dps=5400` (`during_timeout_blocks=16`, `during_timeout_dps=127`); Redis `rm_blocks=340`, `dps=10540` (`during_timeout_blocks=8`, `during_timeout_dps=248`, `26 metrics / 31 data points` every `10s`, `PONG`).
- **Recovery Evidence & Restart Counts (`21:01:24Z → 21:02:16Z`):**
  - Zero `57014` errors logged after reset (`21:01:24Z`).
  - Full PostgreSQL exports (`2 resource metrics, 12 metrics, 17 data points`) resumed immediately at `21:01:26Z`, `21:01:36Z`, `21:01:46Z`, `21:01:56Z`, and `21:02:06Z` (`after_reset_blocks=12`, `after_reset_dps=102`, `latest_ts=21:02:16.745Z`).
  - Final totals: PostgreSQL `rm_blocks=654`, `dps=5519`; Redis `rm_blocks=347`, `dps=10757` (`after_reset_blocks=6`, `after_reset_dps=186`, `latest_ts=21:02:16.746Z`).
  - Health checks: `pg_isready` → `accepting connections`; `redis-cli PING` → `PONG`.
  - Restart counts: `mini-datadog-otel` (`RestartCount=0`), `mini-datadog-pg-test` (`RestartCount=0`), `mini-datadog-probe-running` (`RestartCount=0`).
- **Relevant Evidence / Output Location:**
  - `mini-datadog-otel` container logs (`--since 2026-12-18T20:59:50Z` and `--since 2026-12-18T21:01:24Z`).
  - `output/telemetry.json` and `docker inspect` / `pg_settings` outputs.
- **Limitations:**
  - Tested server-side `statement_timeout` (`57014`) against disposable `mini-datadog-pg-test` only; does not change or test upstream `otelcol-contrib` scraper deadline configuration.
  - No source code or Collector YAML configuration was modified; Mini-Datadog's discovery report (`output/discovery-report.json`) was not regenerated and does not expose runtime PostgreSQL receiver errors or partial-scrape degradation, although these are visible in Collector logs.

---

### 15. C08 — Multiple PostgreSQL Instances

**Status: `PASS WITH LIMITATIONS`** — attempt 1 `INVALIDATED`; attempt 2 `PASS WITH LIMITATIONS`.

- **Date:** not recorded in the original entry (not inferred).
- **Layer attribution:** OTEL — receiver-level behaviour of two PostgreSQL receivers plus Redis under a pause of one target. The entry does not record the Mini-Monocle command or manual step that produced the two-instance Collector configuration or attached the Collector to `mini-datadog-pg-net-c08` (it lists `configs/otel-config.yaml` as "inspected"). The Objective's phrase "Mini-Datadog can monitor two independent PostgreSQL instances" is therefore not independently evidenced as Mini-Monocle behaviour by this entry.
- **Attempt status:**

  | Attempt | Status | Use as evidence |
  |---|---|---|
  | 1 — first pause | `INVALIDATED` (Docker Engine shut down/restarted; all four containers exited with code 255) | No |
  | 2 — isolated pause of `mini-datadog-pg-c08` | `PASS WITH LIMITATIONS` | Yes, within the limitations below |

#### Objective

Verify that Mini-Datadog can monitor two independent PostgreSQL instances simultaneously alongside Redis, and investigate whether a failure affecting one PostgreSQL instance remains isolated from the other monitored services.

#### Environment

- Original PostgreSQL container: `mini-datadog-pg-test`
  - Service/network alias: `pg-stage5`
  - Database: `sofy_test_db`
  - Network: `mini-datadog-pg-net`
- Second PostgreSQL container: `mini-datadog-pg-c08`
  - Service/network alias: `pg-c08`
  - Database: `c08_test_db`
  - Network: `mini-datadog-pg-net-c08`
- Redis container: `mini-datadog-probe-running`
  - Service: `redis-probe`
  - Network: `bridge`
- Collector: `mini-datadog-otel`
  - Attached to `bridge`, `mini-datadog-pg-net`, and `mini-datadog-pg-net-c08`.

The Collector configuration contained separate PostgreSQL receiver instances:

- `postgresql/instance_0` → `pg-c08:5432`
- `postgresql/instance_1` → `pg-stage5:5432`

Redis was monitored through its own receiver.

#### Baseline verification

Before fault injection, telemetry confirmed all three monitored sources:

- `pg-c08`: 316 resourceMetrics blocks, 12 metrics.
- `pg-stage5`: 316 resourceMetrics blocks, 12 metrics.
- `redis-probe`: 158 resourceMetrics blocks, 26 metrics.

The Collector was running and all three dependencies were operational.

#### First attempt — `INVALIDATED` (Docker engine interruption; excluded from evidence)

The second PostgreSQL container was paused, but the Docker engine subsequently shut down/restarted unexpectedly. All four test containers exited with exit code 255, `OOMKilled=false`, and no recorded container-state error.

The interruption affected the entire test environment, so this attempt could not establish isolated failure behaviour.

All four existing containers were subsequently restarted without recreating them. PostgreSQL readiness and Redis connectivity were verified, and the existing Collector resumed collection.

#### Second attempt — isolated PostgreSQL pause

The second PostgreSQL container was paused using:

`docker pause mini-datadog-pg-c08`

It remained paused for approximately 35 seconds.

During the pause:

- The original PostgreSQL container remained running and accepted connections.
- Redis remained running and returned `PONG`.
- Collector export logs continued to show PostgreSQL and Redis export activity. However, those PostgreSQL export messages did not identify which receiver produced each batch, so they cannot independently establish uninterrupted collection from the original instance.

The second PostgreSQL container was then unpaused using:

`docker unpause mini-datadog-pg-c08`

#### Observed fault and recovery

After unpausing, the Collector logged errors associated specifically with `postgresql/instance_0`, including:

- `pq: canceling statement due to user request (57014)`
- `context deadline exceeded`
- Errors fetching database size and querying PostgreSQL statistics.

A partial export containing 2 metrics and 2 data points was observed immediately after the error.

Subsequent exports returned to the normal PostgreSQL output of 12 metrics and 17 data points. Redis exports continued with 26 metrics and 31 data points.

This behaviour is consistent with an in-flight PostgreSQL scrape being interrupted or timing out while its target was paused, followed by successful collection after recovery.

#### Final verification

Telemetry resource attributes independently identified all three sources:

| Service | Container | Database | Network |
|---|---|---|---|
| `pg-stage5` | `mini-datadog-pg-test` | `sofy_test_db` | `mini-datadog-pg-net` |
| `pg-c08` | `mini-datadog-pg-c08` | `c08_test_db` | `mini-datadog-pg-net-c08` |
| `redis-probe` | `mini-datadog-probe-running` | — | `bridge` |

Final container inspection confirmed:

- `mini-datadog-pg-c08`: running, `Paused=false`, restart count 0.
- `mini-datadog-otel`: running, restart count 0.
- Both PostgreSQL instances and Redis passed their respective connectivity/readiness checks after recovery.

#### Result

**PASS — with evidence limitation.**

The test demonstrated that the Collector can monitor two independently identified PostgreSQL instances alongside Redis. Pausing the second PostgreSQL instance produced a receiver-specific scrape error, followed by recovery to normal PostgreSQL export output after unpausing. No container restart was required for recovery.

The evidence supports isolation of the injected pause to the second PostgreSQL target, with the original PostgreSQL and Redis remaining operational.

> **Evidence note on the Result wording:** "The evidence supports isolation" is supported only at container and error-attribution level: the other three containers remained running and passed readiness/`PONG` checks, and the receiver-specific errors named `postgresql/instance_0` (the paused `pg-c08`). It is **not** evidence that `pg-stage5` telemetry was collected without interruption for the whole pause; the Limitations below state this and take precedence.

#### Limitations

- The first attempt was invalidated by an unexpected Docker engine interruption affecting the entire test environment.
- Collector export log messages did not identify the PostgreSQL receiver responsible for each individual export batch. Therefore, uninterrupted collection from `pg-stage5` throughout the entire second pause interval cannot be conclusively established from those logs.
- The final telemetry inspection confirmed that both PostgreSQL instances and Redis were represented in recent telemetry records, but did not independently establish continuous collection throughout the pause window.
- The observed PostgreSQL timeout/cancellation error was logged immediately after unpausing. It is consistent with an in-flight scrape being interrupted during the pause, but the exact timing of the underlying query cancellation cannot be established from the available evidence.

#### Files and configuration

- Existing configuration inspected: `configs/otel-config.yaml`
- Telemetry evidence: `output/telemetry.json`
- Discovery evidence: `output/discovery-report.json`
- Pre-test backups: `output/backups/pre-c08/`

No application source-code changes were made as part of this test.

---

### 16. C09 — Repeated Failure and Recovery

**Status: `PASS WITH LIMITATIONS`**

- **Date:** not recorded in the original entry (not inferred).
- **Layer attribution:** OTEL — repeated pause/unpause of a monitored target; Mini-Monocle was not exercised.
- **Evidence by cycle (as recorded):** cycle 1 — recent records contained both PostgreSQL instances and Redis (no byte counts recorded); cycles 2 and 3 — telemetry file growth only (2,158,068 → 2,252,909 and 2,324,060 → 2,418,902 bytes); final — recent records identified all three services. Per-service timestamp-gap evidence for every pause/recovery interval, and a timestamped receiver-specific error check covering the pause windows (the recorded check covered only the final five minutes), were not captured. "Telemetry continued updating" is therefore supported at aggregate-file level, not per service per interval.

#### Objective

Evaluate whether Mini-Datadog can tolerate repeated failures and recoveries of a monitored PostgreSQL dependency without requiring Collector restarts or disrupting other monitored services.

#### Environment

The experiment used the existing C08 multi-instance monitoring environment:

- Fault target: `mini-datadog-pg-c08` (`pg-c08`)
- Original PostgreSQL: `mini-datadog-pg-test` (`pg-stage5`)
- Redis: `mini-datadog-probe-running` (`redis-probe`)
- Collector: `mini-datadog-otel`

Only the second PostgreSQL container was subjected to failure injection. The other containers were left untouched.

#### Baseline verification

Before the experiment:

- Both PostgreSQL containers were running.
- Both PostgreSQL instances accepted connections using `pg_isready`.
- Redis returned `PONG`.
- The Collector was running.
- Telemetry output was actively updating.
- All four containers had restart count 0.

#### Experiment procedure

Three repeated failure/recovery cycles were performed against `mini-datadog-pg-c08`.

Each cycle followed the same procedure:

1. Record the current telemetry file size and timestamp.
2. Pause `mini-datadog-pg-c08` using `docker pause`.
3. Maintain the paused state for approximately 20 seconds.
4. Inspect all four containers to verify that only C08 PostgreSQL was paused.
5. Unpause C08 using `docker unpause`.
6. Wait approximately 15 seconds for recovery.
7. Verify PostgreSQL readiness using `pg_isready`.

#### Observations

**Cycle 1:**

- C08 PostgreSQL paused successfully.
- Original PostgreSQL, Redis and Collector remained running.
- All container restart counts remained 0.
- C08 accepted connections after unpausing.
- Telemetry continued updating.
- Recent telemetry contained both PostgreSQL instances and Redis.

**Cycle 2:**

- C08 PostgreSQL paused successfully for approximately 20 seconds.
- The other three containers remained running.
- C08 accepted connections after unpausing.
- Telemetry file size increased from 2,158,068 to 2,252,909 bytes.

**Cycle 3:**

- C08 PostgreSQL paused successfully for approximately 20 seconds.
- The other three containers remained running.
- C08 accepted connections after unpausing.
- Telemetry file size increased from 2,324,060 to 2,418,902 bytes.

#### Final verification

The final inspection showed:

| Container | Final state | Paused | Restart count |
|---|---|---|---:|
| `mini-datadog-pg-c08` | Running | false | 0 |
| `mini-datadog-pg-test` | Running | false | 0 |
| `mini-datadog-otel` | Running | false | 0 |
| `mini-datadog-probe-running` | Running | false | 0 |

Additional checks:

- Both PostgreSQL instances returned `accepting connections`.
- Redis returned `PONG`.
- No matching error, failure, timeout, unavailable or connection-refused messages were found in the final five-minute Collector log window.
- The final telemetry file reached 2,513,768 bytes.
- Recent telemetry records identified all three monitored services: `pg-c08`, `pg-stage5` and `redis-probe`.

#### Result

**PASS — with evidence limitation.**

All three repeated pause/unpause cycles completed successfully. The affected PostgreSQL instance accepted connections after each recovery period, telemetry continued updating, and the original PostgreSQL, Redis and Collector remained running without container restarts.

The experiment demonstrates repeatable dependency recovery under the tested conditions.

#### Limitations

- The experiment verified container pause/unpause behaviour and PostgreSQL readiness after each recovery.
- Telemetry file growth and recent source identities establish continuing collection activity, but do not independently prove uninterrupted collection from the unaffected services throughout every second of each pause.
- The final Collector log check found no matching errors in the last five minutes. Receiver-specific, timestamped failure and recovery evidence was not separately captured for every cycle.

#### Files and configuration

- Telemetry evidence: `output/telemetry.json`
- Collector logs: Docker logs from `mini-datadog-otel`
- No application source-code or Collector configuration changes were made.

---

### 17. C11 — PostgreSQL Unavailable Before Collector Startup

- **Date:** not recorded in the original entry (not inferred).
- **Status:** `PASS` *(see Result below)*
- **Layer attribution:** OTEL — Collector/receiver startup tolerance. The Collector was restarted manually; Mini-Monocle was not exercised.

**Objective:** Verify that the OpenTelemetry Collector can start while one configured PostgreSQL target is unavailable, continue operating, and automatically resume collecting telemetry when that target becomes available.

**Procedure:**
1. Confirmed that the Collector, two PostgreSQL containers, and Redis container were running.
2. Stopped the disposable PostgreSQL container `mini-datadog-pg-c08`.
3. Manually restarted the existing Collector container while PostgreSQL was unavailable.
4. Observed PostgreSQL receiver errors in the Collector logs.
5. Started `mini-datadog-pg-c08` and waited until `pg_isready` confirmed that it was accepting connections.
6. Checked Collector logs and inspected newly appended telemetry records.

**Observations:**
- The Collector started and remained running despite the unavailable PostgreSQL target.
- The PostgreSQL receiver reported DNS lookup errors while C08 was unavailable.
- After PostgreSQL recovered, fresh telemetry records appeared for `pg-c08`.
- `pg-c08` and `pg-stage5` each produced 12 metric names across two resourceMetrics groups.
- Redis continued producing 26 metrics.
- The Collector container ID remained unchanged after the manual restart.
- No fresh matching scraping errors were observed during the final three-minute log check.

**Result: PASS**

The Collector tolerated an unavailable PostgreSQL target at startup and resumed collecting telemetry after the target recovered, without requiring another Collector restart.

**Limitation:** Exact recovery latency was not measured. The Collector's manual restart was part of the experiment and should not be confused with uninterrupted process uptime. This test also does not establish whether every individual scrape interval was successful.

---
### 18. Campaign A — Discovery, classification and resolution (disposable containers)

- **Date:** 2026-12-19
- **Layer:** IMPL
- **Evidence:** M (manual)
- **Execution:** Two dry-run executions (`go run . -dry-run`)
- **Collector started:** No
- **Collector networks:** N/A — Collector was not running.
- **Initial discovery:** 18 containers, 17 logical services.
- **Follow-up discovery:** 21 containers, 20 logical services.
- **Final resolution counts:** 6 configured, 5 blocked, 1 unreachable, 9 unsupported.
- **Status:** `PASS WITH LIMITATIONS` (see per-scenario results below)

#### Scenarios

| Scenario | Expected | Observed | Status | Evidence |
|---|---|---|---|---|
| PostgreSQL classification | `postgresql` | `md-a-postgres-fixed` classified as `postgresql` | `PASS` | `workloads[]` entry |
| Redis classification | `redis` | `md-a-redis` classified as `redis` | `PASS` | `workloads[]` entry |
| MongoDB classification | `mongodb` | `md-a-mongodb` classified as `mongodb` | `PASS` | `workloads[]` entry |
| MySQL classification | `mysql` | `md-a-mysql` classified as `mysql` | `PASS` | `workloads[]` entry |
| RabbitMQ classification | `rabbitmq` | `md-a-rabbitmq` classified as `rabbitmq` | `PASS` | `workloads[]` entry |
| Kafka classification | `kafka` | Kafka image with `sleep infinity` classified as `kafka` | `PASS WITH LIMITATIONS` | `workloads[]` entry for `md-a-kafka` |
| Nginx classification | `nginx` | Nginx workloads classified as `nginx` | `PASS` | Corresponding `workloads[]` entries |
| Python classification | `python` | `md-a-python` classified as `python` | `PASS` | `workloads[]` entry |
| Node.js classification | `nodejs` | `md-a-nodejs` classified as `nodejs` | `PASS` | `workloads[]` entry |
| Go classification | `go` | `md-a-go` classified as `go` | `PASS` | `workloads[]` entry |
| Unknown detection | BusyBox should be `unknown` | `md-a-busybox` classified as `unknown`, with `no_matching_signals` evidence | `PASS` | `workloads[]` entry |
| Label fallback | Technology label should provide fallback classification | `md-a-label-only` classified as Redis with confidence 0.60 using `label:sofyengine.technology` | `PASS` | `workloads[]` entry |
| Replica grouping | Two containers with the same Compose project and service should form one logical service with two replicas | Two labelled Nginx containers grouped under `nginx`, replicas = 2 | `PASS` | `logical_service`, `replica_number`; console output |
| Unsupported receiver handling | Classified technologies without receiver templates should be `unsupported` | MySQL, Nginx, Python, Node.js and Go reported unsupported | `PASS` | `resolution.unsupported` |
| Unknown receiver handling | Unknown workload should not receive a receiver template | `md-a-busybox` reported unsupported because no receiver template exists | `PASS` | `resolution.unsupported` |
| Redis receiver resolution | Healthy Redis should be configured | `md-a-redis` configured with Redis receiver at `md-a-redis:6379` | `PASS` | `resolution.configured` |
| MongoDB receiver resolution | Healthy MongoDB should be configured | `md-a-mongodb` configured with MongoDB receiver at `md-a-mongodb:27017` | `PASS` | `resolution.configured` |
| RabbitMQ without management API | Should be blocked | `md-a-rabbitmq-no-management` blocked because port 15672 was unavailable | `PASS` | `resolution.blocked` |
| Kafka localhost listener | Should be unreachable from the Collector bridge network | `md-a-kafka-localhost` marked unreachable because its advertised listener referenced localhost | `PASS` | `resolution.unreachable` |
| PostgreSQL successful configuration | Should be configured when recognized credentials are available | Initial `md-a-postgres-fixed` was blocked; follow-up `md-a-postgres-ready-2` was configured with PostgreSQL receiver at `md-a-postgres-ready-2:5432` | `PASS` | Follow-up `resolution.configured` |
| RabbitMQ successful configuration | Should be configured when recognized management credentials are available | Initial `md-a-rabbitmq` was blocked; follow-up `md-a-rabbitmq-ready-2` was configured with RabbitMQ receiver at `http://md-a-rabbitmq-ready-2:15672` | `PASS` | Follow-up `resolution.configured` |

#### Setup history and failed attempts — retained for reference

These attempts are retained as test history. They are not counted as failures of the resolver's successful-configuration paths because the required credentials were not supplied correctly at first.

1. **Initial PostgreSQL attempt — `md-a-postgres-fixed`**
   - The container was running but did not have a recognized `POSTGRES_USER` or `SOFY_POSTGRES_USER`.
   - The resolver correctly reported it as blocked because the authorized PostgreSQL username was missing.

2. **First replacement attempt — `md-a-postgres-ready`**
   - Password generation initially failed because the PowerShell/.NET environment did not support `[Convert]::ToHexString()`.
   - The container creation command nevertheless ran with an empty password variable.
   - PostgreSQL exited with code 1.
   - Its logs confirmed: database initialization failed because the superuser password was not specified.
   - This was a test setup error, not a PostgreSQL receiver failure.

3. **First RabbitMQ replacement attempt — `md-a-rabbitmq-ready`**
   - The same password-generation issue meant the container was created with an empty password variable.
   - RabbitMQ started, including its management plugin, but the container did not have the intended recognized credentials.
   - The resolver subsequently reported it as blocked for missing recognized management credentials.
   - A running container alone was not treated as proof of successful credential configuration.

4. **Corrected password generation**
   - Replaced the unsupported conversion method with:
     `[System.BitConverter]::ToString($bytes).Replace("-", "")`
   - Generated new 64-character random passwords locally without displaying them.
   - The corrected password variables were used to create the final test containers.

5. **Successful replacement containers**
   - `md-a-postgres-ready-2`: PostgreSQL became ready to accept connections on port 5432.
   - `md-a-rabbitmq-ready-2`: RabbitMQ reported server startup complete and its management plugin started on port 15672.
   - The follow-up dry-run successfully configured both receivers.

The original containers and unsuccessful replacement attempts were left in place; no cleanup was performed.

#### Follow-up dry-run evidence

- **Evidence backup:** `output/backups/campaign-a-pg-rabbitmq-20261219-222010`
- **Discovered containers:** 21
- **Logical services:** 20
- **Configured:** 6
- **Blocked:** 5
- **Unreachable:** 1
- **Unsupported:** 9
- **Collector:** `running=false`, networks `[]`
- **PostgreSQL:** `md-a-postgres-ready-2` configured at `md-a-postgres-ready-2:5432`.
- **RabbitMQ:** `md-a-rabbitmq-ready-2` configured at `http://md-a-rabbitmq-ready-2:15672`.

The follow-up run's 21 containers include the original workloads and the additional replacement containers. The 20 logical services reflect the two labelled Nginx replicas being grouped as one logical service.

#### Limitations and findings

- **Label-only Redis:** Label fallback worked, but the container did not expose port 6379. It was consequently blocked during resolution rather than reported unsupported.
- **Kafka:** The dummy Kafka container was classified and configured even though its command was `sleep infinity`. This proves configuration generation only, not successful Kafka collection.
- **Collector validation:** Dry-run does not validate the generated Collector YAML. DEF-03 remains applicable.
- **Telemetry:** The report's 800 batches came from the pre-existing telemetry file. They are not fresh Campaign A collection evidence and were not used to score the campaign.
- **Collector logs:** No live Collector run occurred, so no new Campaign A Collector logs were generated.
- **Live collection:** PostgreSQL and RabbitMQ receiver configuration passed, but actual metric scraping and export have not yet been demonstrated.

#### Defect candidates

- **DEF-15 — Kafka non-broker workload may receive a receiver configuration.**
  - **Observation:** `md-a-kafka`, using `apache/kafka:3.8.0` with command `sleep infinity`, was classified as Kafka and appeared in `resolution.configured` with receiver `kafkametrics` and endpoint `md-a-kafka:9092`.
  - **Expected:** The application should avoid treating an image/port match alone as proof that a usable Kafka broker exists, if broker liveness is part of the resolver's intended responsibility.
  - **Impact:** Generated configuration may target a workload that is not actually running Kafka.
  - **Status:** Pending source-code inspection; classification as defect or intended behaviour is not yet determined.
  - **Evidence:** Console `[CONFIGURED] md-a-kafka`; `discovery-report.json` entries under `workloads` and `resolution.configured`.
  - **Limitation:** No snapshot collection was run against this workload. A collection failure has not been demonstrated.

#### Campaign conclusion

Campaign A demonstrated successful technology classification, unknown detection, label fallback, replica grouping, unsupported handling, and the intended blocked/unreachable resolution cases.

The initial PostgreSQL and RabbitMQ successful-configuration attempts were blocked by missing recognized credentials. After correcting the test setup, both successful resolver paths were demonstrated in the follow-up dry-run.

The campaign remains **PASS WITH LIMITATIONS** because the Collector was not started and actual metric collection was not tested. DEF-15 remains pending source-code inspection.

#### Evidence notes

- **Count mapping:** the entry reports `6` configured receivers but names five (Redis, MongoDB, Kafka, PostgreSQL, RabbitMQ); the sixth is not identified. The blocked, unsupported and other totals are not itemised per container either, so the `6 / 5 / 1 / 9` split cannot be reconciled against the scenario table from this entry alone.
- **Scope:** every result is a dry-run (evidence class M, layer IMPL). No Collector was started, so nothing here evidences scraping or export.
- **Kafka:** `md-a-kafka` (`sleep infinity`) is tracked as candidate `DEF-15` in the Defect Register. The healthy broker used later (`md-a-kafka-healthy`, Campaigns B–D) is a different container, and its creation is not recorded in this entry.

---

### 19. Campaign B — Live Collection Across Five Supported Receivers

- **Date:** 2026-12-19
- **Layer:** E2E (IMPL for discovery and configuration, OTEL for scraping and export)
- **Evidence:** M (manual)
- **Status:** `PASS WITH LIMITATIONS` for PostgreSQL, Redis, MongoDB and Kafka collection; `FAIL` for RabbitMQ collection (receiver configured, metrics not observed, root cause undetermined). *(Reported per receiver because the stated objective covered all five receivers.)*

#### Objective

Verify whether the OpenTelemetry Collector can start, scrape and export metrics from all five supported receiver types using healthy Docker workloads.

#### Test Environment

**Docker network:** `mini-datadog-all-tech-net`

**Target containers:**
- `md-a-postgres-ready-2` — PostgreSQL
- `md-a-redis` — Redis
- `md-a-mongodb` — MongoDB
- `md-a-rabbitmq-ready-2` — RabbitMQ
- `md-a-kafka-healthy` — Kafka

Non-target Campaign A containers were temporarily stopped to isolate the five target workloads. No unrelated containers were stopped.

#### Execution

1. Backed up the existing telemetry, discovery report, Collector configuration, previous Collector logs and network information.
2. Verified all five target containers were running.
3. Performed health checks:
   - PostgreSQL: accepting connections.
   - Redis: `PONG`.
   - MongoDB: `{ ok: 1 }`.
   - RabbitMQ: `Ping succeeded`.
   - Kafka: startup log confirmed broker started.
4. Ran `go run . -dry-run` to regenerate the configuration after isolating the targets.
5. Confirmed five configured receivers, with zero blocked, unreachable or unsupported workloads.
6. Ran the first live snapshot using `go run .`. Collection occurred, but the Collector container was automatically removed after the snapshot because `-keep-collector` was not specified.
7. Inspected the scheduler and Collector lifecycle code. Confirmed this was expected snapshot-mode behaviour, not a Collector crash.
8. Ran another live snapshot using `go run . -keep-collector` so the Collector would remain available for log inspection.

#### Configuration and Collection Results

| Receiver | Target | Configuration | Raw telemetry |
|---|---|---|---|
| PostgreSQL | `md-a-postgres-ready-2` | PASS | Observed |
| Redis | `md-a-redis` | PASS | Observed |
| MongoDB | `md-a-mongodb` | PASS | Observed |
| Kafka | `md-a-kafka-healthy` | PASS | Observed |
| RabbitMQ | `md-a-rabbitmq-ready-2` | PASS | Not observed |

**Discovery result:** 5 containers discovered, 5 logical services, 5 configured, 0 blocked, 0 unreachable, 0 unsupported.

**Collector state during live snapshot:** Running.

**Collector network:** `mini-datadog-all-tech-net`.

**Trigger:** Manual snapshot execution using `go run . -keep-collector`.

#### RabbitMQ Investigation

RabbitMQ metrics were absent from the raw telemetry output. The following checks were completed:

| Check | Result |
|---|---|
| RabbitMQ container health | PASS |
| Management plugin startup | PASS |
| Management API port 15672 available | PASS |
| RabbitMQ user/permissions and management plugin startup shown in RabbitMQ logs | Observed |
| Collector-side authenticated management API access | Not established |
| Secret environment variable availability at original Collector launch | Not established |
| RabbitMQ receiver present in generated configuration | PASS |
| RabbitMQ metrics pipeline present | PASS |
| RabbitMQ receiver included in Collector binary | PASS |
| RabbitMQ metrics observed in raw telemetry | FAIL — not observed |

The Collector binary includes `rabbitmqreceiver` version `v0.167.0`, with Beta metrics stability.

The saved Campaign B `collector.log` did not contain usable Collector runtime logs; it contained the Docker error `no container mini-datadog-otel`. Therefore, the absence of RabbitMQ-specific errors in that file is not evidence that the running receiver emitted no errors. A later check found that the expected secret environment variable was not present in the then-current PowerShell session, but that does not establish whether it was available when the Collector was originally launched. The root cause remains undetermined.

#### Evidence Files

- Preflight backup: `output/backups/campaign-b-preflight-*`
- Live collection backup: `output/backups/campaign-b-live-20261219-223937`
- RabbitMQ investigation logs: `output/backups/rabbitmq-log-test-20261219-230057/collector.log`
- Generated configuration: `configs/otel-config.yaml`
- Raw telemetry: `output/telemetry.json`

#### Limitations and Observations

1. RabbitMQ did not produce observable metrics despite successful configuration and preliminary health checks.
2. The first snapshot removed the Collector after execution because `-keep-collector` was omitted. This was confirmed as intended application behaviour.
3. The second snapshot retained the Collector for investigation.
4. The first run's Collector log retrieval failed because the container had already been removed.
5. The saved Campaign B `collector.log` contains `no container mini-datadog-otel`, not the Collector's runtime logs; it cannot establish whether RabbitMQ-specific receiver errors occurred.
6. A later PowerShell session did not contain the expected RabbitMQ secret environment variable. Its availability at the original Collector launch was not established.
6. DEF-01 remains open. Discovery-report metric counts are therefore not used as evidence; raw telemetry is used instead.
7. Exact per-service timestamp-gap analysis has not yet been completed.
8. No source-code changes were made.

#### Campaign Conclusion

**Four receivers (PostgreSQL, Redis, MongoDB, Kafka): `PASS WITH LIMITATIONS`. RabbitMQ: `FAIL` (root cause undetermined).**

The Collector successfully started and exported telemetry from four of the five configured receiver types: PostgreSQL, Redis, MongoDB and Kafka.

RabbitMQ receiver configuration and binary availability were confirmed, but RabbitMQ metrics were not observed. Its root cause remains unresolved.

This campaign demonstrates successful live collection for four receiver types. It does not establish successful collection across all five.

#### Evidence notes

- **"Observed" means present in raw telemetry.** Continuity (per-service timestamp gaps) was not analysed (Limitation 7), so the four passing receivers carry that limitation.
- **RabbitMQ checks:** RabbitMQ startup and user/permission setup were observed, and receiver configuration plus pipeline inclusion were confirmed. Authenticated management-API access from the Collector network was not demonstrated. The later missing environment variable observation does not prove the variable was absent at original launch. Tracked as `OBS-04`.
- **Kafka:** collection was demonstrated on `md-a-kafka-healthy`. The `sleep infinity` container behind `DEF-15` was not the subject of any snapshot.
- **Evidence for collection** comes from the second snapshot only; the first snapshot's Collector logs were lost when the container was removed (Limitation 4).

---

### 20. Campaign C — Receiver Fault Isolation and Recovery

- **Date:** 2026-12-19
- **Layer:** OTEL
- **Evidence:** M (manual)
- **Status:** `PASS WITH LIMITATIONS` (C-A `NOT RUN`; C-B and C-C `PASS WITH LIMITATIONS`)
- **ID note:** `C-A`, `C-B`, `C-C` are experiment letters local to Campaign C. They are unrelated to Campaign A/B and to the older `C02`–`C11` IDs.

#### Objective
Evaluate whether a failure or restart of one monitored receiver affects the existing OpenTelemetry Collector or the other monitored receivers.

#### Test Environment
- Collector: `mini-datadog-otel`
- Docker network: `mini-datadog-all-tech-net`
- Targets: PostgreSQL, Redis, MongoDB, RabbitMQ and Kafka.
- Collector ID before experiments: `170f7aacff632f53825c395cb937c622f457f860929c702da0bb4e0b3a28af97`

#### Experiment Results

| Experiment | Scenario | Result |
|---|---|---|
| C-A | MongoDB authentication failure using an incorrect password | `NOT RUN` — MongoDB was configured without authentication. |
| C-B | Stop Kafka for approximately 20 seconds, then start it | `PASS WITH LIMITATIONS` |
| C-C | Restart Kafka while keeping the Collector running | `PASS WITH LIMITATIONS` |

#### C-B — Kafka Stop and Recovery

- Kafka container `md-a-kafka-healthy` was stopped for approximately 20 seconds.
- Kafka was started again successfully.
- Kafka returned to running status.
- Collector remained running throughout the experiment.
- Collector ID remained unchanged.
- Raw telemetry contained datapoints for Kafka, Redis, MongoDB and PostgreSQL.

**Limitations:**
- Timestamp analysis calculated the total observation duration instead of consecutive collection gaps.
- Continuous collection by sibling receivers could not be conclusively established.
- RabbitMQ telemetry was absent.
- Exact Kafka recovery latency was not measured.

#### C-C — Kafka Restart

- Kafka container `md-a-kafka-healthy` was restarted once using Docker.
- Kafka returned to running status.
- Collector remained running.
- Collector ID remained unchanged before and after the restart.

**Limitations:**
- Fresh Kafka telemetry after the restart was not independently verified.
- Sibling receiver timestamp continuity was not measured.
- Exact recovery latency was not measured.

#### C-A — Authentication Experiment Decision

The MongoDB container did not have `MONGO_INITDB_ROOT_USERNAME` or `MONGO_INITDB_ROOT_PASSWORD` configured. Its generated receiver configuration also contained no authentication credentials.

The wrong-password experiment was therefore skipped rather than modifying or recreating the existing MongoDB container.

#### Evidence and Artifacts

- Preflight backup: `output/backups/campaign-c-preflight-20261219-231424`
- C-B recovery evidence: `output/backups/campaign-c-kafka-recovery-20261219-232345`
- C-C restart evidence: `output/backups/campaign-c-kafka-restart-20261219-232838`

Each experiment's evidence directory contains telemetry and relevant Collector/network inspection data and logs, as applicable.

#### Conclusion

The existing Collector remained running with the same container ID during both Kafka interruption and restart experiments. Kafka recovered to running status in both cases.

The experiments provide evidence of Collector container stability during individual receiver disruptions. However, they do not conclusively establish uninterrupted sibling receiver collection or fresh telemetry recovery after the second Kafka restart.

**Final Status: `PASS WITH LIMITATIONS`**

No source-code or configuration changes were made during Campaign C.

#### Evidence notes

- **What is supported:** Collector container stability (running, same container ID) through a Kafka stop and a Kafka restart. **What is not established:** continuous collection by sibling receivers, and fresh Kafka telemetry after the restart. Scored on their own, those two aspects would be `INCONCLUSIVE`.
- **Not recorded:** whether the Collector logged Kafka receiver errors during the ~20 s stop window.
- **C-A:** the authenticated MongoDB path was not exercised.

---

### 21. Campaign D — Parser, Lifecycle Modes and Python Topology Analysis

- **Date:** 2026-12-19
- **Layer:** IMPL (OTEL applies only to Collector lifecycle persistence)
- **Evidence:** M (manual)
- **Status:** `PASS WITH LIMITATIONS` (D1 `PASS WITH LIMITATIONS`; D2a `PASS`; D2b `PASS WITH LIMITATIONS`; D3 `PASS WITH LIMITATIONS`)

#### Objective

Evaluate raw telemetry parsing, Collector reconciliation in periodic and continuous modes, and Python-based infrastructure topology reconstruction using the saved Campaign B telemetry.

#### D1 — Parser and Raw Telemetry Audit

**Input files:**
- `output/backups/campaign-b-live-20261219-223937/telemetry.json`
- `output/backups/campaign-b-live-20261219-223937/discovery-report.json`

**Results:**
- Raw telemetry records: 8
- Metric datapoints reported by Python exporter: 239
- Observed receiver scopes: 4
- Observed services:
  - `md-a-kafka-healthy`
  - `md-a-mongodb`
  - `md-a-postgres-ready-2`
  - `md-a-redis`

**Findings:**
- Four receiver scopes were present in both raw telemetry and the discovery report.
- RabbitMQ telemetry was absent, consistent with the unresolved Campaign B collection issue.
- DEF-01 remains relevant: discovery-report metric counts should not be treated as authoritative datapoint counts.
- Resource summary limitations remain.

**Result:** `PASS WITH LIMITATIONS`

#### D2a — Periodic Mode

**Command:**
`go run . -mode periodic -discovery-interval 15s -keep-collector`

**Results:**
1. With no environment changes, the Collector ID remained unchanged across a 20-second observation.
2. Stopping `md-a-mongodb` caused periodic discovery to detect its removal.
3. The generated configuration dropped the MongoDB receiver.
4. The Collector was replaced; its ID changed.
5. Restarting MongoDB caused discovery to detect its return.
6. The MongoDB receiver was added back to the configuration.
7. The Collector was replaced again.
8. On periodic process exit, the Collector remained running because `-keep-collector` was specified.

**Evidence:**
- Preflight: `output/backups/campaign-d-periodic-preflight-20261219-233643`
- Final Collector logs: `collector-final.log` in the same directory.

**Result:** `PASS`

#### D2b — Continuous Mode

**Command:**
`go run . -mode continuous -discovery-interval 15s -keep-collector`

**Controlled experiment:**
- Stopped only `md-a-kafka-healthy`.
- Continuous mode detected the container stop event.
- Kafka disappeared from discovery and its receiver was removed.
- Restarted Kafka.
- Continuous mode detected the start event.
- Kafka reappeared in discovery and its receiver was configured again.
- Collector remained running throughout.
- After continuous mode exited, the Collector remained running.

**Observed events:**
- `[event] source=container action=stop`
- `[event] source=container action=start`

**Limitation:**
The captured console output does not establish whether events were detected before the next 15-second discovery interval. Event detection was demonstrated, but event-detection latency was not measured.

**Evidence:**
`output/backups/campaign-d-continuous-final-20261219-234907`
- `collector.log`
- `collector-inspect.json`
- `network-inspect.json`

**Result:** `PASS WITH LIMITATIONS`

#### D3 — Python Topology Reconstruction

**Input files:**
- `output/backups/campaign-b-live-20261219-223937/telemetry.json`
- `output/backups/campaign-b-live-20261219-223937/discovery-report.json`

**Output directory:**
`output/backups/campaign-d-python-results`

**Mode A — Telemetry-only reconstruction:**
- Records: 8
- Metric datapoints: 239
- Observed receiver scopes: 4
- Nodes: 24
- Edges: 26

**Mode B — Combined reconstruction:**
- Nodes: 38
- Edges: 41
- Telemetry-only nodes: 14
- Discovery-only nodes: 14
- Combined nodes: 10

**Nine-layer coverage findings:**
- Infrastructure service identities were reconstructed from telemetry.
- Application caller identity was explicitly reported as unavailable.
- The report did not establish which application service communicates with each database or broker.
- Additional evidence would be needed, including distributed traces, application logs, and eBPF instrumentation.

**Report inconsistencies requiring caution:**
- Layer 3 describes a consumer-group-to-topic edge despite the observed consumer-group list being empty.
- Layer 9 reports a RabbitMQ dead-letter queue despite RabbitMQ telemetry being absent from Campaign B.
- These claims are not treated as proven telemetry observations without further evidence.

**Result:** `PASS WITH LIMITATIONS`

#### Overall Campaign D Conclusion

Campaign D demonstrated:
- Raw telemetry and discovery-report comparison.
- Periodic reconciliation when a monitored container is removed and restored.
- Continuous-mode Docker stop/start event detection.
- Collector lifecycle persistence when `-keep-collector` is used.
- Python infrastructure topology reconstruction from saved telemetry and discovery data.

Limitations:
- RabbitMQ collection remains unresolved.
- DEF-01 and parser resource-summary limitations remain.
- Continuous event-detection latency was not measured.
- Application-level caller identity and dependency attribution remain unavailable.
- Some nine-layer report claims require additional validation.

**No source-code or configuration changes were made during Campaign D.**

**Overall Status: `PASS WITH LIMITATIONS`**

#### Evidence notes

- **Labels:** the original entry used `D2` for both lifecycle experiments; they are now `D2a` (periodic) and `D2b` (continuous).
- **D1:** the recorded counts (`8` records, `239` datapoints) come from the Python exporter on a saved Campaign B backup. The discovery-report's own count is not recorded, so `DEF-01` is not re-demonstrated here.
- **D2a:** the no-change check was a 20 s observation against a 15 s interval. Collector cleanup on exit without `-keep-collector` is not recorded.
- **D2b:** `[event]` lines show container stop/start events were observed. This does not resolve which trigger caused C04's reconciliation (a separate run). The entry says the Collector "remained running" but does not say whether it was replaced (new ID) as in D2a, so that is unresolved.
- **D3:** the entry does not record re-running `test_topology_reconstruction.py` or `server.py`. The two report claims it flags as unproven are tracked as `OBS-05` and `OBS-06`.

---

### 22. Python Telemetry Topology Test Suite — Rerun

- **Date:** 2026-12-20
- **Exact command:** `python -m unittest discover -s experiments/telemetry-topology/tests -v`
- **Test type:** Automated Python unit/integration test run against the saved telemetry dataset.
- **Expected result:** Synthetic input and HTTP endpoint tests pass; real-telemetry Mode A/B/C and coverage test validates the supplied dataset.
- **Actual result:**
  - `test_generalizability_with_synthetic_non_monocle_otel`: **PASS**.
  - `test_http_server_endpoints`: **PASS**.
  - `test_real_telemetry_mode_a_b_c_and_coverage`: **FAIL**.
  - The real-telemetry test expected service labels `kafka`, `mongodb`, `postgres`, `rabbitmq`, and `redis`. The observed labels were `md-a-kafka-healthy`, `md-a-mongodb`, `md-a-postgres-ready-2`, and `md-a-redis`; RabbitMQ was absent.
  - The test stopped at the service-label assertion. Its later Mode B/C and coverage assertions were not completed in this run.
- **Status:** `FAIL` — the test suite did not pass in this rerun. Two tests passed and one failed.
- **Layer attribution:** IMPL — automated Python test execution and topology experiment.
- **Evidence:** Console output from the command above; input telemetry is NDJSON.
- **Limitations:** The failure establishes a mismatch between expected labels and the labels in the saved dataset, plus absent RabbitMQ telemetry. It does not by itself establish a topology-algorithm defect. No successful rerun with adjusted expected labels is recorded. No source code or tests were modified.

---

### 23. Synthetic Reproduction of DEF-01 and DEF-02

- **Date:** 2026-12-20
- **Test type:** Controlled synthetic parser reproduction using a temporary Go program and synthetic OTLP NDJSON outside the repository.
- **Objective:** Check whether the parser behaviours identified in Test 13 occur with a small input whose metric and resource counts are known.
- **Input:** Two unique metric objects containing three actual datapoints in total, and two `resourceMetrics` blocks under the same scope (`synthetic.receiver`). The first resource had `service.name=service-alpha`; the second had `service.name=service-beta`.
- **Temporary test location:** `C:\Users\Shri Nanthana\AppData\Local\Temp\mini-datadog-defect-verification`
- **Observed output:**
  ```text
  MetricCount: 2
  DataPointCount: 2
  ResourceSummary: map[service.name:service-beta]
  Synthetic input datapoints: 3
  ```
- **Result:** Both parser behaviours were reproduced:
  - **DEF-01:** the parser returned `DataPointCount: 2` for three actual datapoints because it counted metric objects.
  - **DEF-02:** the later resource summary (`service-beta`) replaced the earlier resource summary (`service-alpha`) for the same scope.
- **Status:** `PASS` for the reproduction objective. This means the defects were reproduced, not that the parser behaved correctly.
- **Evidence class:** S — manually executed synthetic verification.
- **Limitations:** The input was synthetic; this was not a new live Collector experiment. No permanent regression tests were added. No repository source, test or configuration files were modified. Both defects remain open and unfixed.

---

### 24. Redis Timestamped Failure and Recovery

- **Date:** 2026-12-20 (local timestamps use `+05:30`)
- **Test type:** Controlled live Docker and OpenTelemetry Collector failure/recovery experiment.
- **Objective:** Observe Redis receiver behaviour while the Redis target is stopped and restarted, and check whether the Collector remains running and Redis telemetry is observed after recovery.
- **Baseline (`2026-12-20T01:29:16.4370113+05:30`):**
  - Redis was running; `redis-cli PING` returned `PONG`.
  - Collector `mini-datadog-otel` was running with `RestartCount=0`.
  - Baseline telemetry snapshot: `output/backups/redis-recovery-baseline-20261220-012934-telemetry.json`.
- **Failure injection:**
  - Redis stop initiated at `2026-12-20T01:30:25.6246890+05:30`.
  - Collector observed at `2026-12-20T01:30:43.6325823+05:30`: still running, `RestartCount=0`.
  - Redis receiver `redis/instance_4` logged scrape failures at `2026-12-19T20:00:59.087Z` and `2026-12-19T20:01:24.496Z`.
  - Error: `dial tcp: lookup md-a-redis: i/o timeout`. This was a DNS lookup timeout; it was not a recorded TCP connection-refused error.
- **Recovery:**
  - Redis restart initiated at `2026-12-20T01:31:50.2336350+05:30`.
  - Redis `PING` returned `PONG` at `2026-12-20T01:32:00.9431990+05:30`.
  - A post-recovery telemetry observation at `2026-12-20T01:32:57.5561136+05:30` found 19 matches for `md-a-redis` in the latest 100 lines of the telemetry file; Redis metric `redis.clients.blocked` was identified.
  - Collector health checked at `2026-12-20T01:33:59.1045938+05:30`: `Status=running`, `RestartCount=0`.
- **Evidence files:**
  - Baseline snapshot: `output/backups/redis-recovery-baseline-20261220-012934-telemetry.json`.
  - Collector log: `output/backups/redis-recovery-collector-20261220-013410.log`.
  - A post-recovery telemetry copy was saved under `output/backups/`; its exact filename was not retained in this log.
- **Status:** `PASS WITH LIMITATIONS`.
- **Layer attribution:** OTEL — receiver scrape failure and post-recovery telemetry observation; Collector process stability was also observed.
- **Conclusion:** The failure was observed in the Redis receiver logs, Redis was restarted and returned `PONG`, Redis-specific telemetry was present after recovery, and the Collector remained running with no restart.
- **Post-experiment environment shutdown:** Stopped `mini-datadog-otel`, `md-a-rabbitmq-ready-2`, `md-a-postgres-ready-2`, `md-a-kafka-healthy`, `md-a-mongodb` and `md-a-redis`. The subsequent `docker ps` showed no running containers. This stopped the containers; it did not delete containers, images or volumes.
- **Limitations:** The exact timestamp of the first successful post-recovery scrape was not captured, so recovery latency cannot be calculated. File growth alone was not treated as proof of recovery. No source code, Collector configuration or tests were modified.

---

## Defect Register

Defects are kept here, separate from test verdicts. "Evidence" states how each was established. "Open" means no fix is recorded in any of the three documents.

### Confirmed defects

| ID | Defect | Location | Evidence | Demonstration | Status |
|---|---|---|---|---|---|
| `DEF-01` | `DataPointCount` counts metric objects, not nested `dataPoints[]`; reported datapoint totals are wrong whenever a metric has more than one data point | `output/json.go:139–142` | Code inspection (Test 13), live count discrepancy (Test 5), and synthetic reproduction (Entry 23) | Yes: Test 5 reported `52` vs `62` in raw telemetry; Entry 23 returned `2` for `3` synthetic datapoints. | Open |
| `DEF-02` | `ResourceSummary` is overwritten per `resourceMetrics` block within the same scope, losing earlier resource attributes | `output/json.go:133–135` | Code inspection (Test 13) and synthetic reproduction (Entry 23) | Synthetic reproduction only: `service-alpha` was replaced by later `service-beta`; not demonstrated with live telemetry. | Open |
| `DEF-03` | `-dry-run` never calls `ValidateOTelConfig` (the `if colErr == nil && r.cfg.DryRun` block is empty) | `scheduler/scheduler.go:126–128` | Code inspection (audit); noted in Test 4. Previously referenced as `BUG-01`. | Not demonstrated live | Open |
| `DEF-04` | CLI flag defaults (`-mode`, `-discovery-interval`, `-collection-interval`) override `configs/integrations.yaml` values | `main.go:20–23`; `scheduler/scheduler.go:39–51` | Code inspection (audit). Previously referenced as `BUG-02`. | Not tested | Open |
| `DEF-05` | `WorkLoad.Fingerprint()` omits `Networks`, `Entrypoint`, `ExposedPorts`, `ReplicaNumber` and `secretEnv`, so network-only changes or secret rotations can appear `unchanged` | `workload/entity.go:82–111` | Code inspection (audit) | Not tested. C04's changes were container stop/start (presence changes), which this omission does not affect. | Open |

### Defect candidates (pending source inspection)

| ID | Candidate | Evidence | Status |
|---|---|---|---|
| `DEF-15` | A Kafka-classified container running `sleep infinity` (`md-a-kafka`, `apache/kafka:3.8.0`) received a `kafkametrics` receiver at `md-a-kafka:9092`, so the generated configuration may target a workload that is not running Kafka | Campaign A: console `[CONFIGURED] md-a-kafka`; `discovery-report.json` entries under `workloads` and `resolution.configured`. No snapshot was run against this container, so a collection failure is not demonstrated. | Pending source-code inspection |

### Additional defects reported by the capability audit (static inspection; not re-verified by a live test)

| ID | Defect | Location | Audit §5 ref |
|---|---|---|---|
| `DEF-06` | Resource-attribute parsing reads only `StringValue`; `intValue`, `doubleValue`, `boolValue`, `arrayValue` are ignored (also confirmed by Test 13 inspection) | `output/json.go:69–75, 120–124` | Known finding 3 |
| `DEF-07` | `sum`, `gauge`, `histogram` payloads are `json.RawMessage` and never parsed; `exponentialHistogram` and `summary` are not declared (Test 13) | `output/json.go:66–88` | — |
| `DEF-08` | False `unreachable` for published host ports bound to non-loopback IPs or remote Docker hosts | `resolver/matcher.go:103–113`; `resolver/resolver.go:181–196` | Additional 3 |
| `DEF-09` | `DOCKER_TLS_VERIFY` / `DOCKER_CERT_PATH` not forwarded to the `docker` CLI; `DOCKER_HOST` may be duplicated | `collector/network.go:11–20` | Additional 4 |
| `DEF-10` | `tls.insecure: true` forced when `Enabled: true` without cert paths | `resolver/receiver.go:80–82` | Additional 5 |
| `DEF-11` | Continuous mode captures `env` once and does not ignore the Collector's own container events (redundant cycles) | `scheduler/scheduler.go:71–77, 178–207` | Additional 6 |
| `DEF-12` | MySQL classified but unsupported by the resolver; Go classification relies on narrow signals | `technology/database.go:85–102`; `technology/application.go:63–78` | Additional 8 |
| `DEF-13` | No Docker `*_FILE` secret support | `resolver/template.go` | Additional 9 |
| `DEF-14` | `go.mod` declares `go 1.27.5`, which the audit calls non-standard. Log Tests 1–2 built and ran successfully in the test environment, so impact is unresolved. | `go.mod` | Additional 10 |

Unimplemented capabilities (application metrics, traces, logs, Kubernetes API discovery, direct containerd discovery, `/proc` discovery) are tracked in the capability audit, not here.

### Observations (not yet classified as defects)

| ID | Observation | Seen in |
|---|---|---|
| `OBS-01` | `output/discovery-report.json` and the console report Collector process health (`running: true`) but not per-receiver scrape health. Zero batches (C02) and partial-scrape degradation (C07) were visible only in Collector logs. Recorded as an observed limitation, not fixed; whether it is a defect or by design is not decided in these documents. | C02, C07 (also Stage 6, C08 where errors appear only in Collector logs); Campaign B (RabbitMQ configured, no telemetry) |
| `OBS-02` | Non-blocking Collector warnings: PostgreSQL receiver feature gate `receiver.postgresql.separateSchemaAttr` not enabled; the `batch` processor is deprecated. | Stage 5 |
| `OBS-03` | Test-coverage gap: `TestTelemetryParserAndLifecycleModes` asserts only `TotalBatches` and `len(ByScope)`; the synthetic metric has no data-point payload. | Test 13 |
| `OBS-04` | RabbitMQ receiver is configured and `rabbitmqreceiver` `v0.167.0` is in the Collector binary, but no RabbitMQ metrics appeared in raw telemetry. The saved Campaign B `collector.log` did not contain Collector runtime logs, so it cannot establish whether RabbitMQ-specific receiver errors occurred. Root cause undetermined. | Campaign B, D1 |
| `OBS-05` | Python topology report (Layer 3) describes a consumer-group-to-topic edge although the observed consumer-group list was empty. Not treated as a proven observation. | Campaign D3 |
| `OBS-06` | Python topology report (Layer 9) reports a RabbitMQ dead-letter queue although RabbitMQ telemetry was absent. Not treated as a proven observation. | Campaign D3 |
| `OBS-07` | The December 20 Python real-telemetry test expected generic service labels but the saved telemetry contained container-derived service labels; RabbitMQ was absent. The test failed at this assertion, so later Mode B/C and coverage assertions were not reached. This is a test/data label mismatch in the recorded run, not proof of an algorithm defect. | Entry 22 |

---

## Evidence Gaps and Unrecorded Information

The following information is not present in the recorded evidence:

1. **C01 and C10:** no record exists; no status is assigned.
2. **C04:** the trigger of reconciliation (Docker event or 15 s interval) is not recorded. D2b observed `[event]` lines in a separate run; this does not establish C04's trigger.
3. **C05 and Stage 5:** the times at which the report and raw-telemetry counts were taken are not recorded.
4. **C06:** snapshot capture times and the reconnect time were not recorded.
5. **C07:** error and partial-export timestamps do not pair one-to-one.
6. **C08:** the method used to produce the two-instance configuration is not recorded; per-receiver continuity of `pg-stage5` during the pause is not established; no date is recorded.
7. **C09:** per-service timestamp-gap evidence for each interval and timestamped error evidence for the pause windows are absent; no date is recorded.
8. **C02:** the cause of the DNS failure is not independently verified (Collector networks were not recorded).
9. **Date convention:** entry dates appear to follow a local offset (C06 records `+05:30`) while UTC stamps fall on the previous day. The time zone of `output/backups/...-YYYYMMDD-HHMMSS` folder names (Campaigns A–D) is not stated.
10. **Campaign A:** the sixth configured receiver is not identified, and the `6 / 5 / 1 / 9` resolution totals are not itemised per container.
11. **`md-a-kafka-healthy`:** its creation is not recorded, though Campaigns B–D use it.
12. **Campaign B:** the RabbitMQ root cause is undetermined; per-service timestamp-gap analysis was not completed for the four observed receivers.
13. **Campaign C:** sibling-receiver continuity and fresh Kafka telemetry after restart are not established; Kafka receiver errors during the stop window are not recorded.
14. **Campaign D:** whether the Collector was replaced in D2b is not stated; D1 does not record the report's own count; `server.py` was not separately re-run as part of D3; two topology-report claims are unproven (`OBS-05`, `OBS-06`). The later Python test rerun is recorded separately in Entry 22.
15. **December 20 Python rerun:** the real-telemetry test failed at the service-label assertion; Mode B/C and coverage assertions were not reached. No successful rerun with adjusted labels is recorded.
16. **December 20 synthetic parser reproduction:** DEF-01 and DEF-02 were reproduced with synthetic input; no permanent regression tests or fixes were added.
17. **December 20 Redis recovery:** the first successful post-recovery scrape timestamp and exact recovery latency were not captured; the exact timestamped name of the post-recovery telemetry copy was not retained.
18. **Identifiers:** `C-A`/`C-B`/`C-C` (Campaign C) are experiment letters local to that campaign and resemble the older `C`-series IDs.

---

## Revision History

Verdicts and labels that differ from the first recording of the entry.

| Entry | First recorded | Current | Basis |
|---|---|---|---|
| 3 | `PASS` (2 `SKIPPED`) | `PASS WITH LIMITATIONS` | 2 of 3 tests were not run |
| 6 (C02) | `PASS` | `PASS WITH LIMITATIONS` | Failure root cause only partly evidenced; reporting limitation observed |
| 12 (C06) | `PASS` | `PASS WITH LIMITATIONS` | Interruption evidence rests on latest timestamps; reconnect time not captured |
| 13 | `FINDINGS CONFIRMED — READ-ONLY INSPECTION` | `N/A (inspection)` | An inspection carries no pass/fail verdict |
| 15 (C08) | `PASS (with evidence limitation)` | `PASS WITH LIMITATIONS`; attempt 1 `INVALIDATED` | Status vocabulary; first attempt void |
| 16 (C09) | `PASS (with evidence limitation)` | `PASS WITH LIMITATIONS` | Status vocabulary |
| 19 (Campaign B) | `PASS WITH LIMITATIONS` (single verdict) | 19a `PASS WITH LIMITATIONS`; 19b `FAIL` | Objective covered five receivers; RabbitMQ metrics not observed |
| 20 (C-A) | `NOT EXECUTED` | `NOT RUN` | Status vocabulary |
| 21 (Campaign D) | Two experiments labelled `D2` | `D2a`, `D2b` | Duplicate label |
| 19b (Campaign B) | RabbitMQ checks described as authenticated and secret-present | Authentication from Collector network and launch-time secret availability marked not established | Existing evidence did not demonstrate either condition |
| 22 | Not present | Python topology suite rerun: `FAIL` (2 passed, 1 failed) | December 20 rerun reached real-telemetry label assertion; Mode B/C and coverage checks did not complete |
| 23 | Not present | Synthetic reproduction of DEF-01 and DEF-02 | Two metric objects/three datapoints; later resource attributes overwrote earlier attributes |
| 24 | Not present | Redis failure/recovery: `PASS WITH LIMITATIONS` | Timestamped receiver failure, Redis PONG after restart, post-recovery Redis metric observed, Collector restart count 0 |
| 19, 21 | Layer `E2E / OTEL`; `IMPL / OTEL` | `E2E`; `IMPL` | Single primary layer; secondary layer stated in the entry |
