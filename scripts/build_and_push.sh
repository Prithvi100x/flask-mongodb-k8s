#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
user=${1:?Supply your Docker Hub username}
tag=${2:?Supply a new version tag}
[[ "$user" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "Invalid Docker Hub username" >&2; exit 1; }
image="$user/flask-mongo-app:$tag"

docker buildx inspect flask-mongo-builder >/dev/null 2>&1 ||
  docker buildx create --name flask-mongo-builder --driver docker-container >/dev/null
docker buildx build --builder flask-mongo-builder --platform linux/amd64,linux/arm64 \
  --tag "$image" --push ./app
docker buildx imagetools inspect "$image"
