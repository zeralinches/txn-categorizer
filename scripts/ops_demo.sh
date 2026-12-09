#!/usr/bin/env bash
# Демонстрация эксплуатации на локальном сервисе: smoke → нормальный трафик → сдвиг данных (ALERT)
# → учебный откат v2→v1 со smoke-test → возврат на v2. Результаты — в artifacts/service и artifacts/monitoring.
#   bash scripts/ops_demo.sh
set -uo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
PORT=${PORT:-8000}
URL="http://localhost:$PORT"
mkdir -p artifacts/service artifacts/monitoring logs
rm -f logs/requests.jsonl

start() { $PY -m uvicorn app.main:app --port "$PORT" > /tmp/txncat_uvicorn.log 2>&1 & echo $! > /tmp/txncat.pid; }
stop()  { kill "$(cat /tmp/txncat.pid)" 2>/dev/null; sleep 1; }
quiet() { grep -vE "INFO|alembic|Warning|warn" || true; }

start
$PY scripts/smoke_test.py --url "$URL" --expect-version "$(cat models/releases/CURRENT)" | tee artifacts/service/smoke_local.log
curl -s "$URL/version" | $PY -m json.tool > artifacts/service/version_current.json

$PY scripts/simulate_traffic.py --url "$URL" --profile normal --n 80 --seed 1
$PY scripts/monitor.py --log logs/requests.jsonl --out artifacts/monitoring/summary_normal.json > /dev/null
echo "monitor normal: exit=$?"
$PY scripts/simulate_traffic.py --url "$URL" --profile drift --n 80 --seed 2
$PY scripts/monitor.py --log logs/requests.jsonl --last 80 --out artifacts/monitoring/summary_drift.json > /dev/null
echo "monitor drift (последние 80): exit=$? (1 = ALERT)"
head -12 logs/requests.jsonl > artifacts/service/request_log_sample.jsonl

{
  echo "### Откат на предыдущую версию"
  $PY -m pipeline.rollback 2>&1 | quiet
  stop; start
  $PY scripts/smoke_test.py --url "$URL" --expect-version "$(cat models/releases/CURRENT)"
  echo
  echo "### Возврат на v2"
  $PY -m pipeline.rollback --to v2 2>&1 | quiet
  stop; start
  $PY scripts/smoke_test.py --url "$URL" --expect-version v2
} 2>&1 | tee artifacts/service/rollback_drill_local.log
stop
