#!/usr/bin/env python3
"""Keep completed execution evidence separate from later presentation maintenance.

No inference is performed here. Recorded predictions and execution fingerprints
are never rewritten. A compatibility mapping is valid only for the same pinned
methodology, prepared prompts and recorded request parameters.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
EVALUATION_KEYS = (
    "few_shot", "temperature", "max_tokens", "seed", "top_p", "top_k",
    "repetition_penalty", "presence_penalty", "frequency_penalty", "stop",
    "prompt_mode", "native_thinking", "deviations",
)
SOURCE_FILES = (
    "benchmark.py", "official.py", "prepare.py", "config.yaml", "maintenance.py",
    "start.sh", "resume.sh", "setup_client.sh",
)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def canonical_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def configuration_fingerprint(root, cfg):
    frozen = {key: cfg[key] for key in ("model", "dataset", "official", "evaluation", "engine")}
    frozen["prepared_sha256"] = digest(Path(root) / "data/prepared.jsonl")
    return canonical_digest(frozen)


def methodology(root, cfg):
    """Explicit inference/scoring fields, excluding non-inference report metadata."""
    value = {key: cfg[key] for key in ("model", "dataset", "official", "engine", "execution")}
    value["evaluation"] = {key: cfg["evaluation"][key] for key in EVALUATION_KEYS}
    value["prepared_sha256"] = digest(Path(root) / "data/prepared.jsonl")
    return value


def compatible_execution_fingerprint(root, cfg, current_fingerprint):
    """Resolve an explicit maintenance mapping without relabelling old responses."""
    root = Path(root)
    path = root / "provenance/presentation_maintenance.json"
    if not path.exists():
        return current_fingerprint
    mapping = read(path)
    baseline = read(root / "provenance/execution_methodology.json")
    if (mapping.get("current_configuration_fingerprint") != current_fingerprint
            or canonical_digest(methodology(root, cfg)) != baseline.get("methodology_sha256")
            or mapping.get("methodology_sha256") != baseline.get("methodology_sha256")
            or mapping.get("execution_fingerprint") != baseline.get("execution_fingerprint")
            or mapping.get("execution_source_manifest_sha256") != digest(root / "provenance/execution_source_hashes.json")
            or set(cfg["evaluation"]) != set(EVALUATION_KEYS)):
        raise RuntimeError("Configuration differs from the explicitly verified maintenance mapping; use a separate experiment directory")
    return mapping["execution_fingerprint"]


def verify_source_guard(root, source_only=False):
    root = Path(root)
    path = root / "checkpoints/source_code_hashes.json"
    if path.exists():
        for name, expected in read(path)["sha256"].items():
            if digest(root / name) != expected:
                raise RuntimeError(f"Tooling source changed: {name}; the saved source guard must be reviewed before execution")
    if source_only:
        return None
    cfg = read(root / "config.yaml")
    return compatible_execution_fingerprint(root, cfg, configuration_fingerprint(root, cfg))


def rows(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def completed_evidence(root, cfg, execution_fingerprint):
    """Return completion evidence, or None for a genuinely unfinished run."""
    root = Path(root)
    summary_path = root / "results/full/summary.json"
    if not summary_path.exists() or read(summary_path).get("status") != "COMPLETE":
        return None
    summary = read(summary_path)
    baseline_path = root / "provenance/execution_methodology.json"
    if baseline_path.exists():
        baseline = read(baseline_path)
        for name in ("results/full/journal.jsonl", "results/full/predictions.jsonl"):
            expected_hash = baseline.get("raw_artifacts_sha256", {}).get(name)
            if expected_hash and digest(root / name) != expected_hash:
                raise RuntimeError(f"Original completed execution artifact changed: {name}")
    prepared = {row["question_id"]: row for row in rows(root / "data/prepared.jsonl")}
    expected = cfg["dataset"]["expected_test_questions"]
    if len(prepared) != expected or not summary.get("validation_passed"):
        raise RuntimeError("Completed-run evidence has invalid source count or validation state")
    ev = cfg["evaluation"]
    wanted_parameters = {key: ev[key] for key in (
        "temperature", "max_tokens", "seed", "stop", "top_p", "top_k",
        "repetition_penalty", "presence_penalty", "frequency_penalty")}
    wanted_parameters.update(model=cfg["model"]["served_model_name"],
                             chat_template_kwargs={"enable_thinking": False}, n=1, stream=False)
    snapshots = {}
    for name in ("journal.jsonl", "predictions.jsonl"):
        latest = {}
        for row in rows(root / "results/full" / name):
            qid = row["question_id"]
            if qid not in prepared or row.get("fingerprint") != execution_fingerprint:
                raise RuntimeError("Completed result IDs or execution fingerprint do not match")
            status = row.get("status")
            if status not in ("ok", "failed"):
                raise RuntimeError("Completed run contains an unknown request status")
            attempt = row.get("attempts")
            if type(attempt) is not int or not 1 <= attempt <= cfg["execution"]["max_attempts"]:
                raise RuntimeError("Recorded request exceeds its bounded attempt budget")
            previous = latest.get(qid)
            if name == "predictions.jsonl":
                if previous is not None or status != "ok":
                    raise RuntimeError("Completed prediction snapshot contains failed or duplicate records")
            elif previous is not None:
                if (previous.get("status") != "failed" or not previous.get("retryable")
                        or attempt != previous.get("attempts", 0) + 1):
                    raise RuntimeError("Execution journal contains a duplicate success or invalid retry sequence")
            elif attempt != 1:
                raise RuntimeError("Execution journal starts after the first request attempt")
            if (row.get("prompt_sha256") != prepared[qid]["prompt_sha256"]
                    or (status == "ok" and row.get("request_parameters") != wanted_parameters)):
                raise RuntimeError("Recorded prompt or generation settings differ from the current methodology")
            latest[qid] = row
        if set(latest) != set(prepared) or any(row["status"] != "ok" for row in latest.values()):
            raise RuntimeError("Completed run does not cover the exact prepared question ID set")
        snapshots[name] = latest
    for qid, record in snapshots["journal.jsonl"].items():
        prediction = snapshots["predictions.jsonl"][qid]
        for key in ("response", "request_id", "prediction", "prompt_tokens", "completion_tokens", "finish_reason"):
            if record.get(key) != prediction.get(key):
                raise RuntimeError("Prediction snapshot differs from its execution journal")
    if (summary.get("evaluated_questions") != expected or summary.get("failed_questions") != 0
            or summary.get("unattempted_questions") != 0):
        raise RuntimeError("Completed summary counts are inconsistent")
    return {"questions": expected, "execution_fingerprint": execution_fingerprint,
            "inference_scheduled": False}


def capture(root):
    original = read(root / "checkpoints/source_code_hashes.json")
    cfg = read(root / "config.yaml")
    execution_fingerprint = read(root / "checkpoints/full.json")["fingerprint"]
    evidence = completed_evidence(root, cfg, execution_fingerprint)
    if evidence is None:
        raise RuntimeError("Presentation maintenance requires a completed benchmark")
    execution_path = root / "provenance/execution_source_hashes.json"
    original_manifest = {"kind": "original_execution_source_digests", "frozen_at": original["frozen_at"],
                         "sha256": original["sha256"], "execution_fingerprint": execution_fingerprint,
                         "note": "Original execution digests preserved unchanged. Later tooling maintenance did not execute these responses again."}
    if execution_path.exists() and read(execution_path) != original_manifest:
        raise RuntimeError("An original execution manifest already exists with different evidence")
    baseline_path = root / "provenance/execution_methodology.json"
    value = methodology(root, cfg)
    baseline = {"execution_fingerprint": execution_fingerprint, "methodology": value,
                "methodology_sha256": canonical_digest(value), "completed_evidence": evidence,
                "raw_artifacts_sha256": {str(path.relative_to(root)): digest(path)
                    for pattern in ("results/*/journal.jsonl", "results/*/predictions.jsonl")
                    for path in sorted(root.glob(pattern))}}
    if baseline_path.exists() and read(baseline_path) != baseline:
        raise RuntimeError("Original methodology evidence already exists and differs")
    write(execution_path, original_manifest)
    write(baseline_path, baseline)
    print("Original execution digests and methodology captured; existing artifacts unchanged.")


def finalize(root):
    baseline = read(root / "provenance/execution_methodology.json")
    cfg = read(root / "config.yaml")
    if (canonical_digest(methodology(root, cfg)) != baseline["methodology_sha256"]
            or set(cfg["evaluation"]) != set(EVALUATION_KEYS)):
        raise RuntimeError("Inference methodology changed; presentation maintenance cannot adopt these artifacts")
    for name, expected in baseline["raw_artifacts_sha256"].items():
        if digest(root / name) != expected:
            raise RuntimeError(f"Original execution artifact changed: {name}")
    timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
    mapping = {"kind": "presentation_only_post_execution_maintenance", "recorded_at_utc": timestamp,
               "execution_fingerprint": baseline["execution_fingerprint"],
               "current_configuration_fingerprint": configuration_fingerprint(root, cfg),
               "methodology_sha256": baseline["methodology_sha256"],
               "execution_source_manifest_sha256": digest(root / "provenance/execution_source_hashes.json"),
               "note": "Original recorded fingerprints, responses, generation parameters and measured performance remain unchanged. Current tooling differs only in reporting and presentation metadata; it was not the tooling used to execute the recorded run."}
    write(root / "provenance/presentation_maintenance.json", mapping)
    write(root / "checkpoints/source_code_hashes.json", {
        "frozen_at": timestamp, "kind": "current_post_execution_tooling_guard",
        "sha256": {name: digest(root / name) for name in SOURCE_FILES},
        "execution_source_manifest": "provenance/execution_source_hashes.json",
        "note": "Current tooling guard established after execution; original execution digests are preserved separately."})
    print("Presentation maintenance mapping finalized; original execution fingerprints retained.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("capture", "finalize", "source-check", "check", "completed"))
    args = parser.parse_args()
    (ROOT / "checkpoints").mkdir(exist_ok=True)
    with (ROOT / "checkpoints/run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another benchmark process holds the project lock; no maintenance performed")
        if args.command == "capture":
            capture(ROOT)
        elif args.command == "finalize":
            finalize(ROOT)
        elif args.command == "source-check":
            verify_source_guard(ROOT, source_only=True)
        else:
            execution_fingerprint = verify_source_guard(ROOT)
            if args.command == "completed":
                evidence = completed_evidence(ROOT, read(ROOT / "config.yaml"), execution_fingerprint)
                if evidence is None:
                    return 3
                print(json.dumps(evidence))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
