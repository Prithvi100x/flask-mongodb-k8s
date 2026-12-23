#!/usr/bin/env bash
# Run these commands in a real xterm on the CI runner's private X display.
set -euo pipefail
phase=$1
export PS4='+ '
{
  set -x
  date -u
  kubectl config current-context
  kubectl -n flask-mongo get deployments -o wide
  kubectl -n flask-mongo get hpa
  kubectl -n flask-mongo get pods
  kubectl -n flask-mongo top pods -l app=flask-app
  set +x
  if [[ "$phase" == after ]]; then
    set -x
    kubectl -n flask-mongo describe hpa flask-app | grep SuccessfulRescale
    set +x
  else
    set -x
    kubectl -n flask-mongo get pvc
    set +x
  fi
} 2>&1 | tee "runs/latest/terminal-$phase.txt"
sleep 1
import -window root "runs/latest/$phase.png"
