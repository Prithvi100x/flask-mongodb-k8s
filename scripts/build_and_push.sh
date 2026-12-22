#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
image="${1:?Supply your Docker Hub username}/flask-mongo-app:${2:-1.0.0}"
docker buildx inspect flask-mongo-builder >/dev/null 2>&1 ||
  docker buildx create --name flask-mongo-builder >/dev/null
docker buildx build --builder flask-mongo-builder --platform linux/amd64,linux/arm64 \
  --tag "$image" --push ./app
echo "Pushed $image. Deploy with IMAGE=$image bash scripts/deploy.sh"
