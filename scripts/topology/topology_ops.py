#!/usr/bin/env python3
"""Controlled topology change runner for Mini-Monocle discovery testing.

Supports Mode A (native), Mode B (compose), and Mode C (k8s) with --dry-run
for reproducible evaluation of Mini-Datadog's dynamic topology detection.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
PID_DIR = ROOT_DIR / ".pids"
LOG_DIR = ROOT_DIR / "logs"


def run_cmd(cmd: list[str], dry_run: bool = False, extra_env: dict | None = None) -> int:
    printable = " ".join(cmd)
    print(f"[topology] {'DRY-RUN: ' if dry_run else 'EXEC: '}{printable}")
    if dry_run:
        return 0
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(cmd, cwd=str(ROOT_DIR), env=env, check=False)
    return proc.returncode


def spawn_native(name: str, cmd: list[str], dry_run: bool = False, extra_env: dict | None = None) -> int:
    printable = " ".join(cmd)
    print(f"[topology] {'DRY-RUN: ' if dry_run else 'SPAWN: '}{name} -> {printable}")
    if dry_run:
        return 0
    PID_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    log_handle = open(LOG_DIR / f"{name}.log", "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=str(ROOT_DIR), env=env, stdout=log_handle, stderr=subprocess.STDOUT)
    (PID_DIR / f"{name}.pid").write_text(str(proc.pid), encoding="utf-8")
    print(f"[topology] Started {name} with PID {proc.pid}")
    return 0


def stop_native(name: str, dry_run: bool = False) -> int:
    pid_file = PID_DIR / f"{name}.pid"
    print(f"[topology] {'DRY-RUN: ' if dry_run else 'STOP: '}{name} (pidfile={pid_file})")
    if dry_run:
        return 0
    if not pid_file.exists():
        print(f"[topology] No PID file found for {name}")
        return 1
    pid = int(pid_file.read_text(encoding="utf-8").strip())
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], check=False)
    else:
        os.kill(pid, 15)
    pid_file.unlink(missing_ok=True)
    return 0


def handle_action(args: argparse.Namespace) -> int:
    py = sys.executable
    mode = args.mode
    action = args.action
    dry = args.dry_run

    if action == "start-service":
        svc = args.service or "external-mock-api"
        if mode == "compose":
            return run_cmd(["docker", "compose", "up", "-d", svc], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "scale", f"deployment/{svc}", "-n", "minimonocle-apps", "--replicas=1"], dry)
        return spawn_native(svc, [py, "-m", "uvicorn", "services.external_mock:app", "--host", "0.0.0.0", "--port", str(args.port or 8099)], dry)

    if action == "stop-service":
        svc = args.service or "analytics-service"
        if mode == "compose":
            return run_cmd(["docker", "compose", "stop", svc], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "scale", f"deployment/{svc}", "-n", "minimonocle-apps", "--replicas=0"], dry)
        return stop_native(svc, dry)

    if action == "restart-container":
        svc = args.service or "payment-service"
        if mode == "compose":
            return run_cmd(["docker", "compose", "restart", svc], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "rollout", "restart", f"deployment/{svc}", "-n", "minimonocle-apps"], dry)
        stop_native(svc, dry)
        return spawn_native(svc, [py, "-m", "uvicorn", "services.payment:app", "--host", "0.0.0.0", "--port", str(args.port or 8001)], dry)

    if action == "scale-service":
        svc = args.service or "product-service"
        replicas = args.replicas or 3
        if mode == "compose":
            return run_cmd(["docker", "compose", "up", "-d", "--no-recreate", "--scale", f"{svc}={replicas}", svc], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "scale", f"deployment/{svc}", "-n", "minimonocle-apps", f"--replicas={replicas}"], dry)
        return spawn_native(f"{svc}-extra", [py, "-m", "uvicorn", "services.recommendation:app", "--host", "0.0.0.0", "--port", str(args.port or 8012)], dry)

    if action == "introduce-database":
        db_name = args.service or "minimonocle-redis-secondary"
        port = args.port or 6380
        if mode == "k8s":
            return run_cmd(["kubectl", "run", db_name, "-n", "minimonocle-data", "--image=redis:7-alpine", "--port=6379"], dry)
        return run_cmd(["docker", "run", "-d", "--name", db_name, "-p", f"{port}:6379", "redis:7-alpine"], dry)

    if action == "replace-instance":
        svc = args.service or "recommendation-service"
        if mode == "compose":
            return run_cmd(["docker", "compose", "up", "-d", "--force-recreate", "--no-deps", svc], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "rollout", "restart", f"deployment/{svc}", "-n", "minimonocle-apps"], dry)
        stop_native(svc, dry)
        return spawn_native(svc, [py, "-m", "uvicorn", "services.recommendation:app", "--host", "0.0.0.0", "--port", str(args.port or 8002)], dry)

    if action == "change-endpoint":
        svc = args.service or "recommendation-service"
        new_port = args.port or 8012
        if mode == "compose":
            return run_cmd(["docker", "run", "-d", "--name", f"{svc}-port-{new_port}", "-p", f"{new_port}:{new_port}",
                            "--network", "mini-monocle-full_app_net", "mini-monocle-full-recommendation-service",
                            "python", "-m", "uvicorn", "services.recommendation:app", "--host", "0.0.0.0", "--port", str(new_port)], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "patch", "service", svc, "-n", "minimonocle-apps", "--type=json",
                            f'-p=[{{"op":"replace","path":"/spec/ports/0/port","value":{new_port}}}]'], dry)
        stop_native(svc, dry)
        return spawn_native(f"{svc}-p{new_port}", [py, "-m", "uvicorn", "services.recommendation:app", "--host", "0.0.0.0", "--port", str(new_port)], dry)

    if action == "add-worker":
        worker_name = args.service or "background-worker-2"
        port = args.port or 8018
        if mode == "compose":
            return run_cmd(["docker", "compose", "up", "-d", "--scale", "background-worker=2", "background-worker"], dry)
        if mode == "k8s":
            return run_cmd(["kubectl", "scale", "deployment/background-worker", "-n", "minimonocle-apps", "--replicas=2"], dry)
        return spawn_native(worker_name, [py, "-m", "services.worker.scheduler"], dry, extra_env={"WORKER_PORT": str(port)})

    raise ValueError(f"Unsupported action: {action}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mini-Monocle dynamic topology change controller")
    parser.add_argument(
        "action",
        choices=[
            "start-service",
            "stop-service",
            "restart-container",
            "scale-service",
            "introduce-database",
            "replace-instance",
            "change-endpoint",
            "add-worker",
        ],
    )
    parser.add_argument("--mode", choices=["native", "compose", "k8s"], default="compose")
    parser.add_argument("--service", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--replicas", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser


if __name__ == "__main__":
    cli_args = build_parser().parse_args()
    raise SystemExit(handle_action(cli_args))
