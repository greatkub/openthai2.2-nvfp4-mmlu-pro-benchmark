"""SYNTHETIC protocol/recovery tests. These are NOT model benchmark results.

A temporary loopback-only HTTP server returns explicitly synthetic responses.
All journals, scores, telemetry and fixtures stay in TemporaryDirectory; no
synthetic predictions are written into the project's benchmark results.
"""
from __future__ import annotations

import collections
from contextlib import ExitStack
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import unittest
from unittest import mock

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import benchmark as bench


class SyntheticServer:
    def __init__(self):
        self.actions = {}
        self.calls = collections.Counter()
        self.requests = []
        self.stop_after = None
        self.lock = threading.Lock()
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{}')

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                prompt = payload.get('prompt', payload.get('messages', [{}])[0].get('content', ''))
                match = re.search(r'synthetic-fixture-(\d+)', prompt)
                qid = int(match.group(1)) if match else -1
                with state.lock:
                    state.calls[qid] += 1
                    index = state.calls[qid] - 1
                    state.requests.append((self.path, payload))
                    sequence = state.actions.get(qid, [])
                    action = sequence[min(index, len(sequence)-1)] if sequence else {}
                if isinstance(action, tuple):
                    status, text = action
                    self.send_response(status)
                    self.end_headers()
                    self.wfile.write(text.encode())
                else:
                    result = {
                        'id': f'synthetic-{qid}-{index}', 'model': payload['model'],
                        'choices': [{'index': 0, 'finish_reason': action.get('finish_reason', 'stop'),
                                     'message': {'role': 'assistant', 'content': action.get('content', 'the answer is (B).'),
                                                 'reasoning_content': action.get('reasoning')},
                                     'text': action.get('content', 'the answer is (B).')}],
                        'usage': {'prompt_tokens': 7, 'completion_tokens': 11, 'total_tokens': 18},
                    }
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(result).encode())
                if state.stop_after == qid:
                    bench.STOP.set()

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.01), daemon=True)
        self.thread.start()
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}'

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


def fixture_rows(count):
    return [{'question_id': i, 'category': f'category-{i % 14:02}',
             'question': f'Synthetic question {i}', 'options': ['one', 'two', 'three'],
             'answer_index': 1, 'answer': 'B', 'dataset_order': i,
             'prompt': f'synthetic-fixture-{i}: SYNTHETIC LOCAL TEST ONLY',
             'cot_content': 'SECRET_TEST_GOLD_REASONING_NEVER_SEND'} for i in range(count)]


def fixture_record(src, phase='quick', status='ok', **extra):
    return {'question_id': src['question_id'], 'category': src['category'],
            'phase': phase, 'status': status, 'prediction': 'B' if status == 'ok' else None,
            'answer_index': src['answer_index'], 'response': 'the answer is (B).',
            'prompt_sha256': hashlib.sha256(src['prompt'].encode()).hexdigest(),
            'prompt_tokens': 7 if status == 'ok' else 0,
            'completion_tokens': 11 if status == 'ok' else 0,
            'latency_seconds': .25, 'invalid': False, 'truncated': False,
            'fingerprint': 'synthetic-fingerprint', 'attempts': 1, 'concurrency': 1,
            'phase_active_elapsed_seconds': 1.25, **extra}


class SyntheticBenchmarkReliability(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='mmlu-synthetic-tests-')
        self.root = Path(self.temporary.name)
        for name in ('checkpoints', 'results', 'logs', 'data', 'reports'):
            (self.root/name).mkdir()
        self.server = SyntheticServer()
        self.addCleanup(self.server.close)
        self.addCleanup(self.temporary.cleanup)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch.object(bench, 'ROOT', self.root))
        self.stack.enter_context(mock.patch.object(bench, 'memory', return_value={
            'total_bytes': 128*1024**3, 'available_bytes': 96*1024**3,
            'used_bytes': 32*1024**3, 'swap_used_bytes': 0}))
        self.stack.enter_context(mock.patch.object(bench, 'gpu', return_value={'utilization_percent': 0}))
        self.stack.enter_context(mock.patch.object(bench.STOP, 'wait', return_value=False))
        bench.STOP.clear()
        self.addCleanup(bench.STOP.clear)
        self.cfg = json.loads((PROJECT/'config.yaml').read_text())
        self.cfg['model']['served_model_name'] = 'SYNTHETIC-LOCAL-TEST-ONLY'
        self.cfg['engine']['endpoint'] = self.server.endpoint
        self.cfg['execution'].update({'minimum_available_memory_gib': 0,
                                      'telemetry_interval_seconds': .1,
                                      'request_timeout_seconds': 3,
                                      'report_every_questions': 100000,
                                      'max_attempts': 3})

    def run_phase(self, rows, phase='quick', concurrency=1, **kwargs):
        with mock.patch('builtins.print'):
            return bench.phase_run(self.cfg, rows, phase, concurrency,
                                   'synthetic-fingerprint', validation_passed=True, **kwargs)

    def test_success_wrong_invalid_truncated_are_never_retried(self):
        rows = fixture_rows(4)
        self.server.actions = {
            0: [{'content': 'the answer is (A).'}],
            1: [{'content': 'no parseable choice here'}],
            2: [{'content': 'the answer is (B).', 'finish_reason': 'length'}],
        }
        summary, records = self.run_phase(rows, concurrency=2)
        self.assertEqual(summary['evaluated_questions'], 4)
        self.assertEqual(summary['strict_correct'], 2)
        self.assertEqual(summary['invalid_answers'], 1)
        self.assertEqual(summary['truncated_answers'], 1)
        self.assertEqual(dict(self.server.calls), {i: 1 for i in range(4)})
        for path, payload in self.server.requests:
            self.assertEqual(path, '/v1/chat/completions')
            self.assertEqual(payload['chat_template_kwargs'], {'enable_thinking': False})
            self.assertEqual(len(payload['messages']), 1)
            self.assertNotIn('SECRET_TEST_GOLD_REASONING_NEVER_SEND', json.dumps(payload))
            self.assertNotIn('answer_index', payload)
            self.assertEqual(payload['temperature'], 0)
            self.assertEqual(payload['max_tokens'], 2048)
        self.assertTrue(all(record['request_parameters']['seed'] == 12345 for record in records))

    def test_permanent_infrastructure_failure_remains_in_denominator(self):
        rows = fixture_rows(3)
        self.server.actions[1] = [(400, 'synthetic permanent failure')]
        summary, records = self.run_phase(rows)
        self.assertEqual(summary['status'], 'INCOMPLETE')
        self.assertEqual(summary['score_denominator'], 3)
        self.assertEqual(summary['strict_accuracy'], 2/3)
        self.assertEqual(summary['official_accuracy'], 2/3)
        self.assertEqual(summary['failed_questions'], 1)
        self.assertTrue(summary['validation_passed'])
        self.assertEqual(summary['unattempted_questions'], 0)
        failed = next(record for record in records if record['question_id'] == 1)
        self.assertIsNone(failed['official_prediction'])
        self.assertEqual(self.server.calls[1], 1)

    def test_malformed_json_retries_are_bounded(self):
        rows = fixture_rows(2)
        self.server.actions[0] = [(200, '{invalid json'), {}]
        self.server.actions[1] = [(200, '[]'), (200, '{still invalid')]
        summary, _ = self.run_phase(rows)
        self.assertEqual(self.server.calls[0], 2)
        self.assertEqual(self.server.calls[1], 3)
        self.assertEqual(summary['evaluated_questions'], 1)
        self.assertEqual(summary['failed_questions'], 1)
        self.assertEqual(summary['infrastructure_failed_attempts'], 4)

    def test_oom_reduces_concurrency_and_recovers_without_changing_precision(self):
        rows = fixture_rows(2)
        self.server.actions[0] = [(500, 'synthetic CUDA out of memory'), {}]
        original_model = copy.deepcopy(self.cfg['model'])
        summary, _ = self.run_phase(rows, concurrency=2)
        self.assertEqual(summary['status'], 'COMPLETE')
        self.assertEqual(summary['selected_concurrency'], 1)
        self.assertEqual(summary['infrastructure_failed_attempts'], 1)
        self.assertEqual(self.server.calls[0], 2)
        self.assertEqual(self.cfg['model'], original_model)

    def test_graceful_interrupt_then_resume_does_not_duplicate_successes(self):
        rows = fixture_rows(3)
        self.server.stop_after = 0
        first, _ = self.run_phase(rows)
        self.assertEqual(first['evaluated_questions'], 1)
        self.assertEqual(first['status'], 'INCOMPLETE')
        self.server.stop_after = None
        bench.STOP.clear()
        second, predictions = self.run_phase(rows)
        self.assertEqual(second['status'], 'COMPLETE')
        self.assertEqual(second['evaluated_questions'], 3)
        self.assertEqual(len(predictions), 3)
        self.assertEqual(len({r['question_id'] for r in predictions}), 3)
        self.assertEqual(dict(self.server.calls), {i: 1 for i in range(3)})
        previous_calls = dict(self.server.calls)
        third, _ = self.run_phase(rows)
        self.assertEqual(dict(self.server.calls), previous_calls)
        self.assertEqual(third['elapsed_seconds'], second['elapsed_seconds'])

    def test_journal_successes_recover_tokens_and_active_time_before_checkpoint(self):
        rows = fixture_rows(2)
        phase_dir = self.root/'results/quick'
        phase_dir.mkdir()
        bench.append_jsonl(phase_dir/'journal.jsonl', fixture_record(rows[0], phase_active_elapsed_seconds=4.5))
        summary, _ = self.run_phase(rows)
        checkpoint = bench.read_json(self.root/'checkpoints/quick.json')
        self.assertEqual(self.server.calls[0], 0)
        self.assertEqual(checkpoint['performance']['prompt_tokens'], 14)
        self.assertEqual(checkpoint['performance']['completion_tokens'], 22)
        self.assertGreaterEqual(summary['elapsed_seconds'], 4.5)
        self.assertTrue(summary['elapsed_recovery_exact'])

    def test_resume_preserves_reduced_concurrency_and_failed_attempt_counter(self):
        rows = fixture_rows(2)
        phase_dir = self.root/'results/quick'
        phase_dir.mkdir()
        bench.append_jsonl(phase_dir/'journal.jsonl', fixture_record(rows[0], status='failed', retryable=True))
        bench.atomic_json(self.root/'checkpoints/quick.json', {
            'fingerprint': 'synthetic-fingerprint', 'concurrency': 1,
            'performance': {'active_elapsed_seconds': 1.0, 'failed': 0}})
        summary, _ = self.run_phase(rows, concurrency=4)
        self.assertEqual(summary['selected_concurrency'], 1)
        self.assertEqual(summary['infrastructure_failed_attempts'], 1)
        self.assertEqual(summary['evaluated_questions'], 2)
        journal = bench.load_jsonl(phase_dir/'journal.jsonl')
        self.assertEqual([r['attempts'] for r in journal if r['question_id'] == 0], [1, 2])

    def test_all_quick_records_reused_preserves_elapsed_without_inference(self):
        rows = fixture_rows(2)
        quick_dir = self.root/'results/quick'
        quick_dir.mkdir()
        bench.atomic_json(quick_dir/'summary.json', {'elapsed_seconds': 7.5})
        seeds = [fixture_record(row) for row in rows]
        summary, _ = self.run_phase(rows, phase='full', seed_records=seeds)
        self.assertEqual(summary['status'], 'COMPLETE')
        self.assertGreaterEqual(summary['elapsed_seconds'], 7.5)
        self.assertEqual(summary['reused_quick_elapsed_seconds'], 7.5)
        self.assertFalse(self.server.calls)
        checkpoint = bench.read_json(self.root/'checkpoints/full.json')
        self.assertEqual(checkpoint['performance']['prompt_tokens'], 0)
        self.assertEqual(summary['prompt_tokens'], 14)

    def test_incompatible_or_duplicate_success_journal_is_rejected(self):
        rows = fixture_rows(2)
        phase_dir = self.root/'results/quick'
        phase_dir.mkdir()
        journal = phase_dir/'journal.jsonl'
        bench.append_jsonl(journal, fixture_record(rows[0], fingerprint='other-config'))
        with self.assertRaisesRegex(RuntimeError, 'provenance'):
            self.run_phase(rows)
        journal.unlink()
        record = fixture_record(rows[0])
        bench.append_jsonl(journal, record)
        bench.append_jsonl(journal, record)
        with self.assertRaisesRegex(RuntimeError, 'Duplicate'):
            self.run_phase(rows)
        self.assertFalse(self.server.calls)

    def test_torn_last_journal_record_is_repaired_without_dropping_complete_record(self):
        rows = fixture_rows(2)
        phase_dir = self.root/'results/quick'
        phase_dir.mkdir()
        journal = phase_dir/'journal.jsonl'
        bench.append_jsonl(journal, fixture_record(rows[0]))
        with journal.open('ab') as stream:
            stream.write(b'{"question_id":')
        summary, _ = self.run_phase(rows)
        self.assertEqual(summary['evaluated_questions'], 2)
        self.assertEqual(len(bench.load_jsonl(journal)), 2)
        self.assertEqual(self.server.calls[0], 0)
        self.assertEqual(self.server.calls[1], 1)

    def test_full_score_fractions_and_execution_validation_are_independent(self):
        rows = fixture_rows(12032)
        records = {row['question_id']: fixture_record(row, phase='full', prediction='B' if i < 9530 else 'A')
                   for i, row in enumerate(rows)}
        result, _, _ = bench.score(self.cfg, rows, records, 'full', 10, {}, 'COMPLETE', True)
        self.assertEqual(result['strict_correct'], 9530)
        self.assertEqual(result['official_correct'], 9530)
        self.assertEqual(result['strict_accuracy'], 9530/12032)
        self.assertEqual(result['strict_incorrect'], 2502)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertTrue(result['validation_passed'])
        self.assertFalse(result['preliminary'])
        # Each newly correct response changes the exact numerator by one.
        records[9530]['prediction'] = 'B'
        result, _, _ = bench.score(self.cfg, rows, records, 'full', 10, {}, 'COMPLETE', True)
        self.assertEqual(result['strict_correct'], 9531)
        self.assertEqual(result['strict_accuracy'], 9531/12032)
        records[12031]['status'] = 'failed'
        result, _, _ = bench.score(self.cfg, rows, records, 'full', 10, {}, 'INCOMPLETE', True)
        self.assertEqual(result['status'], 'INCOMPLETE')
        self.assertEqual(result['failed_questions'], 1)
        self.assertEqual(result['evaluated_questions'], 12031)
        self.assertEqual(result['score_denominator'], 12032)
        self.assertEqual(result['strict_accuracy'], 9531/12032)
        self.assertTrue(result['preliminary'])
        # Transport completion and protocol validation are separate facts.
        records[12031]['status'] = 'ok'
        result, _, _ = bench.score(self.cfg, rows, records, 'full', 10, {}, 'COMPLETE', False)
        self.assertEqual(result['status'], 'COMPLETE')
        self.assertFalse(result['validation_passed'])
        self.assertEqual(result['strict_accuracy'], 9531/12032)

    def test_score_schema_contains_only_measurement_and_execution_fields(self):
        rows = fixture_rows(3)
        records = {row['question_id']: fixture_record(row) for row in rows}
        result, _, _ = bench.score(self.cfg, rows, records, 'quick', 1.0, {}, 'COMPLETE', True)
        expected_fields = {
            'generated_at', 'phase', 'preliminary', 'status', 'validation_passed',
            'expected_questions', 'evaluated_questions', 'failed_questions', 'unattempted_questions',
            'strict_correct', 'official_correct', 'strict_incorrect', 'official_incorrect',
            'strict_accuracy', 'official_accuracy', 'official_original_epsilon_score',
            'score_denominator', 'running_strict_accuracy', 'invalid_answers', 'truncated_answers',
            'invalid_answer_rate', 'average_generated_tokens', 'output_token_distribution',
            'average_latency_seconds', 'prompt_tokens', 'completion_tokens', 'elapsed_seconds',
            'input_tokens_per_second', 'output_tokens_per_second', 'peak_unified_memory_bytes',
            'mean_gpu_utilization', 'categories', 'deviations', 'memory_metric',
            'throughput_metric', 'official_fallback_note',
        }
        self.assertEqual(set(result), expected_fields)

    def test_strict_and_fallback_scores_are_separate_measurements(self):
        row = fixture_rows(1)[0]
        row.update(options=['only choice'], answer_index=0, answer='A')
        record = fixture_record(row, prediction=None, invalid=True)
        result, categories, ordered = bench.score(
            self.cfg, [row], {row['question_id']: record}, 'quick', 1.0, {}, 'COMPLETE', True)
        self.assertEqual(result['score_denominator'], 1)
        self.assertEqual(result['invalid_answers'], 1)
        self.assertEqual(result['strict_correct'], 0)
        self.assertEqual(result['strict_incorrect'], 1)
        self.assertEqual(result['strict_accuracy'], 0.0)
        self.assertEqual(result['official_correct'], 1)
        self.assertEqual(result['official_accuracy'], 1.0)
        self.assertEqual(ordered[0]['official_prediction'], 'A')

    def test_each_progress_snapshot_publishes_matching_unique_canonical_records(self):
        rows = fixture_rows(2)
        quick_dir = self.root/'results/quick'
        quick_dir.mkdir()
        bench.atomic_json(quick_dir/'summary.json', {'elapsed_seconds': 2.0})
        seeds = [fixture_record(rows[0])]
        observations = []
        original_atomic_json = bench.atomic_json
        def observe_progress(path, value):
            original_atomic_json(path, value)
            if Path(path) == self.root/'checkpoints/progress.json' and value.get('status') == 'RUNNING':
                canonical = bench.load_jsonl(self.root/'results/predictions.jsonl')
                summary = bench.read_json(self.root/'results/summary.json')
                observations.append(len(canonical))
                self.assertEqual(summary['phase'], 'full')
                self.assertEqual(len(canonical), value['completed'] + value['failed'])
                self.assertEqual(len(canonical), len({row['question_id'] for row in canonical}))
                self.assertTrue((self.root/'results/category_scores.csv').exists())
        with mock.patch.object(bench, 'atomic_json', side_effect=observe_progress):
            summary, _ = self.run_phase(rows, phase='full', seed_records=seeds)
        self.assertEqual(observations, [1, 2])
        self.assertEqual(summary['evaluated_questions'], 2)
        self.assertEqual(self.server.calls[0], 0)
        self.assertEqual(self.server.calls[1], 1)
        bench.atomic_json(self.root/'results/summary.json', {'phase': 'quick'})
        self.run_phase(rows, phase='full', seed_records=seeds)
        self.assertEqual(bench.read_json(self.root/'results/summary.json')['phase'], 'full')

    def test_native_reasoning_despite_disabled_flag_invalidates_primary_protocol(self):
        rows = fixture_rows(1)
        self.server.actions[0] = [{'reasoning': 'SYNTHETIC reasoning returned despite disabled flag'}]
        summary, records = self.run_phase(rows)
        self.assertTrue(records[0]['native_thinking_tag_present'])
        self.assertFalse(summary['validation_passed'])
        self.assertEqual(self.server.calls[0], 1)

    def test_modified_prepared_dataset_is_rejected_before_any_request(self):
        real_prepared = PROJECT/'data/prepared.jsonl'
        if not real_prepared.exists():
            self.skipTest('Prepare official data first')
        provenance = json.loads((PROJECT/'checkpoints/provenance.json').read_text())
        bench.atomic_json(self.root/'checkpoints/provenance.json', provenance)
        for name in ('test.jsonl', 'validation.jsonl'):
            (self.root/'data'/name).symlink_to(PROJECT/'data'/name)
        shutil.copyfile(real_prepared, self.root/'data/prepared.jsonl')
        with (self.root/'data/prepared.jsonl').open('ab') as stream:
            stream.write(b'\n')
        rows = bench.load_jsonl(real_prepared)
        with self.assertRaisesRegex(RuntimeError, 'Prepared dataset checksum mismatch'):
            bench.validate(self.cfg, rows, 'synthetic-fingerprint')
        self.assertFalse(self.server.calls)


if __name__ == '__main__':
    unittest.main()
