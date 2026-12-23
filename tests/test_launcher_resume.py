"""SYNTHETIC launcher metadata tests: temporary files and stub tmux/engine.

No Docker, inference, actual tmux sessions or benchmark result files are used.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]


class SyntheticLauncherResume(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='mmlu-launcher-synthetic-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for name in ('checkpoints', 'results', 'logs', 'data', 'reports', 'bin'):
            (self.root/name).mkdir()
        for name in ('start.sh', 'resume.sh', 'maintenance.py'):
            shutil.copyfile(PROJECT/name, self.root/name)
            (self.root/name).chmod(0o755)
        (self.root/'data/prepared.jsonl').write_text('SYNTHETIC PREPARED MARKER ONLY\n')
        configuration = json.loads((PROJECT/'config.yaml').read_text())
        configuration['execution'].update(max_attempts=3, calibration_per_category=4)
        configuration['dataset']['expected_categories'] = 14
        self.write_json('config.yaml', configuration)
        (self.root/'bin/tmux').write_text('''#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == has-session ]]; then
  [[ "${BENCHMARK_TEST_TMUX_ACTIVE:-0}" == 1 ]]
elif [[ "$1" == new-session ]]; then
  touch tmux_launched
else
  exit 19
fi
''')
        (self.root/'bin/tmux').chmod(0o755)
        (self.root/'engine.sh').write_text('#!/usr/bin/env bash\nset -eu\ntouch engine_called\n')
        (self.root/'engine.sh').chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.root/'bin')+os.pathsep+os.environ['PATH'])

    def write_json(self, name, data):
        (self.root/name).write_text(json.dumps(data, sort_keys=True, indent=2)+'\n')

    def journal(self, concurrency, count, failure=None):
        path = self.root/'results'/f'calibration-{concurrency}'/'journal.jsonl'
        path.parent.mkdir()
        rows = [{'question_id': i, 'status': 'ok', 'attempts': 1} for i in range(count)]
        if failure:
            rows[-1].update(failure)
        path.write_text(''.join(json.dumps(row)+'\n' for row in rows))
        return path

    def launch(self, name='start.sh', active=False):
        env = dict(self.env, BENCHMARK_TEST_TMUX_ACTIVE='1' if active else '0')
        return subprocess.run(['bash', str(self.root/name)], cwd=self.root, env=env,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)

    def test_only_partial_resumable_trials_requeued_and_journals_preserved(self):
        trials = [
            {'requested_concurrency': 1, 'stable': True, 'status': 'COMPLETE'},
            {'requested_concurrency': 4, 'stable': False, 'status': 'INCOMPLETE', 'interrupted': True, 'expected_questions': 56},
            {'requested_concurrency': 8, 'stable': False, 'status': 'COMPLETE', 'infrastructure_failed_attempts': 2},
            {'requested_concurrency': 12, 'stable': False, 'status': 'INCOMPLETE', 'expected_questions': 56},
            {'requested_concurrency': 16, 'stable': False, 'status': 'INCOMPLETE', 'expected_questions': 56},
            {'requested_concurrency': 32, 'stable': False, 'skipped': 'synthetic low available memory'},
        ]
        self.write_json('checkpoints/calibration.json', {'fingerprint': 'synthetic', 'trials': trials})
        partial = self.journal(4, 20)
        exhausted = self.journal(12, 56, {'status': 'failed', 'attempts': 3, 'retryable': True})
        retryable = self.journal(16, 56, {'status': 'failed', 'attempts': 2, 'retryable': True})
        original = {path: path.read_bytes() for path in (partial, exhausted, retryable)}
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads((self.root/'checkpoints/calibration.json').read_text())
        self.assertEqual([t['requested_concurrency'] for t in state['trials']], [1, 8, 12, 32])
        for path, before in original.items():
            self.assertEqual(path.read_bytes(), before)
        audit = [json.loads(line) for line in (self.root/'logs/resume_normalization.jsonl').read_text().splitlines()]
        self.assertEqual([t['requested_concurrency'] for t in audit[0]['removed_partial_trials']], [4, 16])
        self.assertTrue((self.root/'engine_called').exists())
        self.assertTrue((self.root/'tmux_launched').exists())

    def test_selected_concurrency_leaves_calibration_exactly_unchanged(self):
        self.write_json('checkpoints/calibration.json', {'selected_concurrency': 4, 'trials': [
            {'requested_concurrency': 1, 'status': 'INCOMPLETE', 'interrupted': True}]})
        path = self.root/'checkpoints/calibration.json'
        before = path.read_bytes()
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.root/'logs/resume_normalization.jsonl').exists())

    def test_active_tmux_returns_before_normalization_or_engine(self):
        self.write_json('checkpoints/calibration.json', {'trials': [
            {'requested_concurrency': 4, 'status': 'INCOMPLETE', 'interrupted': True}]})
        path = self.root/'checkpoints/calibration.json'
        before = path.read_bytes()
        result = self.launch(active=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Already running', result.stdout)
        self.assertEqual(path.read_bytes(), before)
        # The read-only source preflight may create its lock file before the
        # active-session check; it must not normalize metadata or start inference.
        self.assertFalse((self.root/'logs/resume_normalization.jsonl').exists())
        self.assertFalse((self.root/'engine_called').exists())

    def test_manual_process_lock_prevents_normalization_and_launch(self):
        self.write_json('checkpoints/calibration.json', {'trials': [
            {'requested_concurrency': 4, 'status': 'INCOMPLETE', 'interrupted': True}]})
        path = self.root/'checkpoints/calibration.json'
        before = path.read_bytes()
        with (self.root/'checkpoints/run.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('holds the project lock', result.stderr)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.root/'engine_called').exists())
        self.assertFalse((self.root/'tmux_launched').exists())

    def test_torn_partial_tail_left_for_benchmark_repair(self):
        self.write_json('checkpoints/calibration.json', {'trials': [
            {'requested_concurrency': 4, 'status': 'INCOMPLETE', 'interrupted': True}]})
        journal = self.journal(4, 20)
        with journal.open('ab') as stream:
            stream.write(b'{"question_id":')
        before = journal.read_bytes()
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(journal.read_bytes(), before)
        self.assertEqual(json.loads((self.root/'checkpoints/calibration.json').read_text())['trials'], [])

    def test_corrupt_middle_record_refuses_normalization(self):
        self.write_json('checkpoints/calibration.json', {'trials': [
            {'requested_concurrency': 4, 'status': 'INCOMPLETE', 'interrupted': True}]})
        journal = self.journal(4, 20)
        journal.write_bytes(b'{bad json}\n'+journal.read_bytes())
        state = (self.root/'checkpoints/calibration.json').read_bytes()
        result = self.launch()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Corrupt calibration journal', result.stderr)
        self.assertEqual((self.root/'checkpoints/calibration.json').read_bytes(), state)
        self.assertFalse((self.root/'engine_called').exists())

    def test_interrupted_exhausted_only_trial_is_kept(self):
        self.write_json('checkpoints/calibration.json', {'trials': [
            {'requested_concurrency': 4, 'status': 'INCOMPLETE', 'interrupted': True, 'expected_questions': 56}]})
        self.journal(4, 56, {'status': 'failed', 'attempts': 1, 'retryable': False})
        before = (self.root/'checkpoints/calibration.json').read_bytes()
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root/'checkpoints/calibration.json').read_bytes(), before)
        self.assertFalse((self.root/'logs/resume_normalization.jsonl').exists())

    def test_completed_run_refreshes_reports_without_launching_inference(self):
        cfg = json.loads((self.root/'config.yaml').read_text())
        cfg['dataset']['expected_test_questions'] = 2
        self.write_json('config.yaml', cfg)
        prepared = [{'question_id': i, 'prompt_sha256': hashlib.sha256(f'synthetic prompt {i}'.encode()).hexdigest()}
                    for i in range(2)]
        prepared_path = self.root/'data/prepared.jsonl'
        prepared_path.write_text(''.join(json.dumps(row)+'\n' for row in prepared))
        frozen = {key: cfg[key] for key in ('model', 'dataset', 'official', 'evaluation', 'engine')}
        frozen['prepared_sha256'] = hashlib.sha256(prepared_path.read_bytes()).hexdigest()
        fingerprint = hashlib.sha256(json.dumps(frozen, sort_keys=True).encode()).hexdigest()
        parameters = {key: cfg['evaluation'][key] for key in (
            'temperature', 'max_tokens', 'seed', 'stop', 'top_p', 'top_k',
            'repetition_penalty', 'presence_penalty', 'frequency_penalty')}
        parameters.update(model=cfg['model']['served_model_name'],
                          chat_template_kwargs={'enable_thinking': False}, n=1, stream=False)
        records = [{'question_id': row['question_id'], 'fingerprint': fingerprint,
                    'status': 'ok', 'attempts': 1, 'prompt_sha256': row['prompt_sha256'],
                    'request_parameters': parameters, 'response': 'synthetic answer B',
                    'request_id': f'synthetic-request-{row["question_id"]}', 'prediction': 'B',
                    'prompt_tokens': 5, 'completion_tokens': 3, 'finish_reason': 'stop'}
                   for row in prepared]
        (self.root/'results/full').mkdir()
        original = ''.join(json.dumps(row)+'\n' for row in records).encode()
        for name in ('journal.jsonl', 'predictions.jsonl'):
            (self.root/'results/full'/name).write_bytes(original)
        self.write_json('results/full/summary.json', {
            'status': 'COMPLETE', 'validation_passed': True,
            'evaluated_questions': 2, 'failed_questions': 0, 'unattempted_questions': 0})
        (self.root/'generate_report.py').write_text(
            "from pathlib import Path\nPath('reports_refreshed').write_text('synthetic report only')\n")
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('no inference was scheduled', result.stdout)
        self.assertTrue((self.root/'reports_refreshed').exists())
        self.assertFalse((self.root/'engine_called').exists())
        self.assertFalse((self.root/'tmux_launched').exists())
        for name in ('journal.jsonl', 'predictions.jsonl'):
            self.assertEqual((self.root/'results/full'/name).read_bytes(), original)

    def test_resume_delegates_active_safe_path(self):
        result = self.launch(name='resume.sh', active=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Already running', result.stdout)
        self.assertFalse((self.root/'engine_called').exists())


if __name__ == '__main__':
    unittest.main()
