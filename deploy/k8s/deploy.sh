#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

WITH_OBS="${1:-false}"

echo "Building container images for local Kind/Minikube cluster..."
docker build -f deploy/docker/Dockerfile.python -t mini-monocle-python:latest .
docker build -f services/auth/Dockerfile -t mini-monocle-auth:latest .
docker build -f services/product/Dockerfile -t mini-monocle-product:latest .
docker build -f services/inventory/Dockerfile -t mini-monocle-inventory:latest .

if command -v kind >/dev/null 2>&1; then
  for img in mini-monocle-python:latest mini-monocle-auth:latest mini-monocle-product:latest mini-monocle-inventory:latest; do
    kind load docker-image "$img" || true
  done
fi

kubectl apply -f deploy/k8s/00-namespaces.yaml
kubectl apply -f deploy/k8s/01-config-secrets.yaml
kubectl apply -f deploy/k8s/02-data-statefulsets.yaml
kubectl apply -f deploy/k8s/03-apps-deployments.yaml
kubectl apply -f deploy/k8s/04-network-policies.yaml

if [[ "$WITH_OBS" == "--with-observability" ]]; then
  kubectl apply -f deploy/k8s/05-observability-optional.yaml
fi

echo "Kubernetes deployment applied. Gateway NodePort exposed on :30080."
