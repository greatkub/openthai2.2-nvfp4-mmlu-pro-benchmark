#!/usr/bin/env python3
"""Download, pin, validate and render MMLU-Pro without model inference.

Requires PyArrow in an isolated environment. Nothing is installed system-wide.
All prompts are rendered before any test-set accuracy is available.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.error
import urllib.request

from official import (CATEGORIES, DATASET_REVISION, OFFICIAL_REVISION,
                      generate_cot_prompt, preprocess_options)

DATASET_REPO = "TIGER-Lab/MMLU-Pro"
OFFICIAL_REPO = "TIGER-AI-Lab/MMLU-Pro"
EXPECTED_SIZES = {"test": 12032, "validation": 70}
# SHA256 pins from the exact revision URLs, independently downloaded on 2026-12-23.
# Never silently accept altered cached sources or regenerate their trust baseline.
SOURCE_SHA256 = {
    "evaluate_from_local.py": "d0a4ae51b80efa8f99713a21253ad5542913ef2ac9915e95d40c8a62174e9401",
    "cot_prompt_lib/initial_prompt.txt": "d7337806b4d84eef7a86bcb20bf3d64b65e72736c1603e16d08cadebac436f0a",
    "LICENSE": "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
    "test": "0e24a191921c2f453518a537a8b2117bd137e7714d4ef1565e9ba06c1ecb9ad8",
    "validation": "139423c23722e480c807ac4a191409a710cfce4eba744c1d641cf88e730e2078",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_jsonl(path: Path, rows: list[dict]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return sha256_file(path)


@contextmanager
def file_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield
        fcntl.flock(stream, fcntl.LOCK_UN)


def fetch(url: str, destination: Path, offline: bool = False, expected_sha256: str | None = None) -> dict:
    """Download pinned sources atomically; cache always accompanied by hash."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        if offline:
            raise RuntimeError(f"Offline source is missing: {destination}")
        failure = None
        for attempt in range(3):
            temporary = destination.with_name(destination.name + ".part")
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "independent-mmlu-pro-benchmark/1.0"})
                with urllib.request.urlopen(request, timeout=180) as response, temporary.open("wb") as stream:
                    while chunk := response.read(1024 * 1024):
                        stream.write(chunk)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, destination)
                failure = None
                break
            except (OSError, urllib.error.URLError) as error:
                failure = error
                if temporary.exists():
                    temporary.unlink()
                if attempt < 2:
                    time.sleep(2 ** attempt)
        if failure:
            raise RuntimeError(f"Failed to download {url}: {failure}") from failure
    actual_sha256 = sha256_file(destination)
    if expected_sha256 and actual_sha256 != expected_sha256:
        raise ValueError(f"Source checksum mismatch: {destination}; expected {expected_sha256}, got {actual_sha256}")
    return {"url": url, "path": str(destination), "sha256": actual_sha256,
            "bytes": destination.stat().st_size}


def validate_split(rows: list[dict], split: str) -> None:
    if len(rows) != EXPECTED_SIZES[split]:
        raise ValueError(f"Unexpected {split} size: {len(rows)} != {EXPECTED_SIZES[split]}")
    identifiers = [row["question_id"] for row in rows]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError(f"Duplicate question IDs in {split}")
    categories = set(row["category"] for row in rows)
    if categories != set(CATEGORIES):
        raise ValueError(f"Unexpected {split} categories: {sorted(categories)}")
    if split == "validation" and set(Counter(row["category"] for row in rows).values()) != {5}:
        raise ValueError("Validation must contain exactly five demonstrations per category")
    for row in rows:
        if not isinstance(row["question"], str) or not row["question"]:
            raise ValueError("Missing question text")
        options = row["options"]
        index = row["answer_index"]
        if not 0 <= index < len(options) or row["answer"] != chr(65 + index):
            raise ValueError(f"Inconsistent answer in {split} {row['question_id']}")
        if not 1 <= len(preprocess_options(options)) <= 10:
            raise ValueError(f"Unexpected option count in {split} {row['question_id']}")


def prepare(root: Path, offline: bool = False) -> dict:
    try:
        import pyarrow
        import pyarrow.parquet as parquet
    except ImportError as error:
        raise RuntimeError("PyArrow is required. Run setup.sh in the isolated environment; no global install is needed.") from error
    references = root / "references"
    data = root / "data"
    checkpoints = root / "checkpoints"
    with file_lock(checkpoints / "preparation.lock"):
        sources = {}
        for name in ("evaluate_from_local.py", "cot_prompt_lib/initial_prompt.txt", "LICENSE"):
            url = f"https://raw.githubusercontent.com/{OFFICIAL_REPO}/{OFFICIAL_REVISION}/{name}"
            sources[name] = fetch(url, references / name, offline=offline, expected_sha256=SOURCE_SHA256[name])
        raw_splits = {}
        for split in ("test", "validation"):
            filename = f"{split}-00000-of-00001.parquet"
            url = f"https://huggingface.co/datasets/{DATASET_REPO}/resolve/{DATASET_REVISION}/data/{filename}"
            destination = data / "source" / DATASET_REVISION / filename
            sources[split] = fetch(url, destination, offline=offline, expected_sha256=SOURCE_SHA256[split])
            rows = parquet.read_table(destination).to_pylist()
            validate_split(rows, split)
            raw_splits[split] = rows
        initial_prompt = (references / "cot_prompt_lib/initial_prompt.txt").read_text(encoding="utf-8")
        validation = [dict(row, options=preprocess_options(row["options"])) for row in raw_splits["validation"]]
        prepared = []
        prompt_hashes = {}
        for ordinal, original in enumerate(raw_splits["test"]):
            row = {key: original[key] for key in ("question_id", "category", "question", "answer_index", "answer")}
            row["options"] = preprocess_options(original["options"])
            row["dataset_order"] = ordinal
            row["few_shot_count"] = 5
            # Deliberately pass no test answer or cot_content to the renderer.
            question_for_prompt = {key: row[key] for key in ("category", "question", "options")}
            row["prompt"] = generate_cot_prompt(validation, question_for_prompt, initial_prompt, k=5)
            row["prompt_sha256"] = hashlib.sha256(row["prompt"].encode("utf-8")).hexdigest()
            prompt_hashes[str(row["question_id"])] = row["prompt_sha256"]
            prepared.append(row)
        data_hashes = {
            "test.jsonl": write_jsonl(data / "test.jsonl", raw_splits["test"]),
            "validation.jsonl": write_jsonl(data / "validation.jsonl", raw_splits["validation"]),
            "prepared.jsonl": write_jsonl(data / "prepared.jsonl", prepared),
        }
        record = {
            "dataset": {"repository": DATASET_REPO, "revision": DATASET_REVISION,
                        "test_count": len(prepared), "validation_count": len(validation),
                        "category_counts": dict(sorted(Counter(row["category"] for row in prepared).items())),
                        "source_files": {key: sources[key] for key in ("test", "validation")},
                        "derived_files_sha256": data_hashes},
            "methodology": {
                "official_repository": f"https://github.com/{OFFICIAL_REPO}",
                "official_revision": OFFICIAL_REVISION,
                "reference_files": {key: value for key, value in sources.items() if key not in ("test", "validation")},
                "shots": 5, "demonstrations": "first five validation examples for the same category in original dataset order",
                "prompt_mode": "raw completion; no chat template", "stop": ["Question:"],
                "temperature": 0, "max_tokens": 2048, "seed": 12345,
                "initial_prompt_text": initial_prompt,
                "answer_extraction": "exact three-stage regex from pinned evaluate_from_local.py",
                "fallback": "Python Random(12345), two scoring passes per sorted category in original row order; report second pass",
                "deviations": [
                    "All five demonstrations are retained. The official local evaluator reduces demonstrations until the prompt is shorter than 2048 tokens under a 4096-token context. This project requires a larger engine context and never truncates questions.",
                    "Client supplies an explicit generation seed in addition to the official Python fallback seed.",
                    "Client uses asynchronous loopback requests and durable checkpoints instead of one in-process category batch; generation and extraction settings are unchanged.",
                    "Official script adds 0.000001 to aggregate denominator; exact correct/total accuracy is reported separately without this epsilon.",
                ],
            },
            "preparation": {"completed_at_utc": datetime.now(timezone.utc).isoformat(),
                            "python": sys.version, "pyarrow": pyarrow.__version__,
                            "prompt_count": len(prompt_hashes), "prompt_sha256_by_question_id": prompt_hashes,
                            "no_test_answers_rendered": True},
        }
        with file_lock(checkpoints / "provenance.lock"):
            path = checkpoints / "provenance.json"
            provenance = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            provenance.update(record)
            atomic_json(path, provenance)
        print(json.dumps({"prepared": len(prepared), "category_counts": record["dataset"]["category_counts"],
                          "prepared_sha256": data_hashes["prepared.jsonl"], "provenance": str(checkpoints / "provenance.json")}, indent=2))
        return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--offline", action="store_true", help="Use already downloaded pinned files only")
    args = parser.parse_args()
    prepare(args.root.resolve(), args.offline)


if __name__ == "__main__":
    main()
