#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
open -a Docker
until docker info >/dev/null 2>&1; do sleep 2; done
docker start devops-task-manager-web-1 >/dev/null
until curl -fsS http://127.0.0.1:5000/version >/dev/null; do sleep 1; done
if ! curl -fsS http://127.0.0.1:8000/api/state >/dev/null 2>&1; then
  mkdir -p instance/deployment
  nohup python3 -B -m panel >>instance/deployment/server.log 2>&1 </dev/null &
  curl --retry 15 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:8000/api/state >/dev/null
fi
open http://127.0.0.1:5000/ http://127.0.0.1:8000/
