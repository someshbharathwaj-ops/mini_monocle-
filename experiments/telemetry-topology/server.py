#!/usr/bin/env python3
"""Lightweight local web server for the Sofyengine Telemetry Topology Explorer."""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from exporter import (
    DEFAULT_DISCOVERY,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TELEMETRY,
    DEFAULT_VALIDATION,
    generate_all_artifacts,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class TopologyAppState:
    def __init__(
        self,
        telemetry_path: Path,
        discovery_path: Path | None,
        validation_dir: Path | None,
        output_dir: Path,
    ) -> None:
        self.telemetry_path = telemetry_path
        self.discovery_path = discovery_path
        self.validation_dir = validation_dir
        self.output_dir = output_dir
        self.bundle: dict[str, Any] = {}
        self.reload()

    def reload(self) -> dict[str, Any]:
        self.bundle = generate_all_artifacts(
            telemetry_path=self.telemetry_path,
            discovery_path=self.discovery_path,
            validation_dir=self.validation_dir,
            output_dir=self.output_dir,
        )
        return self.bundle


def create_handler(state: TopologyAppState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_html(self, path: Path) -> None:
            if not path.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "Missing static asset")
                return
            body = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            route = parsed.path

            if route in ("/", "/index.html"):
                self._send_html(STATIC_DIR / "index.html")
                return
            if route == "/health":
                self._send_json({"status": "healthy", "telemetry": str(state.telemetry_path)})
                return
            if route == "/api/bundle":
                self._send_json(state.bundle)
                return
            if route == "/api/mode-a":
                self._send_json(state.bundle.get("mode_a"))
                return
            if route == "/api/mode-b":
                self._send_json(state.bundle.get("mode_b") or {"error": "discovery-report.json not available"})
                return
            if route == "/api/mode-c":
                self._send_json(state.bundle.get("ground_truth_comparison") or {"error": "validation dir not available"})
                return
            if route == "/api/coverage":
                self._send_json(state.bundle.get("nine_layer_coverage"))
                return
            if route == "/api/missing-evidence":
                self._send_json(state.bundle.get("missing_evidence_report"))
                return
            if route == "/api/compare":
                self._send_json(state.bundle.get("mode_a_vs_mode_b") or {})
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Unknown route")

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/reload":
                state.reload()
                self._send_json({"reloaded": True, "mode_a_summary": state.bundle["mode_a"]["summary"]})
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown route")

    return Handler


def build_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    telemetry_path: Path = DEFAULT_TELEMETRY,
    discovery_path: Path | None = DEFAULT_DISCOVERY,
    validation_dir: Path | None = DEFAULT_VALIDATION,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> ThreadingHTTPServer:
    state = TopologyAppState(telemetry_path, discovery_path, validation_dir, output_dir)
    return ThreadingHTTPServer((host, port), create_handler(state))


def main() -> None:
    parser = argparse.ArgumentParser(description="Sofyengine Telemetry Topology Explorer server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--telemetry", type=Path, default=DEFAULT_TELEMETRY)
    parser.add_argument("--discovery", type=Path, default=DEFAULT_DISCOVERY)
    parser.add_argument("--validation", type=Path, default=DEFAULT_VALIDATION)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    srv = build_server(
        host=args.host,
        port=args.port,
        telemetry_path=args.telemetry,
        discovery_path=args.discovery,
        validation_dir=args.validation,
        output_dir=args.output_dir,
    )
    print(f"Sofyengine Telemetry Topology Explorer running at http://{args.host}:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
