#!/usr/bin/env bash
set -euo pipefail
out=runs/latest
mkdir -p "$out"
kubectl config use-context flask-assignment
kubectl config set-context --current --namespace=flask-mongo

# Use one display and one terminal for the entire run.
openbox > /tmp/openbox.log 2>&1 &
sleep 2
ffmpeg -nostdin -loglevel error -f x11grab -framerate 1 -video_size 1500x840 \
  -i "$DISPLAY" -c:v libx264 -threads 1 -preset veryfast -crf 12 -g 20 \
  -pix_fmt yuv420p -movflags +faststart "$out/minikube.mp4" &
recorder=$!
stop_recording() {
  kill -INT "$recorder" 2>/dev/null || true
  wait "$recorder" || true
}
trap stop_recording EXIT

xfce4-terminal --disable-server --maximize --font='DejaVu Sans Mono 12' \
  -x tmux new-session -s minikube \
  "watch -n 3 'kubectl get deploy -o wide; kubectl get hpa,po,pvc; kubectl top pods'" &
terminal=$!

# Save the display and its matching terminal text. Retry if watch refreshed mid-capture.
capture() {
  local phase=$1 count=$2 pane
  for attempt in {1..90}; do
    kill -0 "$terminal"
    kill -0 "$recorder"
    pane=$(tmux capture-pane -p -t minikube 2>/dev/null || true)
    if grep -Eq "^flask-app +$count/$count " <<<"$pane" &&
       grep -Eq "cpu: +[0-9]+%/70% +2 +5 +$count " <<<"$pane" &&
       [[ $(grep -Ec '^pod/flask-app-.*1/1 +Running' <<<"$pane") == "$count" ]] &&
       [[ $(grep -Ec '^flask-app-.* +[0-9]+m +[0-9]+Mi' <<<"$pane") == "$count" ]]; then
      sleep 0.4
      import -window root "$out/$phase.png"
      if [[ "$pane" == "$(tmux capture-pane -p -t minikube)" ]]; then
        date -u
        printf '%s\n' "$pane" | tee "$out/terminal-$phase.txt"
        sha256sum "$out/$phase.png"
        return
      fi
    fi
    sleep 3
  done
  printf '%s\n' "$pane"
  echo "Timed out waiting for a complete $phase capture" >&2
  return 1
}

capture before 2
bash scripts/collect_results.sh | tee "$out/verify.log" &
test_pid=$!
while kill -0 "$test_pid" 2>/dev/null; do
  if grep -Eq ',Running,[0-9]+,5,5$' "$out/verify.log"; then
    capture during 5
    break
  fi
  sleep 3
done
wait "$test_pid"
grep -q "All live checks passed" "$out/live.md"
test -s "$out/during.png"
capture after 2
sleep 5
stop_recording
trap - EXIT
ffprobe -v error -show_entries format=duration,size "$out/minikube.mp4"
sha256sum "$out/minikube.mp4"
