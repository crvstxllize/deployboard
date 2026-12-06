#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export TASK_MANAGER_PORT=5001
export GIT_SHA="${GIT_SHA:-$(git rev-parse HEAD)}"
base=http://127.0.0.1:5001
build_log=$(mktemp)
compose=(docker compose -p deployboard-demo -f compose.yaml -f monitoring/compose.yaml)

stage() { printf '\n[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }

probe() {
  curl -fsSG --data-urlencode 'query=probe_success{job="deployboard-health"}' \
    http://127.0.0.1:9091/api/v1/query |
    EXPECTED="$1" python3 -c '
import json, os, sys
samples = json.load(sys.stdin)["data"]["result"]
expected = os.environ["EXPECTED"]
if len(samples) != 1 or samples[0]["value"][1] != expected:
    sys.exit(1)
print("probe_success =", expected)'
}
wait_for_probe() {
  for _ in {1..15}; do
    if probe "$1"; then return; fi
    sleep 2
  done
  echo "Ожидалось probe_success=$1" >&2
  return 1
}

run_demo() {
  local container mount binding
  container=$("${compose[@]}" ps -q web)
  mount=$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' "$container")
  binding=$("${compose[@]}" port web 5000)
  [[ "$mount" = deployboard-demo_sqlite-data && "$binding" = 127.0.0.1:5001 ]]
  trap 'rm -f "$build_log"' EXIT

  stage "Доступность тестового DeployBoard до остановки"
  curl -fsS "$base/health"
  wait_for_probe 1
  stage "Остановка deployboard-demo/web на 25 секунд"
  trap '"${compose[@]}" start web >/dev/null; rm -f "$build_log"' EXIT
  "${compose[@]}" stop web
  if curl -fsS --max-time 3 "$base/health"; then
    echo "Тестовый порт остался доступным" >&2
    return 1
  fi
  wait_for_probe 0
  sleep 25
  stage "Восстановление тестового web"
  "${compose[@]}" start web
  trap 'rm -f "$build_log"' EXIT
  wait_for_probe 1
  curl -fsS "$base/health"

  stage "Тестовая сборка: намеренно некорректный GIT_SHA"
  if GIT_SHA=invalid "${compose[@]}" build web >"$build_log" 2>&1; then
    cat "$build_log"
    echo "Ожидалась ошибка сборки" >&2
    return 1
  fi
  cat "$build_log"
  if ! grep -Fq 'Build requires APP_VERSION and the full Git SHA' "$build_log"; then
    echo "Сборка упала по другой причине" >&2
    return 1
  fi
  [[ "$container" = "$("${compose[@]}" ps -q web)" ]]
  curl -fsS "$base/health"

  stage "Повторная сборка и развёртывание с корректным SHA $GIT_SHA"
  "${compose[@]}" build web
  "${compose[@]}" up -d --no-deps --no-build --force-recreate --wait web
  [[ "$container" != "$("${compose[@]}" ps -q web)" ]]
  curl -fsS "$base/health"
  curl -fsS "$base/version" | EXPECTED="$GIT_SHA" python3 -c '
import json, os, sys
version = json.load(sys.stdin)
assert version["git_sha"] == os.environ["EXPECTED"], version
print(version)'
  wait_for_probe 1
  stage "Тестовая сборка и развёртывание восстановлены"
}

mkdir -p instance
run_demo 2>&1 | tee instance/demo-deployment.log
