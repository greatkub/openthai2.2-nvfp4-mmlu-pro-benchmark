"""Synthetic file-only checks of post-execution tooling maintenance.

No inference, GPU process, downloaded dataset or real result journal is used.
"""
from __future__ import annotations

from contextlib import redirect_stdout
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import maintenance


class SyntheticPresentationMaintenance(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='mmlu-maintenance-synthetic-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for name in ('data', 'checkpoints', 'provenance', 'results/full', 'logs'):
            (self.root/name).mkdir(parents=True, exist_ok=True)
        for name in maintenance.SOURCE_FILES:
            shutil.copyfile(PROJECT/name, self.root/name)
        self.cfg = json.loads((PROJECT/'config.yaml').read_text())
        self.cfg['dataset']['expected_test_questions'] = 2
        self.cfg['execution']['max_attempts'] = 3
        # A presentation-only field models historical reporting metadata. The
        # inference/scoring configuration remains exactly the explicitly listed fields.
        self.cfg['evaluation']['presentation_label'] = 'original style'
        self.write('config.yaml', self.cfg)
        self.prepared = [{'question_id': i, 'prompt_sha256': hashlib.sha256(f'synthetic prompt {i}'.encode()).hexdigest()}
                         for i in range(2)]
        self.write_rows('data/prepared.jsonl', self.prepared)
        self.execution_fingerprint = maintenance.configuration_fingerprint(self.root, self.cfg)
        parameters = {key: self.cfg['evaluation'][key] for key in (
            'temperature', 'max_tokens', 'seed', 'stop', 'top_p', 'top_k',
            'repetition_penalty', 'presence_penalty', 'frequency_penalty')}
        parameters.update(model=self.cfg['model']['served_model_name'],
                          chat_template_kwargs={'enable_thinking': False}, n=1, stream=False)
        self.records = [{'question_id': row['question_id'], 'fingerprint': self.execution_fingerprint,
                         'status': 'ok', 'attempts': 1, 'prompt_sha256': row['prompt_sha256'],
                         'request_parameters': parameters, 'response': 'synthetic answer B',
                         'request_id': f'synthetic-request-{row["question_id"]}', 'prediction': 'B',
                         'prompt_tokens': 5, 'completion_tokens': 3, 'finish_reason': 'stop'}
                        for row in self.prepared]
        self.write_rows('results/full/journal.jsonl', self.records)
        self.write_rows('results/full/predictions.jsonl', self.records)
        self.write('results/full/summary.json', {'status': 'COMPLETE', 'validation_passed': True,
                                                'evaluated_questions': 2, 'failed_questions': 0,
                                                'unattempted_questions': 0})
        self.write('checkpoints/full.json', {'fingerprint': self.execution_fingerprint})
        self.original_manifest = {'frozen_at': '2026-12-23T00:00:00+00:00',
                                  'sha256': {name: maintenance.digest(self.root/name)
                                             for name in ('benchmark.py', 'official.py', 'prepare.py', 'config.yaml')}}
        self.write('checkpoints/source_code_hashes.json', self.original_manifest)
        self.raw_hashes = {name: maintenance.digest(self.root/'results/full'/name)
                           for name in ('journal.jsonl', 'predictions.jsonl')}

    def write(self, name, value):
        (self.root/name).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n')

    def write_rows(self, name, rows):
        (self.root/name).write_text(''.join(json.dumps(row)+'\n' for row in rows))

    def finalize_presentation(self):
        with redirect_stdout(io.StringIO()):
            maintenance.capture(self.root)
        self.cfg['evaluation'].pop('presentation_label')
        self.write('config.yaml', self.cfg)
        with (self.root/'benchmark.py').open('a') as stream:
            stream.write('\n# Synthetic presentation maintenance marker.\n')
        with redirect_stdout(io.StringIO()):
            maintenance.finalize(self.root)

    def test_capture_and_mapping_preserve_original_fingerprint_and_raw_measurements(self):
        self.finalize_presentation()
        original = maintenance.read(self.root/'provenance/execution_source_hashes.json')
        self.assertEqual(original['sha256'], self.original_manifest['sha256'])
        current = maintenance.configuration_fingerprint(self.root, self.cfg)
        self.assertNotEqual(current, self.execution_fingerprint)
        self.assertEqual(maintenance.compatible_execution_fingerprint(self.root, self.cfg, current),
                         self.execution_fingerprint)
        self.assertEqual(maintenance.verify_source_guard(self.root), self.execution_fingerprint)
        for name, expected in self.raw_hashes.items():
            self.assertEqual(maintenance.digest(self.root/'results/full'/name), expected)
        self.assertTrue(all(row['fingerprint'] == self.execution_fingerprint
                            for row in maintenance.rows(self.root/'results/full/journal.jsonl')))

    def test_generation_changes_are_not_adopted_as_presentation_maintenance(self):
        self.finalize_presentation()
        changed = copy.deepcopy(self.cfg)
        changed['evaluation']['temperature'] = .25
        fingerprint = maintenance.configuration_fingerprint(self.root, changed)
        with self.assertRaisesRegex(RuntimeError, 'Configuration differs'):
            maintenance.compatible_execution_fingerprint(self.root, changed, fingerprint)
        with self.assertRaisesRegex(RuntimeError, 'generation settings'):
            maintenance.completed_evidence(self.root, changed, self.execution_fingerprint)
        self.cfg['evaluation']['max_tokens'] = 1024
        self.write('config.yaml', self.cfg)
        with self.assertRaisesRegex(RuntimeError, 'methodology changed'):
            maintenance.finalize(self.root)

    def test_current_source_guard_rejects_an_unreviewed_source_edit(self):
        self.finalize_presentation()
        with (self.root/'official.py').open('a') as stream:
            stream.write('\n# Unreviewed synthetic edit.\n')
        with self.assertRaisesRegex(RuntimeError, 'Tooling source changed'):
            maintenance.verify_source_guard(self.root)

    def test_completion_verification_is_file_only_and_schedules_no_inference(self):
        self.finalize_presentation()
        result = subprocess.run([sys.executable, str(self.root/'maintenance.py'), 'completed'],
                                cwd=self.root, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence['questions'], 2)
        self.assertEqual(evidence['execution_fingerprint'], self.execution_fingerprint)
        self.assertFalse(evidence['inference_scheduled'])
        for name, expected in self.raw_hashes.items():
            self.assertEqual(maintenance.digest(self.root/'results/full'/name), expected)

    def test_completion_accepts_only_bounded_failed_history_before_one_success(self):
        records = copy.deepcopy(self.records)
        prior = dict(records[0], status='failed', prediction=None, attempts=1, retryable=True)
        records[0]['attempts'] = 2
        self.write_rows('results/full/journal.jsonl', [prior, *records])
        self.write_rows('results/full/predictions.jsonl', records)
        evidence = maintenance.completed_evidence(self.root, self.cfg, self.execution_fingerprint)
        self.assertEqual(evidence['questions'], 2)
        # A second successful generation must never replace the first answer.
        self.write_rows('results/full/journal.jsonl', [records[0], *records])
        with self.assertRaises(RuntimeError):
            maintenance.completed_evidence(self.root, self.cfg, self.execution_fingerprint)
        # A retry that exceeds the saved attempt budget is also invalid.
        records[0]['attempts'] = 4
        prior['attempts'] = 3
        self.write_rows('results/full/journal.jsonl', [prior, *records])
        with self.assertRaises(RuntimeError):
            maintenance.completed_evidence(self.root, self.cfg, self.execution_fingerprint)

    def test_source_preflight_works_before_the_dataset_is_prepared(self):
        (self.root/'data/prepared.jsonl').unlink()
        result = subprocess.run([sys.executable, str(self.root/'maintenance.py'), 'source-check'],
                                cwd=self.root, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root/'data/prepared.jsonl').exists())


if __name__ == '__main__':
    unittest.main()
