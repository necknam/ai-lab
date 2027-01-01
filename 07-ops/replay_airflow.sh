#!/usr/bin/env bash
# 실제 Airflow 스케줄러로 과거 날짜를 하루씩 돌린다.  ./replay_airflow.sh 2026-01-01 2026-01-31
# 미리 OPS_HOME에 `python prepare_replay.py <첫날> <마지막 날>`로 자료를 놓아 둔다.
set -euo pipefail
cd "$(dirname "$0")"
: "${OPS_HOME:?자료 폴더를 정해 주세요}"
export AIRFLOW_HOME="$OPS_HOME/airflow" AIRFLOW__CORE__DAGS_FOLDER="$PWD/dags" AIRFLOW__CORE__LOAD_EXAMPLES=false
export AIRFLOW__API__PORT="${PORT:-8089}" AIRFLOW__CORE__EXECUTION_API_SERVER_URL="http://localhost:${PORT:-8089}/execution/"
export MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=true PYTHONDONTWRITEBYTECODE=1
export BIKE_REPLAY="$1,$2"
mkdir -p "$AIRFLOW_HOME"
curl -s "localhost:${PORT:-8089}" > /dev/null && { echo "포트 ${PORT:-8089}을 다른 프로그램이 쓰고 있습니다"; exit 1; }
setsid airflow standalone > "$OPS_HOME/airflow.log" 2>&1 &
server=$!
trap 'kill -- -$server; wait $server 2>/dev/null || true' EXIT  # 딸린 프로그램까지 묶음째 끈다
until airflow dags list 2>/dev/null | grep -q bike_daily && curl -sf "localhost:${PORT:-8089}/api/v2/monitor/health" > /dev/null; do sleep 2; done
airflow dags unpause bike_daily > /dev/null
days=$(( ($(date -d "$2" +%s) - $(date -d "$1" +%s)) / 86400 + 1 ))
while :; do
  airflow dags list-runs bike_daily -o json 2>/dev/null > "$OPS_HOME/runs.json"
  read -r ok bad < <(python -c "
import json, sys
s = [r['state'] for r in json.load(open(sys.argv[1]))]
print(s.count('success'), s.count('failed'))" "$OPS_HOME/runs.json")
  echo "성공 $ok / $days, 실패 $bad"
  [ "$bad" -gt 0 ] && exit 1
  [ "$ok" -ge "$days" ] && break
  sleep 10
done
