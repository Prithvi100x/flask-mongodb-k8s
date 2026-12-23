#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$PWD/.tools:$PATH:$HOME/.docker/bin"
for tool in python3 docker kubectl; do
  command -v "$tool" >/dev/null || { echo "Missing $tool. See README.md." >&2; exit 1; }
done
if ! docker info >/dev/null 2>&1 && [[ $(uname -s) == Darwin ]]; then
  echo "Starting Docker Desktop. Complete any first-run setup in the app."
  open -a Docker
  for i in {1..60}; do docker info >/dev/null 2>&1 && break; sleep 3; done
fi
docker info >/dev/null || { echo "Start Docker and run again." >&2; exit 1; }
if ! command -v minikube >/dev/null; then
  # Pinned binary and checksums from github.com/kubernetes/minikube/releases/tag/v1.38.1
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) platform=darwin-arm64; sha=f9b0c70bb7daf38c683c0b6e46dc1b612600247ae826bf74576807746a919ee8 ;;
    Darwin-x86_64) platform=darwin-amd64; sha=db11dffba835609988e4e98c3a91a38653ce66ddfa8ea3aaea92d87c54a0a348 ;;
    Linux-x86_64) platform=linux-amd64; sha=099477eaf248bcb5bcea8ce78a2898e93ac01461c35189da1848c3de82ecd22e ;;
    Linux-aarch64) platform=linux-arm64; sha=a0b8a1ebfc8c07a247271d8df98ac0ddd7c8c855b601d402463e2e50c08c6bab ;;
    *) echo "Install Minikube for this platform first." >&2; exit 1 ;;
  esac
  echo "Downloading Minikube v1.38.1 to .tools/ for this project."
  mkdir -p .tools
  curl -fL --retry 2 "https://github.com/kubernetes/minikube/releases/download/v1.38.1/minikube-$platform" -o .tools/minikube.part
  python3 - "$sha" <<'PY'
import hashlib, pathlib, sys
binary = pathlib.Path(".tools/minikube.part")
if hashlib.sha256(binary.read_bytes()).hexdigest() != sys.argv[1]:
    sys.exit("Minikube checksum mismatch. Stopping.")
binary.chmod(0o755)
binary.replace(".tools/minikube")
PY
fi
mkdir -p runs/latest
python3 -m unittest discover -s tests -v 2>&1 | tee runs/latest/offline.txt
bash scripts/deploy.sh 2>&1 | tee runs/latest/deploy.log
bash scripts/collect_results.sh 2>&1 | tee runs/latest/verify.log
python3 scripts/package.py --include-run
