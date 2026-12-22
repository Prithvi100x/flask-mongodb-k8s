#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.tools:$PATH:$HOME/.docker/bin"
kubectl --context flask-assignment -n flask-mongo get deployment flask-app
exec python3 -u scripts/verify.py
