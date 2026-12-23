"""Read-only integrity checks for this project's recorded full benchmark.

These checks issue no model or tokenization requests. A repository clone that
omits the downloaded dataset/results can still run all synthetic tests; these
recorded-run checks become available after the artifacts are restored.
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import benchmark

# Independent hashes captured from the completed run before presentation edits.
RECORDED_SHA256 = {
    'results/full/journal.jsonl': '761b25ec80c5c5d34dee9807a54b1beab962ade86e482ada25b9f72414f0d9e9',
    'results/full/predictions.jsonl': 'c9a318a32ce6ff9b5d8a0a15b9a1542a32a6ecc8ad614abe9206d935471709c3',
    'data/test.jsonl': '3f22e18b9e944d8b76c92a32bfc7c872b5a6c2286eac68e819bad324008a98a0',
    'data/prepared.jsonl': '6536e1250d066402f6f695b8d506835a724bd8d8e178a0a89873565efd96efa7',
}


def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


class RecordedBenchmarkMeasurements(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        needed = [ROOT/name for name in RECORDED_SHA256]
        needed.extend([ROOT/'references/evaluate_from_local.py', ROOT/'results/full/summary.json'])
        if not all(path.exists() for path in needed):
            raise unittest.SkipTest('Recorded-run dataset, reference source and result artifacts are not present')

    def test_raw_measurements_and_questions_remain_byte_identical(self):
        for name, expected in RECORDED_SHA256.items():
            with self.subTest(path=name):
                self.assertEqual(file_digest(ROOT/name), expected)

    def test_recorded_summary_contains_only_measurement_and_execution_fields(self):
        summary = benchmark.read_json(ROOT/'results/full/summary.json')
        measurement_fields = {
            'generated_at', 'phase', 'preliminary', 'status', 'validation_passed',
            'expected_questions', 'evaluated_questions', 'failed_questions', 'unattempted_questions',
            'strict_correct', 'official_correct', 'strict_incorrect', 'official_incorrect',
            'strict_accuracy', 'official_accuracy', 'official_original_epsilon_score',
            'score_denominator', 'running_strict_accuracy', 'invalid_answers', 'truncated_answers',
            'invalid_answer_rate', 'average_generated_tokens', 'output_token_distribution',
            'average_latency_seconds', 'prompt_tokens', 'completion_tokens', 'elapsed_seconds',
            'input_tokens_per_second', 'output_tokens_per_second', 'peak_unified_memory_bytes',
            'mean_gpu_utilization', 'categories', 'deviations', 'memory_metric',
            'throughput_metric', 'official_fallback_note', 'interrupted', 'selected_concurrency',
            'infrastructure_failed_attempts', 'reused_quick_elapsed_seconds',
            'new_inference_active_seconds', 'elapsed_recovery_exact',
        }
        self.assertEqual(set(summary), measurement_fields)
        self.assertEqual(summary['status'], 'COMPLETE')
        self.assertTrue(summary['validation_passed'])
        self.assertEqual(summary['score_denominator'], 12032)
        self.assertEqual(summary['failed_questions'], 0)
        self.assertEqual(summary['unattempted_questions'], 0)

    def test_original_source_scoring_reproduces_every_recorded_prediction_flag(self):
        source = ROOT/'references/evaluate_from_local.py'
        self.assertEqual(file_digest(source), 'd0a4ae51b80efa8f99713a21253ad5542913ef2ac9915e95d40c8a62174e9401')
        names = {'extract_answer', 'extract_again', 'extract_final', 'save_res'}
        nodes = [node for node in ast.parse(source.read_text()).body
                 if isinstance(node, ast.FunctionDef) and node.name in names]
        self.assertEqual(len(nodes), len(names))
        rng = random.Random(12345)
        draws = []
        original_randint = rng.randint
        def recording_randint(lo, hi):
            value = original_randint(lo, hi)
            draws.append(value)
            return value
        rng.randint = recording_randint
        upstream = {'re': re, 'json': json, 'random': rng, 'print': lambda *a, **k: None}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), upstream)
        sources = benchmark.load_jsonl(ROOT/'data/prepared.jsonl')
        predictions = benchmark.load_jsonl(ROOT/'results/full/predictions.jsonl')
        journal = benchmark.load_jsonl(ROOT/'results/full/journal.jsonl')
        self.assertEqual(len(predictions), 12032)
        self.assertEqual(len({row['question_id'] for row in predictions}), 12032)
        source_byid = {row['question_id']: row for row in sources}
        byid = {row['question_id']: row for row in predictions}
        self.assertEqual(set(source_byid), set(byid))
        self.assertEqual(len(journal), len(byid))
        self.assertTrue(all(row['attempts'] == 1 and row['status'] == 'ok' for row in journal))
        parsed = {}
        strict_correct = 0
        for question_id, row in byid.items():
            expected = upstream['extract_answer'](row['response'])
            self.assertEqual(row['prediction'], expected)
            self.assertEqual(row['answer_index'], source_byid[question_id]['answer_index'])
            self.assertEqual(row['options'], source_byid[question_id]['options'])
            correct = expected == source_byid[question_id]['answer']
            self.assertEqual(row['strict_correct'], correct)
            strict_correct += correct
            parsed[question_id] = expected
        official_correct = 0
        with tempfile.TemporaryDirectory(prefix='mmlu-recorded-score-check-') as temporary:
            for category in sorted({row['category'] for row in sources}):
                selected = [dict(question_id=row['question_id'], options=row['options'],
                                 answer_index=row['answer_index'], answer=row['answer'],
                                 pred=parsed[row['question_id']]) for row in sources if row['category'] == category]
                upstream['save_res'](selected, str(Path(temporary)/'first.json'))
                start = len(draws)
                _, correct, _ = upstream['save_res'](selected, str(Path(temporary)/'second.json'))
                second_draws = iter(draws[start:])
                for row in selected:
                    expected = row['pred'] or chr(65 + next(second_draws))
                    recorded = byid[row['question_id']]
                    self.assertEqual(recorded['official_prediction'], expected)
                    self.assertEqual(recorded['official_correct'], expected == row['answer'])
                official_correct += int(correct)
        self.assertEqual(strict_correct, 9530)
        self.assertEqual(official_correct, 9531)
        summary = benchmark.read_json(ROOT/'results/full/summary.json')
        self.assertEqual(summary['strict_correct'], strict_correct)
        self.assertEqual(summary['official_correct'], official_correct)
        self.assertEqual(summary['strict_accuracy'], 9530/12032)
        self.assertEqual(summary['official_accuracy'], 9531/12032)
        self.assertEqual(summary['official_original_epsilon_score'], 9531/(12032+.000001))
        self.assertEqual(summary['invalid_answers'], 21)
        self.assertEqual(summary['truncated_answers'], 161)
        # Recompute through the current implementation too; publishing edits
        # must preserve all model measurements and per-question scoring flags.
        cfg = benchmark.read_json(ROOT/'config.yaml')
        rescored, _, enriched = benchmark.score(cfg, sources, {row['question_id']: row for row in journal},
                                                'full', summary['elapsed_seconds'], {}, 'COMPLETE', True)
        self.assertEqual(rescored['strict_correct'], strict_correct)
        self.assertEqual(rescored['official_correct'], official_correct)
        self.assertEqual(rescored['score_denominator'], 12032)
        for row in enriched:
            recorded = byid[row['question_id']]
            self.assertEqual(row['strict_correct'], recorded['strict_correct'])
            self.assertEqual(row['official_correct'], recorded['official_correct'])
            self.assertEqual(row['official_prediction'], recorded['official_prediction'])


if __name__ == '__main__':
    unittest.main()
