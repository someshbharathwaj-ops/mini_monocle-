"""Orchestrates Mode A, Mode B, Mode C, and generates all required output artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from combined_reconstructor import compare_mode_a_vs_mode_b, reconstruct_combined
from coverage_analyzer import analyze_nine_layers, build_missing_evidence_report
from ground_truth import evaluate_against_ground_truth
from telemetry_parser import reconstruct_from_telemetry

EXPERIMENT_DIR = Path(__file__).resolve().parent
DEFAULT_DATADOG_ROOT = EXPERIMENT_DIR.parents[1]
DEFAULT_TELEMETRY = DEFAULT_DATADOG_ROOT / "output" / "telemetry.json"
DEFAULT_DISCOVERY = DEFAULT_DATADOG_ROOT / "output" / "discovery-report.json"
DEFAULT_VALIDATION = DEFAULT_DATADOG_ROOT.parent / "mini-monocle" / "validation"
DEFAULT_OUTPUT_DIR = EXPERIMENT_DIR / "outputs"


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _extract_evidence_report(mode_a: dict[str, Any], mode_b: dict[str, Any] | None) -> dict[str, Any]:
    def _summarize(graph: dict[str, Any]) -> dict[str, Any]:
        return {
            "mode": graph.get("mode"),
            "nodes": [
                {
                    "id": n["id"],
                    "label": n["label"],
                    "category": n["category"],
                    "evidence_classification": n.get("evidence_classification"),
                    "evidence_source": n.get("evidence_source"),
                    "evidence": n.get("evidence"),
                }
                for n in graph.get("nodes", [])
            ],
            "edges": [
                {
                    "id": e["id"],
                    "source": e["source"],
                    "target": e["target"],
                    "relation": e["relation"],
                    "evidence_classification": e.get("evidence_classification"),
                    "evidence_source": e.get("evidence_source"),
                    "evidence": e.get("evidence"),
                }
                for e in graph.get("edges", [])
            ],
        }

    return {
        "mode_a": _summarize(mode_a),
        "mode_b": _summarize(mode_b) if mode_b else None,
    }


def _render_markdown_summary(
    mode_a: dict[str, Any],
    mode_b: dict[str, Any] | None,
    a_vs_b: dict[str, Any] | None,
    coverage: dict[str, Any],
    missing: dict[str, Any],
    gt: dict[str, Any] | None,
) -> str:
    lines = [
        "# Telemetry-Based Infrastructure Reconstruction Report",
        "",
        "## Research Question",
        missing["research_answer"],
        "",
        "## Mode A — Telemetry-Only Summary",
        f"- Nodes reconstructed: `{mode_a['summary']['node_count']}`",
        f"- Edges reconstructed: `{mode_a['summary']['edge_count']}`",
        f"- Metric datapoints processed: `{mode_a['summary']['total_metric_datapoints']}`",
        f"- Observed OTel receiver scopes: `{', '.join(mode_a['summary']['observed_scopes'])}`",
        "",
    ]
    if mode_b and a_vs_b:
        lines.extend([
            "## Mode B — Combined Discovery + Telemetry Summary",
            f"- Nodes: `{mode_b['summary']['node_count']}` (telemetry-only: `{mode_b['summary']['telemetry_only_nodes']}`, discovery-only: `{mode_b['summary']['discovery_only_nodes']}`, combined: `{mode_b['summary']['combined_nodes']}`)",
            f"- Edges: `{mode_b['summary']['edge_count']}`",
            f"- Logical services gained from discovery: `{', '.join(a_vs_b['gained_in_mode_b']['logical_services'])}`",
            f"- Networks gained from discovery: `{', '.join(a_vs_b['gained_in_mode_b']['networks'])}`",
            "",
        ])
    if gt:
        ea = gt["mode_a_telemetry_only"]
        eb = gt["mode_b_combined_discovery_and_telemetry"]
        lines.extend([
            "## Mode C — Ground-Truth Validation Summary",
            f"- **Mode A Entity Recall:** `{ea['entities']['matched_count']}/{ea['entities']['expected_count']}` (`{ea['entities']['recall']}`), Precision: `{ea['entities']['precision']}`",
            f"- **Mode B Entity Recall:** `{eb['entities']['matched_count']}/{eb['entities']['expected_count']}` (`{eb['entities']['recall']}`), Precision: `{eb['entities']['precision']}`",
            f"- **Mode A Dependency Relationship Recall:** `{ea['relationships']['matched_count']}/{ea['relationships']['expected_count']}` (`{ea['relationships']['recall']}`)",
            f"- **Mode B Dependency Relationship Recall:** `{eb['relationships']['matched_count']}/{eb['relationships']['expected_count']}` (`{eb['relationships']['recall']}`)",
            "",
        ])
    lines.append("## Nine-Layer Coverage Overview")
    for layer in coverage.get("layers", []):
        lines.append(f"### {layer['layer_number']}. {layer['layer']}")
        lines.append(f"- **Reconstructed:** {len(layer['reconstructed'])} item(s)")
        lines.append(f"- **Unavailable:** {len(layer['unavailable'])} item(s)")
        lines.append(f"- **Additional evidence required:** {', '.join(layer['additional_evidence_required'])}")
        lines.append("")
    return "\n".join(lines)


def _display_path(p: Path | str | None) -> str | None:
    if p is None:
        return None
    path = Path(p).resolve()
    workspace_root = DEFAULT_DATADOG_ROOT.parent.resolve()
    try:
        return path.relative_to(workspace_root).as_posix()
    except ValueError:
        return path.name


def generate_all_artifacts(
    telemetry_path: Path = DEFAULT_TELEMETRY,
    discovery_path: Path | None = DEFAULT_DISCOVERY,
    validation_dir: Path | None = DEFAULT_VALIDATION,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    mode_a = reconstruct_from_telemetry(telemetry_path)
    mode_a["input_file"] = _display_path(telemetry_path)
    _write_json(output_dir / "graph_mode_a.json", mode_a)

    mode_b = None
    a_vs_b = None
    if discovery_path and discovery_path.exists():
        mode_b = reconstruct_combined(mode_a, discovery_path)
        mode_b["inputs"] = {
            "telemetry_file": _display_path(telemetry_path),
            "discovery_report_file": _display_path(discovery_path),
        }
        _write_json(output_dir / "graph_mode_b.json", mode_b)
        a_vs_b = compare_mode_a_vs_mode_b(mode_a, mode_b)
        _write_json(output_dir / "mode_a_vs_mode_b.json", a_vs_b)

    coverage = analyze_nine_layers(mode_a, mode_b)
    _write_json(output_dir / "nine_layer_coverage.json", coverage)

    gt = None
    if validation_dir and validation_dir.exists():
        target_b = mode_b if mode_b is not None else mode_a
        gt = evaluate_against_ground_truth(mode_a, target_b, validation_dir)
        gt["validation_source"] = _display_path(validation_dir)
        _write_json(output_dir / "ground_truth_comparison.json", gt)

    missing = build_missing_evidence_report(mode_a, mode_b, gt)
    _write_json(output_dir / "missing_evidence_report.json", missing)

    evidence = _extract_evidence_report(mode_a, mode_b)
    _write_json(output_dir / "evidence_report.json", evidence)

    md_text = _render_markdown_summary(mode_a, mode_b, a_vs_b, coverage, missing, gt)
    (output_dir / "summary_report.md").write_text(md_text, encoding="utf-8")

    return {
        "mode_a": mode_a,
        "mode_b": mode_b,
        "mode_a_vs_mode_b": a_vs_b,
        "nine_layer_coverage": coverage,
        "missing_evidence_report": missing,
        "ground_truth_comparison": gt,
        "output_dir": str(output_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate telemetry-based infrastructure reconstruction outputs")
    parser.add_argument("--telemetry", type=Path, default=DEFAULT_TELEMETRY)
    parser.add_argument("--discovery", type=Path, default=DEFAULT_DISCOVERY)
    parser.add_argument("--validation", type=Path, default=DEFAULT_VALIDATION)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--no-discovery", action="store_true")
    parser.add_argument("--no-ground-truth", action="store_true")
    args = parser.parse_args()

    bundle = generate_all_artifacts(
        telemetry_path=args.telemetry,
        discovery_path=None if args.no_discovery else args.discovery,
        validation_dir=None if args.no_ground_truth else args.validation,
        output_dir=args.output_dir,
    )
    print(json.dumps({
        "output_dir": bundle["output_dir"],
        "mode_a_summary": bundle["mode_a"]["summary"],
        "mode_b_summary": bundle["mode_b"]["summary"] if bundle["mode_b"] else None,
        "ground_truth_mode_a_entities": (bundle["ground_truth_comparison"] or {}).get("mode_a_telemetry_only", {}).get("entities"),
        "ground_truth_mode_b_entities": (bundle["ground_truth_comparison"] or {}).get("mode_b_combined_discovery_and_telemetry", {}).get("entities"),
    }, indent=2))


if __name__ == "__main__":
    main()
