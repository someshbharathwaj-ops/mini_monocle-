# Telemetry-Based Infrastructure Reconstruction Experiment

Experimental validation tool inside `mini-DataDog/experiments/telemetry-topology/` evaluating how much of a distributed system can be reconstructed exclusively from Mini-Datadog's Phase 01 OpenTelemetry output (`output/telemetry.json`) versus combined workload discovery (`output/discovery-report.json`) and isolated ground truth (`../mini-monocle/validation/`).

## Run CLI Artifact Generation

```powershell
python experiments/telemetry-topology/exporter.py
```

Outputs are written to `experiments/telemetry-topology/outputs/`:
- `graph_mode_a.json` — Telemetry-only reconstructed graph
- `graph_mode_b.json` — Combined discovery + telemetry graph
- `evidence_report.json` — Per-node and per-edge provenance
- `nine_layer_coverage.json` — Coverage analysis across Sofyengine's 9 layers
- `missing_evidence_report.json` — Identified telemetry blind spots & required collection mechanisms
- `mode_a_vs_mode_b.json` — Comparison of Mode A vs Mode B
- `ground_truth_comparison.json` — Mode C precision/recall evaluation
- `summary_report.md` — Concise Markdown summary

## Launch Interactive Topology Explorer

```powershell
python experiments/telemetry-topology/server.py --port 8765
```

Open `http://127.0.0.1:8765` in a browser.

## Run Automated Tests

```powershell
python -m unittest discover -s experiments/telemetry-topology/tests -v
```
