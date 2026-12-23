"""Protocol parity tests against functions AST-extracted from pinned upstream.

Run: python -m unittest discover -s tests -v
The reference files are downloaded by prepare.py. No model/server is needed.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import official
import prepare


@contextmanager
def cwd(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def original_functions(seed=12345):
    source = ROOT / "references/evaluate_from_local.py"
    if not source.exists():
        raise unittest.SkipTest("Run prepare.py to download the pinned evaluator first")
    names = {"preprocess", "select_by_category", "format_cot_example", "generate_cot_prompt",
             "extract_answer", "extract_again", "extract_final", "save_res"}
    syntax = ast.parse(source.read_text())
    nodes = [node for node in syntax.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if len(nodes) != len(names):
        raise AssertionError("Pinned evaluator lacks expected standalone functions")
    namespace = {"choices": list(official.LETTERS), "random": random.Random(seed),
                 "re": re, "json": json, "print": lambda *a, **k: None}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
    return namespace


class ProtocolParity(unittest.TestCase):
    def test_extraction_matches_upstream(self):
        upstream = original_functions()
        examples = ["", "No usable answer", "the answer is (C).", "The Answer is (B)",
                    "Answer: A", "first A then B\nfinally C", "Answer:\nD", "Answer: A then Answer: B",
                    "the answer is (A), but the answer is (D)", "A\nThe answer is K", "Answer: J", "K L M"]
        rng = random.Random(813)
        words = ["Answer:", "answer is", "(A)", "B", "\n", "[C]", "nothing", "X", "A", "a", "J."]
        examples.extend(" ".join(rng.choices(words, k=20)) for _ in range(1000))
        for text in examples:
            with self.subTest(text=text):
                self.assertEqual(official.extract_answer(text), upstream["extract_answer"](text))

    def test_prompt_and_preprocessing_match_upstream(self):
        upstream = original_functions()
        rows = [{"question_id": i, "question": f"Demo {i}?", "category": "physics",
                 "options": ["one", "two", "N/A", "na", "N/A"], "answer": "B", "answer_index": 1,
                 "cot_content": "A: Let's think step by step. Check units. The answer is (B)."}
                for i in range(5)]
        processed = [dict(row, options=official.preprocess_options(row["options"])) for row in rows]
        self.assertEqual(processed, upstream["preprocess"]([dict(row) for row in rows]))
        test = {"question": "Actual test question?", "category": "physics", "options": ["one", "two"],
                "answer": "SENTINEL_GOLD", "cot_content": "TEST_REASONING_MUST_NEVER_APPEAR"}
        initial = (ROOT / "references/cot_prompt_lib/initial_prompt.txt").read_text()
        with cwd(ROOT / "references"):
            expected = upstream["generate_cot_prompt"](processed, test, 5)
        actual = official.generate_cot_prompt(processed, test, initial, 5)
        self.assertEqual(actual, expected)
        self.assertNotIn(test["cot_content"], actual)
        self.assertNotIn(test["answer"], actual)
        self.assertEqual(actual.count("Question:\n"), 6)

    def test_fallback_matches_both_scoring_passes(self):
        upstream = original_functions()
        rows = []
        for i in range(60):
            rows.append({"question_id": i, "category": ("physics" if i % 2 else "biology"),
                         "options": ["first", "second", "third", "fourth"],
                         "prediction": (None if i % 3 else "A"), "answer_index": i % 4,
                         "answer": "ABCD"[i % 4]})
        predictions = official.official_fallback_scores(rows)
        draws = []
        random_source = upstream["random"]
        original_randint = random_source.randint
        def record_draw(a, b):
            value = original_randint(a, b)
            draws.append(value)
            return value
        random_source.randint = record_draw
        observed_predictions = {}
        with tempfile.TemporaryDirectory() as temporary:
            for category in sorted({row["category"] for row in rows}):
                selected = [dict(row, pred=row["prediction"]) for row in rows if row["category"] == category]
                upstream["save_res"](selected, str(Path(temporary) / "first.json"))
                draw_start = len(draws)
                _, correct, wrong = upstream["save_res"](selected, str(Path(temporary) / "second.json"))
                second_pass_draws = iter(draws[draw_start:])
                for row in selected:
                    observed_predictions[row["question_id"]] = row["prediction"] or official.LETTERS[next(second_pass_draws)]
                actual_correct = sum(predictions[row["question_id"]] == row["answer"] for row in selected)
                self.assertEqual(actual_correct, correct)
                self.assertEqual(len(selected) - actual_correct, wrong)
        self.assertEqual(predictions, observed_predictions)
        self.assertEqual(predictions, official.official_fallback_scores(rows))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            official.official_fallback_scores(rows + [rows[0]])

    def test_cached_source_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "source.txt"
            path.write_text("altered cached content")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                prepare.fetch("https://example.invalid/never-requested", path,
                              offline=True, expected_sha256="0" * 64)

    def test_real_prepared_prompts_and_hashes(self):
        prepared = ROOT / "data/prepared.jsonl"
        if not prepared.exists():
            self.skipTest("Dataset not prepared")
        upstream = original_functions()
        with (ROOT / "data/validation.jsonl").open() as stream:
            validation = [dict(row, options=official.preprocess_options(row["options"]))
                          for row in map(json.loads, stream)]
        with prepared.open() as stream:
            rows = list(map(json.loads, stream))
        self.assertEqual(len(rows), 12032)
        self.assertEqual(len({row["question_id"] for row in rows}), len(rows))
        seen_categories = set()
        for row in rows:
            self.assertEqual(row["few_shot_count"], 5)
            self.assertEqual(hashlib.sha256(row["prompt"].encode()).hexdigest(), row["prompt_sha256"])
            if row["category"] not in seen_categories:
                with cwd(ROOT / "references"):
                    expected = upstream["generate_cot_prompt"](validation, row, 5)
                self.assertEqual(row["prompt"], expected)
                seen_categories.add(row["category"])
        self.assertEqual(seen_categories, set(official.CATEGORIES))
        provenance = json.loads((ROOT / "checkpoints/provenance.json").read_text())
        self.assertEqual(hashlib.sha256(prepared.read_bytes()).hexdigest(),
                         provenance["dataset"]["derived_files_sha256"]["prepared.jsonl"])


if __name__ == "__main__":
    unittest.main()
