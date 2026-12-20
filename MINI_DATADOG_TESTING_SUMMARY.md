# Mini-Datadog — Testing Summary

> **Purpose:** A short, teammate-facing overview of what has been tested, what currently works, and what remains unresolved.  
> **Evidence cutoff:** 20 December 2026  
> **Detailed record:** [`docs/TEST_EXECUTION_LOG.md`](docs/TEST_EXECUTION_LOG.md)

This summary is an entry point, not a replacement for the execution log. It intentionally omits most command output, timestamps and experiment-by-experiment detail. Use the detailed log when you need to verify how a result was obtained or understand its limitations.

## At a glance

| Area | Recorded result | What it means |
|---|---|---|
| Go static checks | **PASS** | `go vet ./...` completed without diagnostics. |
| Go automated tests | **PASS** | All 6 Go test functions passed with the race detector. |
| Live Docker discovery and collection | **PARTIAL** | The recorded experiments discovered workloads and collected telemetry from Redis, PostgreSQL, MongoDB and Kafka. |
| RabbitMQ collection | **UNRESOLVED** | RabbitMQ was configured, but no RabbitMQ telemetry was observed. The cause has not been established. |
| Failure and recovery experiments | **PARTIAL** | Redis, PostgreSQL and Kafka scenarios were exercised. Some recovery timing and continuity evidence was not captured. |
| Python topology tests | **PARTIAL / FAIL** | The synthetic test and HTTP endpoint test passed in the 20 December run; the real-telemetry test failed at a service-label assertion. |
| Parser defects | **2 reproduced** | DEF-01 and DEF-02 were reproduced with synthetic input and remain unfixed. |

**Overall:** The project has passing Go checks and evidence of live telemetry collection from four receiver types. It does not yet have a passing, automated live end-to-end suite. Several reporting and integration issues remain open.

## What has been demonstrated

- `go vet ./...` passed.
- `go test -v -race ./...` passed all six Go test functions.
- Live telemetry was observed for **Redis, PostgreSQL, MongoDB and Kafka** in the recorded Docker/Collector experiments.
- Redis, PostgreSQL and Kafka stop/restart or failure scenarios were exercised. The detailed log records which scenarios showed recovery and which lacked sufficient timing or continuity evidence.
- In the 20 December Redis experiment, Redis returned to `PONG`, Redis-specific telemetry was observed after recovery, and the Collector remained running with `RestartCount=0`. The exact first successful scrape time was not captured.
- The Python synthetic topology test passed. The HTTP endpoint test also passed in the 20 December rerun.

These results apply only to the recorded scenarios. They do not establish that every receiver, failure mode or topology is supported.

## What is broken or unresolved

### Confirmed and reproduced defects

| ID | Finding | Evidence and current status |
|---|---|---|
| **DEF-01** | `DataPointCount` counts metric objects rather than the datapoints inside them. | Seen in code inspection, a live count discrepancy and a synthetic reproduction. **Open; reproduced; not fixed.** |
| **DEF-02** | `ResourceSummary` is overwritten when multiple resource-metrics blocks share a scope, losing earlier resource attributes. | Seen in code inspection and synthetic reproduction. **Open; reproduced; not fixed.** |
| **DEF-03** | `-dry-run` does not call `ValidateOTelConfig`. | Identified by code inspection. **Open; not demonstrated as a live failure.** |
| **DEF-05** | The workload fingerprint omits selected fields, including network and secret-related fields, so some changes may be missed. | Identified by code inspection. **Open; not tested directly.** |

### Integration and test findings

| ID | Finding | Current understanding |
|---|---|---|
| **OBS-04** | RabbitMQ was configured, but no RabbitMQ metrics appeared in raw telemetry. | Root cause is undetermined. The saved Campaign B Collector log does not contain the runtime evidence needed to establish a receiver-specific cause. |
| **OBS-07** | The Python real-telemetry test expected generic service labels, while the saved telemetry contained container-derived labels; RabbitMQ was also absent. | The test failed at the service-label assertion. Mode B/C and coverage assertions were not reached. This is not proof of an algorithm defect. |
| **OBS-01** | The discovery report shows Collector process health, not per-receiver scrape health. | Receiver errors and partial-scrape degradation were visible in Collector logs, not represented in the report. |
| **OBS-05 / OBS-06** | Two topology report claims were not supported by the available telemetry. | The consumer-group/topic and RabbitMQ dead-letter-queue claims remain unproven. |

The capability audit also records additional code-inspection findings (DEF-04 and DEF-06 through DEF-14). They have not all been independently reproduced or verified in live experiments. See the [Defect Register](docs/TEST_EXECUTION_LOG.md#defect-register) for locations and evidence classifications.

## Work items suggested by the evidence

This is a concise engineering handoff, not a claim that these items have already been assigned or tracked in GitHub.

1. **Correct DEF-01 and DEF-02.** Both affect the accuracy of telemetry summaries and have been reproduced with controlled synthetic input.
2. **Investigate RabbitMQ collection (OBS-04).** Establish whether the receiver can authenticate, connect, scrape and export metrics; the existing evidence does not identify the failure point.
3. **Align the Python real-telemetry test with its intended input contract (OBS-07).** Decide whether the test should use container-derived service labels, a normalized fixture, or an explicit mapping. Preserve the distinction between a test/data mismatch and an algorithm failure.
4. **Address the reporting limitation (OBS-01).** The current report's `running` state must not be mistaken for proof that every configured receiver is scraping successfully.
5. **Review the remaining static findings.** DEF-03, DEF-04 and DEF-06–DEF-14 need triage against the relevant code and intended behaviour; the detailed log records which are inspection-only and which remain untested.

## Test coverage and limitations

- The six Go tests are automated unit tests using synthetic or in-memory data. They are not a live Docker/Collector end-to-end suite.
- Live Docker/Collector experiments were manual. Their detailed steps and observations are in the execution log; they are not currently a repeatable automated test suite.
- The Python suite depends on telemetry data for its real-telemetry test. In the 20 December run, two tests passed and one failed at the service-label assertion.
- The execution log references local `output/` and backup paths. Those artifacts are not included in Git and may not exist in a fresh clone.
- Some experiment timings, per-service continuity checks and original setup details were not recorded. The detailed log explicitly lists these evidence gaps.

## Related project documents

- [Detailed test execution log](docs/TEST_EXECUTION_LOG.md) — experiment commands, outcomes, evidence, limitations, defect register and observations.
- [Capability audit](MINI_DATADOG_CAPABILITY_AUDIT.md) — implemented capabilities and code-inspection findings.
- [Gaps register](MINI_DATADOG_GAPS.md) — known capability and implementation gaps.

---

**Maintenance note:** Update this summary when a defect's status or a major test outcome changes. Keep detailed experiment records in the execution log; do not duplicate command transcripts or every historical revision here.
