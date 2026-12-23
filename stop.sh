#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
python3 - <<'PY'
import json,os,pathlib,signal
root=pathlib.Path.cwd()
p=root/'checkpoints/process.json'
if not p.exists():
 print('No benchmark process recorded.')
else:
 state=json.loads(p.read_text());pid=state['pid']
 try:
  cmd=pathlib.Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ')
  cwd=pathlib.Path(f'/proc/{pid}/cwd').resolve()
  if cwd!=root or b'benchmark.py' not in cmd or 'finished_at' in state:
   print('Recorded benchmark process is no longer active.')
  else:
   os.kill(pid,signal.SIGTERM)
   print('Graceful stop requested. In-flight requests are saved before exit.')
 except (ProcessLookupError,FileNotFoundError):
  print('Benchmark process has already exited.')
PY
if [[ "${1:-}" == --engine ]]; then
  ./engine.sh stop
fi
