#!/usr/bin/env bash
set -euo pipefail

kubectl delete namespace minimonocle-edge minimonocle-apps minimonocle-data minimonocle-observability --ignore-not-found
