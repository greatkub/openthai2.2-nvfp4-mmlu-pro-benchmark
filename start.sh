#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
mkdir -p logs checkpoints results reports
python3 maintenance.py check
# A completed execution is checked from its exact durable records. Report
# maintenance must not allocate GPU memory or schedule another inference run.
if python3 maintenance.py completed; then
  flock --nonblock checkpoints/run.lock \
    python3 generate_report.py --project "$PWD" --phase full
  echo 'Completed benchmark verified. Reports refreshed; no inference was scheduled.'
  exit 0
else
  completion_status=$?
  [[ "$completion_status" == 3 ]] || exit "$completion_status"
fi
session="openthai-mmlu-$(printf '%s' "$PWD" | sha256sum | cut -c1-10)"
if tmux has-session -t "$session" 2>/dev/null; then
  echo "Already running in tmux: $session"
  echo "Monitor: $PWD/status.sh"
  exit 0
fi
[[ -s data/prepared.jsonl ]] || { echo 'Run ./setup.sh first.' >&2; exit 1; }
# Resume interrupted calibration trials from their existing durable journals.
# Never normalize metadata while a manual/non-tmux benchmark owns run.lock.
python3 - <<'PY_RESUME'
import datetime,fcntl,json,os,pathlib,tempfile
root=pathlib.Path.cwd()
with (root/'checkpoints/run.lock').open('a') as lock:
 try:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:
  raise SystemExit('Another benchmark process holds the project lock; launcher left checkpoints unchanged.')
 path=root/'checkpoints/calibration.json'
 if path.exists():
  state=json.loads(path.read_text())
  if not state.get('selected_concurrency'):
   cfg=json.loads((root/'config.yaml').read_text())
   maximum=cfg['execution']['max_attempts']
   default_expected=cfg['dataset']['expected_categories']*cfg['execution']['calibration_per_category']
   kept,removed=[],[]
   for trial in state.get('trials',[]):
    incomplete=trial.get('interrupted') is True or trial.get('status')=='INCOMPLETE'
    if not incomplete or trial.get('stable') is True:
     kept.append(trial);continue
    expected=trial.get('expected_questions',default_expected)
    journal=root/'results'/('calibration-'+str(trial['requested_concurrency']))/'journal.jsonl'
    latest={}
    if journal.exists():
     raw=journal.read_bytes();lines=raw.splitlines(keepends=True)
     for index,line in enumerate(lines):
      try:
       record=json.loads(line);latest[record['question_id']]=record
      except (ValueError,UnicodeDecodeError):
       if index==len(lines)-1 and not line.endswith(b'\n'):
        break # phase_run owns durable torn-tail repair; do not mutate the journal.
       raise SystemExit('Corrupt calibration journal; refusing to normalize '+str(journal))
    unfinished=len(latest)<expected
    retryable=any(record.get('status')=='failed' and record.get('retryable') and record.get('attempts',0)<maximum for record in latest.values())
    exhausted_only=(len(latest)==expected and any(record.get('status')=='failed' for record in latest.values()) and not retryable)
    # Preserve exhausted/nonretryable final failures. Their questions must never
    # receive another attempt merely because the launcher was invoked again.
    if exhausted_only or (latest and not unfinished and not retryable and not trial.get('interrupted')):
     kept.append(trial)
    elif unfinished or retryable or trial.get('interrupted'):
     removed.append(trial)
    else:
     kept.append(trial)
   if removed:
    state['trials']=kept
    timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
    fd,temporary=tempfile.mkstemp(prefix='.calibration.resume.',suffix='.tmp',dir=path.parent)
    try:
     with os.fdopen(fd,'w') as stream:
      json.dump(state,stream,indent=2,ensure_ascii=False);stream.write('\n');stream.flush();os.fsync(stream.fileno())
     # Preserve the exact removed summaries in a separate audit journal; source
     # question journals, successful responses and failed-attempt budgets stay.
     with (root/'logs/resume_normalization.jsonl').open('a') as audit:
      audit.write(json.dumps({'timestamp':timestamp,'event':'resume_interrupted_calibration','removed_partial_trials':removed})+'\n')
      audit.flush();os.fsync(audit.fileno())
     os.replace(temporary,path)
    finally:
     if os.path.exists(temporary):os.unlink(temporary)
    print('Resuming interrupted calibration trials:', ', '.join(str(t['requested_concurrency']) for t in removed))
PY_RESUME
./engine.sh start
tmux new-session -d -s "$session" -c "$PWD" ./run_pipeline.sh
printf '%s\n' "$session" > checkpoints/tmux_session
echo "Persistent pipeline started in tmux: $session"
echo "Monitor: $PWD/status.sh"
echo "Log: tail -f '$PWD/logs/benchmark.log'"
