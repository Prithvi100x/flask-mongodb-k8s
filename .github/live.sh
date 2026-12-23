#!/usr/bin/env bash
set -euo pipefail
mkdir -p runs/latest
kubectl config use-context flask-assignment
openbox > /tmp/openbox.log 2>&1 &
capture() {
  xterm -T "Minikube  |  $1 load  |  GitHub Actions $GITHUB_RUN_ID" -geometry 130x32+8+8 \
    -fa 'DejaVu Sans Mono' -fs 12 -bg '#141a21' -fg '#f6f8fa' -e bash .github/terminal.sh "$1"
  test -s "runs/latest/$1.png"
  cat "runs/latest/terminal-$1.txt"
}

# Wait for metrics-server to publish CPU for both replicas.
for attempt in {1..60}; do
  if kubectl -n flask-mongo get hpa flask-app -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}' | grep -Eq '^[0-9]+$'; then
    break
  fi
  sleep 5
done
capture before
bash scripts/collect_results.sh | tee runs/latest/verify.log &
test_pid=$!
while kill -0 "$test_pid" 2>/dev/null; do
  if grep -Eq ',Running,[0-9]+,5,5$' runs/latest/verify.log; then
    capture during
    break
  fi
  sleep 3
done
wait "$test_pid"
grep -q "All live checks passed" runs/latest/live.md
capture after
test -s runs/latest/during.png
