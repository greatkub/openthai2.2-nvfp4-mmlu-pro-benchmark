"""Faithful prompt/answer/scoring helpers for the pinned official local evaluator.

Derived from TIGER-AI-Lab/MMLU-Pro, Apache-2.0:
https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/
f418b116db00b065c2aea046518d8fcf74d39872/evaluate_from_local.py

The runner deliberately retains all five validation demonstrations. Unlike the
original local script, it must not reduce k to fit a 4096-token context. That
context-capacity deviation is recorded by prepare.py, before inference.
"""
from __future__ import annotations

import random
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

OFFICIAL_REVISION = "f418b116db00b065c2aea046518d8fcf74d39872"
DATASET_REVISION = "b189ec765aa7ed75c8acfea42df31fdae71f97be"
LETTERS = "ABCDEFGHIJKLMNOP"
CATEGORIES = (
    "biology", "business", "chemistry", "computer science", "economics",
    "engineering", "health", "history", "law", "math", "other",
    "philosophy", "physics", "psychology",
)


def extract_answer(text: str) -> str | None:
    """Exactly the upstream three regex stages, without printing model outputs."""
    match = re.search(r"answer is \(?([A-J])\)?", text)
    if match:
        return match.group(1)
    match = re.search(r".*[aA]nswer:\s*([A-J])", text)
    if match:
        return match.group(1)
    match = re.search(r"\b[A-J]\b(?!.*\b[A-J]\b)", text, re.DOTALL)
    return match.group(0) if match else None


def preprocess_options(options: Iterable[str]) -> list[str]:
    """Remove only exact N/A strings, as required by the official evaluator."""
    return [option for option in options if option != "N/A"]


def format_cot_example(example: Mapping[str, Any], including_answer: bool = True) -> str:
    """Official example formatting; test rows never read answer/cot fields."""
    prompt = "Question:\n" + example["question"] + "\nOptions:\n"
    for index, option in enumerate(example["options"]):
        prompt += f"{LETTERS[index]}. {option}\n"
    if including_answer:
        prompt += example["cot_content"].replace(
            "A: Let's think step by step.", "Answer: Let's think step by step."
        ) + "\n\n"
    else:
        prompt += "Answer: Let's think step by step."
    return prompt


def generate_cot_prompt(validation: Iterable[Mapping[str, Any]],
                        question: Mapping[str, Any], initial_prompt: str,
                        k: int = 5) -> str:
    """Apply the official byte-preserving text template, with all k examples."""
    examples = [row for row in validation if row["category"] == question["category"]][:k]
    if len(examples) != k:
        raise ValueError(f"Expected {k} validation examples for {question['category']!r}")
    prompt = initial_prompt.replace("{$}", question["category"]) + "\n"
    for row in examples:
        prompt += format_cot_example(row, including_answer=True)
    return prompt + format_cot_example(question, including_answer=False)


def official_fallback_scores(rows: list[Mapping[str, Any]], seed: int = 12345) -> dict[Any, str]:
    """Return the prediction used by the upstream second scoring pass.

    rows must be in original dataset order, independent of completion order.
    The upstream script sorts categories and calls save_res twice per category.
    Each call consumes a fallback RNG draw for every missing parsed answer.
    Infrastructure failures are absent from the official protocol: callers
    should retain them in the denominator, count them wrong, and label the
    overall run INCOMPLETE rather than claim a complete official score.
    """
    random_source = random.Random(seed)
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    result: dict[Any, str] = {}
    seen: set[Any] = set()
    for row in rows:
        qid = row["question_id"]
        if qid in seen:
            raise ValueError(f"Duplicate question_id: {qid!r}")
        seen.add(qid)
        grouped[row["category"]].append(row)
    for category in sorted(grouped):
        for scoring_pass in range(2):
            for row in grouped[category]:
                prediction = row.get("prediction")
                if not prediction:
                    if not row["options"]:
                        raise ValueError("Cannot randomly score a question without options")
                    prediction = LETTERS[random_source.randint(0, len(row["options"]) - 1)]
                if scoring_pass == 1:
                    result[row["question_id"]] = prediction
    return result
