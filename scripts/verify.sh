#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "=== Mini-Datadog Environment Verification (Linux / WSL2) ==="
echo "Kernel       : $(uname -a)"
echo "Project Root : $PROJECT_ROOT"

for tool in go python3 git curl docker kubectl; do
  if command -v "$tool" >/dev/null 2>&1; then
    case "$tool" in
      go)      ver="$(go version)" ;;
      python3) ver="$(python3 --version)" ;;
      git)     ver="$(git --version)" ;;
      curl)    ver="$(curl --version | head -n 1)" ;;
      docker)  ver="$(docker --version 2>/dev/null || echo 'installed')" ;;
      kubectl) ver="$(kubectl version --client --short 2>/dev/null || kubectl version --client 2>/dev/null | head -n 1)" ;;
    esac
    echo "[OK]      $tool -> $ver"
  else
    echo "[MISSING] $tool"
  fi
done

echo ""
echo "=== Project Isolation Checks ==="
echo "go.mod exists      : $([[ -f "$PROJECT_ROOT/go.mod" ]] && echo true || echo false)"
echo ".cache/go-build    : $([[ -d "$PROJECT_ROOT/.cache/go-build" ]] && echo true || echo false)"
echo ".deps/go-mod       : $([[ -d "$PROJECT_ROOT/.deps/go-mod" ]] && echo true || echo false)"
echo "GOCACHE            : ${GOCACHE:-<unset>}"
echo "GOMODCACHE         : ${GOMODCACHE:-<unset>}"
