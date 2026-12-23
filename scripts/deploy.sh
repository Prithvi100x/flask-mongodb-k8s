#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.tools:$PATH:$HOME/.docker/bin"
profile=flask-assignment
k() { kubectl --context "$profile" -n flask-mongo "$@"; }
render_flask() {
  # Unlike set image, patch also emits YAML when the requested tag is unchanged.
  local image=${1:?Provide a Flask image}
  [[ "$image" =~ ^[a-zA-Z0-9._/@:-]+$ ]] || { echo "Invalid image reference" >&2; return 1; }
  kubectl patch --local -f k8s/07-flask-deployment.yaml -o yaml \
    -p "spec: {template: {spec: {containers: [{name: flask-app, image: '$image'}]}}}"
}

if [[ "${1:-}" == --render ]]; then
  render_flask "${2:-}"
  exit
fi

for tool in python3 kubectl docker minikube; do
  command -v "$tool" >/dev/null || { echo "Missing $tool. See README.md." >&2; exit 1; }
done
docker info >/dev/null
minikube start -p "$profile" --keep-context --driver=docker --container-runtime=docker \
  --cpus="${CPUS:-4}" --memory="${MEMORY:-3g}"
minikube -p "$profile" addons enable metrics-server
if [[ -z "${IMAGE:-}" ]]; then
  IMAGE="flask-mongo-app:local-$(date +%s)"
  minikube -p "$profile" image build -t "$IMAGE" ./app
fi
kubectl --context "$profile" apply -f k8s/00-namespace.yaml
existing=$(k get secret mongo-secret --ignore-not-found -o name)
if [[ -z "$existing" ]]; then
  python3 - <<'PY' | k create -f -
import secrets
from pathlib import Path
template = Path("k8s/01-secret.yaml.in").read_text()
print(template.replace("__ROOT_PASSWORD__", secrets.token_hex(24))
              .replace("__APP_PASSWORD__", secrets.token_hex(24)))
PY
fi
for resource in k8s/0[2-6]-*.yaml; do k apply -f "$resource"; done
k rollout status statefulset/mongo --timeout=600s
render_flask "$IMAGE" | k apply -f -
k apply -f k8s/08-flask-service.yaml
k apply -f k8s/09-flask-hpa.yaml
k rollout status deployment/flask-app --timeout=600s
k get pods,svc,pvc,hpa
