#!/usr/bin/env bash
# Project-local activation script for Mini-Datadog (Bash / WSL2 Ubuntu)
# Usage: source scripts/activate.sh

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  echo "Please source this script instead of executing it: source scripts/activate.sh"
  exit 1
fi

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

export GOCACHE="$PROJECT_ROOT/.cache/go-build"
export GOMODCACHE="$PROJECT_ROOT/.deps/go-mod"

mkdir -p "$GOCACHE" "$GOMODCACHE"

if [[ -f "$PROJECT_ROOT/.venv/bin/activate" ]]; then
  # Linux-created venv
  # shellcheck disable=SC1091
  source "$PROJECT_ROOT/.venv/bin/activate"
fi

echo "[mini-datadog] Session environment configured:"
echo "  PROJECT_ROOT = $PROJECT_ROOT"
echo "  GOCACHE      = $GOCACHE"
echo "  GOMODCACHE   = $GOMODCACHE"
if command -v go >/dev/null 2>&1; then
  echo "  Go           = $(go version)"
else
  echo "  Go           = NOT FOUND in Linux/WSL PATH"
fi
