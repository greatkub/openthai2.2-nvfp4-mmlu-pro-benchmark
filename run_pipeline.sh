#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
exec >> logs/benchmark.log 2>&1
echo "[$(date -Is)] Persistent benchmark supervisor started"
if ! ./engine.sh wait; then
  python3 - <<'PY'
import benchmark
benchmark.atomic_json(benchmark.ROOT/'checkpoints/progress.json', {'timestamp':benchmark.now(),'status':'INCOMPLETE','phase':'engine startup','error':'engine readiness failed; inspect engine log'})
PY
  exit 1
fi
python3 benchmark.py pipeline
result=$?
python3 generate_report.py --project "$PWD"
echo "[$(date -Is)] Pipeline exited status $result"
exit "$result"
