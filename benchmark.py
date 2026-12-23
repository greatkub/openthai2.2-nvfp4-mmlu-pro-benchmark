#!/usr/bin/env python3
"""Local, resumable MMLU-Pro evaluator. Python standard library only.

No external inference API, no accuracy-based retries, no question filtering.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import contextlib
import csv
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
STOP = threading.Event()
CSV_FIELDS = ["timestamp", "phase", "concurrency", "elapsed_seconds", "completed", "failed", "prompt_tokens", "completion_tokens", "input_tokens_per_second", "output_tokens_per_second", "unified_memory_used_bytes", "unified_memory_available_bytes", "gpu_utilization_percent"]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def append_jsonl(path, value):
    with Path(path).open("a", encoding="utf-8") as f:
        f.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_json(path, default=None):
    return json.loads(Path(path).read_text()) if Path(path).exists() else default


def load_jsonl(path, repair=False):
    path = Path(path)
    if not path.exists():
        return []
    rows, good_bytes = [], 0
    raw = path.read_bytes()
    lines = raw.splitlines(keepends=True)
    for i, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
            good_bytes += len(line)
        except (ValueError, UnicodeDecodeError):
            if repair and i == len(lines) - 1 and not line.endswith(b"\n"):
                with path.open("r+b") as f:
                    f.truncate(good_bytes)
                append_jsonl(ROOT / "logs/errors.jsonl", {"timestamp": now(), "event": "repaired_torn_last_record", "path": str(path)})
            else:
                raise RuntimeError(f"Corrupt journal {path}, line {i+1}; refusing silent data loss")
    if repair and rows and raw and not raw.endswith(b"\n") and good_bytes == len(raw):
        with path.open("ab") as f:
            f.write(b"\n")
    return rows


def memory():
    values = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, rest = line.split(":", 1)
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            values[key] = int(rest.split()[0]) * 1024
    return {"total_bytes": values["MemTotal"], "available_bytes": values["MemAvailable"], "used_bytes": values["MemTotal"] - values["MemAvailable"], "swap_used_bytes": values["SwapTotal"] - values["SwapFree"]}


def gpu():
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,utilization.gpu,temperature.gpu,power.draw", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
        if p.returncode:
            return {"error": p.stderr.strip() or p.stdout.strip()}
        row = next(csv.reader(p.stdout.splitlines()))
        def number(s):
            try:
                return float(s.strip())
            except ValueError:
                return None
        return {"name": row[0].strip(), "driver_version": row[1].strip(), "utilization_percent": number(row[2]), "temperature_c": number(row[3]), "power_watts": number(row[4])}
    except (OSError, subprocess.TimeoutExpired, StopIteration) as e:
        return {"error": str(e)}


def config():
    # JSON is a YAML 1.2 subset; avoids environment-dependent YAML parsers.
    cfg = read_json(ROOT / "config.yaml")
    if not cfg:
        raise RuntimeError("Missing config.yaml")
    url = urllib.parse.urlparse(cfg["engine"]["endpoint"])
    if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise RuntimeError("Inference endpoint must be loopback")
    if (cfg["evaluation"]["temperature"], cfg["evaluation"]["max_tokens"], cfg["evaluation"]["seed"], cfg["evaluation"]["few_shot"]) != (0, 2048, 12345, 5):
        raise RuntimeError("Primary benchmark settings changed; create a separate named experiment")
    return cfg


class RequestFailure(Exception):
    def __init__(self, message, retryable=False, oom=False):
        super().__init__(message)
        self.retryable, self.oom = retryable, oom


class Client:
    def __init__(self, cfg):
        self.cfg = cfg
        self.base = cfg["engine"]["endpoint"].rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, path, payload=None, timeout=30):
        req = urllib.request.Request(self.base + path, data=None if payload is None else json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=timeout) as r:
                response = json.load(r)
                if not isinstance(response, dict):
                    raise ValueError("Inference response JSON must be an object")
                return response
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:4000]
            oom = any(s in body.lower() for s in ("out of memory", "outofmemory", "cuda error: memory"))
            raise RequestFailure(f"HTTP {e.code}: {body}", e.code in (408, 429, 500, 502, 503, 504), oom) from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError, UnicodeDecodeError) as e:
            raise RequestFailure(str(e), retryable=True) from e

    def complete(self, prompt):
        ev = self.cfg["evaluation"]
        payload = {"model": self.cfg["model"]["served_model_name"], "messages": [{"role": "user", "content": prompt}], "chat_template_kwargs": {"enable_thinking": False}, "temperature": ev["temperature"], "max_tokens": ev["max_tokens"], "seed": ev["seed"], "stop": ev["stop"], "top_p": ev["top_p"], "top_k": ev["top_k"], "repetition_penalty": ev["repetition_penalty"], "presence_penalty": ev["presence_penalty"], "frequency_penalty": ev["frequency_penalty"], "n": 1, "stream": False}
        start = time.monotonic()
        r = self.request("/v1/chat/completions", payload, timeout=self.cfg["execution"]["request_timeout_seconds"])
        latency = time.monotonic() - start
        if r.get("model") != payload["model"] or len(r.get("choices", [])) != 1:
            raise RequestFailure("Unexpected model or choice count in inference response")
        c, usage = r["choices"][0], r.get("usage", {})
        message = c.get("message", {})
        text = message.get("content")
        if not isinstance(text, str) or not all(isinstance(usage.get(k), int) for k in ("prompt_tokens", "completion_tokens")):
            raise RequestFailure("Missing text or measured token usage in response")
        if c.get("finish_reason") not in ("stop", "length"):
            raise RequestFailure(f"Unexpected finish reason: {c.get('finish_reason')}")
        return {"response": text, "reasoning": message.get("reasoning", message.get("reasoning_content")), "finish_reason": c.get("finish_reason"), "prompt_tokens": usage["prompt_tokens"], "completion_tokens": usage["completion_tokens"], "latency_seconds": latency, "request_id": r.get("id"), "usage": usage, "chat_template_kwargs": {"enable_thinking": False}, "request_parameters": {key: value for key, value in payload.items() if key != "messages"}}


def prepared_rows():
    rows = load_jsonl(ROOT / "data/prepared.jsonl")
    if not rows:
        raise RuntimeError("Prepared data missing. Run setup.sh / prepare.py first")
    return rows


def fingerprint(cfg):
    frozen = {k: cfg[k] for k in ("model", "dataset", "official", "evaluation", "engine")}
    frozen["prepared_sha256"] = hashlib.sha256((ROOT / "data/prepared.jsonl").read_bytes()).hexdigest()
    current = hashlib.sha256(json.dumps(frozen, sort_keys=True).encode()).hexdigest()
    from maintenance import compatible_execution_fingerprint
    return compatible_execution_fingerprint(ROOT, cfg, current)


def select_rows(rows, count, seed):
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["category"]].append(r)
    rng = random.Random(seed)
    wanted = {r["question_id"] for cat in sorted(groups) for r in rng.sample(groups[cat], count)}
    return [r for r in rows if r["question_id"] in wanted]


def write_csv(path, rows, fields):
    temp = Path(str(path) + ".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(temp, path)


def score(cfg, source_rows, records, phase, elapsed, performance, status="RUNNING", valid=False):
    from official import official_fallback_scores
    byid = {r["question_id"]: r for r in source_rows}
    ordered = []
    for src in source_rows:
        if src["question_id"] in records:
            r = dict(records[src["question_id"]])
            r.update({"answer_index": src["answer_index"], "options": src["options"], "category": src["category"]})
            ordered.append(r)
    official = official_fallback_scores([r for r in ordered if r["status"] == "ok"], seed=cfg["evaluation"]["seed"])
    # Official fallback does not exist for an infrastructure failure.
    for r in ordered:
        value = official.get(r["question_id"])
        if isinstance(value, dict):
            value = value.get("official_prediction", value.get("prediction"))
        r["official_prediction"] = value
        r["official_correct"] = r["status"] == "ok" and value == chr(65 + r["answer_index"])
        r["strict_correct"] = r["status"] == "ok" and r.get("prediction") == chr(65 + r["answer_index"])
    categories = []
    for cat in sorted({r["category"] for r in source_rows}):
        sr = [r for r in source_rows if r["category"] == cat]
        rr = [r for r in ordered if r["category"] == cat]
        evaluated = sum(r["status"] == "ok" for r in rr)
        failed = sum(r["status"] == "failed" for r in rr)
        strict = sum(r["strict_correct"] for r in rr)
        off = sum(r["official_correct"] for r in rr)
        categories.append({"category": cat, "expected_questions": len(sr), "evaluated_questions": evaluated, "failed_questions": failed, "strict_correct": strict, "official_correct": off, "invalid_answers": sum(r.get("invalid", False) for r in rr), "truncated_answers": sum(r.get("truncated", False) for r in rr), "strict_accuracy": strict / len(sr), "official_accuracy": off / len(sr)})
    expected = len(source_rows)
    evaluated = sum(r["status"] == "ok" for r in ordered)
    failed = sum(r["status"] == "failed" for r in ordered)
    strict = sum(r["strict_correct"] for r in ordered)
    off = sum(r["official_correct"] for r in ordered)
    complete = evaluated == expected and failed == 0
    out_tokens = sum(r.get("completion_tokens", 0) for r in ordered)
    in_tokens = sum(r.get("prompt_tokens", 0) for r in ordered)
    latencies = [r["latency_seconds"] for r in ordered if r.get("latency_seconds") is not None]
    lengths = [r.get("completion_tokens", 0) for r in ordered if r["status"] == "ok"]
    perf = performance or {}
    effective = elapsed or 0
    result = {"generated_at": now(), "phase": phase, "preliminary": phase != "full" or not complete, "status": status, "validation_passed": valid, "expected_questions": expected, "evaluated_questions": evaluated, "failed_questions": failed, "unattempted_questions": expected - evaluated - failed, "strict_correct": strict, "official_correct": off, "strict_incorrect": expected - strict, "official_incorrect": expected - off, "strict_accuracy": strict / expected if evaluated else None, "official_accuracy": off / expected if evaluated else None, "official_original_epsilon_score": off / (expected + 0.000001) if evaluated else None, "score_denominator": expected, "running_strict_accuracy": strict / evaluated if evaluated else None, "invalid_answers": sum(r.get("invalid", False) for r in ordered), "truncated_answers": sum(r.get("truncated", False) for r in ordered), "invalid_answer_rate": sum(r.get("invalid", False) for r in ordered) / expected, "average_generated_tokens": statistics.mean(lengths) if lengths else None, "output_token_distribution": {"min": min(lengths) if lengths else None, "median": statistics.median(lengths) if lengths else None, "p95": sorted(lengths)[min(len(lengths)-1, int(.95*len(lengths)))] if lengths else None, "max": max(lengths) if lengths else None}, "average_latency_seconds": statistics.mean(latencies) if latencies else None, "prompt_tokens": in_tokens, "completion_tokens": out_tokens, "elapsed_seconds": effective, "input_tokens_per_second": perf.get("input_tokens_per_second"), "output_tokens_per_second": perf.get("output_tokens_per_second"), "peak_unified_memory_bytes": perf.get("peak_unified_memory_bytes"), "mean_gpu_utilization": perf.get("mean_gpu_utilization"), "categories": categories, "deviations": cfg["evaluation"]["deviations"], "memory_metric": "Host unified memory in use = MemTotal - MemAvailable; includes all workloads, excludes reclaimable cache. GPU memory accounting is unsupported on GB10.", "throughput_metric": "Successful request-reported logical prompt/generated tokens divided by measured active phase wall time; cached input tokens are included in logical input throughput.", "official_fallback_note": "Sorted categories, dataset row order, two seeded random fallback scoring passes per category. Partial fallback values are provisional until the category is complete. Infrastructure failures do not receive random guesses."}
    return result, categories, ordered


class Telemetry:
    def __init__(self, cfg, phase, concurrency, prior=None):
        self.cfg, self.phase, self.concurrency = cfg, phase, concurrency
        self.started = time.monotonic()
        prior = prior or {}
        self.previous_elapsed = prior.get("active_elapsed_seconds", 0)
        self.input_tokens = prior.get("prompt_tokens", 0)
        self.output_tokens = prior.get("completion_tokens", 0)
        self.completed = prior.get("completed", 0)
        self.failed = prior.get("failed", 0)
        self.peak = prior.get("peak_unified_memory_bytes", 0)
        self.util_sum = prior.get("gpu_utilization_sum", 0)
        self.util_count = prior.get("gpu_utilization_samples", 0)
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join(timeout=10)
        self.sample()

    def snapshot(self):
        elapsed = self.previous_elapsed + time.monotonic() - self.started
        return {"active_elapsed_seconds": elapsed, "prompt_tokens": self.input_tokens, "completion_tokens": self.output_tokens, "completed": self.completed, "failed": self.failed, "input_tokens_per_second": self.input_tokens / elapsed if elapsed else None, "output_tokens_per_second": self.output_tokens / elapsed if elapsed else None, "peak_unified_memory_bytes": self.peak or None, "mean_gpu_utilization": self.util_sum / self.util_count if self.util_count else None, "gpu_utilization_sum": self.util_sum, "gpu_utilization_samples": self.util_count}

    def sample(self):
        mem, g = memory(), gpu()
        self.peak = max(self.peak, mem["used_bytes"])
        util = g.get("utilization_percent")
        if util is not None:
            self.util_sum += util
            self.util_count += 1
        s = self.snapshot()
        telemetry = {"timestamp": now(), "phase": self.phase, "concurrency": self.concurrency, "memory": mem, "gpu": g, **s}
        atomic_json(ROOT / "checkpoints/telemetry.json", telemetry)
        append_jsonl(ROOT / "logs/performance.jsonl", telemetry)
        row = {"timestamp": telemetry["timestamp"], "phase": self.phase, "concurrency": self.concurrency, "elapsed_seconds": s["active_elapsed_seconds"], "completed": self.completed, "failed": self.failed, "prompt_tokens": self.input_tokens, "completion_tokens": self.output_tokens, "input_tokens_per_second": s["input_tokens_per_second"], "output_tokens_per_second": s["output_tokens_per_second"], "unified_memory_used_bytes": mem["used_bytes"], "unified_memory_available_bytes": mem["available_bytes"], "gpu_utilization_percent": util}
        path = ROOT / "results/performance.csv"
        exists = path.exists()
        with path.open("a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            if not exists:
                writer.writeheader()
            writer.writerow(row)

    def run(self):
        while not self.done.is_set():
            try:
                self.sample()
            except Exception as e:
                append_jsonl(ROOT / "logs/errors.jsonl", {"timestamp": now(), "event": "telemetry_error", "error": str(e)})
            self.done.wait(self.cfg["execution"]["telemetry_interval_seconds"])


def run_question(client, src, phase, concurrency, attempt):
    from official import extract_answer
    start = now()
    base = {"question_id": src["question_id"], "category": src["category"], "answer_index": src["answer_index"], "prompt_sha256": hashlib.sha256(src["prompt"].encode()).hexdigest(), "phase": phase, "concurrency": concurrency, "attempts": attempt, "started_at": start}
    try:
        r = client.complete(src["prompt"])
        pred = extract_answer(r["response"])
        # Keep official parser's out-of-range letters; they are incorrect and explicitly invalid.
        invalid = pred is None or pred not in "ABCDEFGHIJ"[:len(src["options"]) ]
        return {**base, **r, "status": "ok", "prediction": pred, "invalid": invalid, "truncated": r["finish_reason"] == "length", "native_thinking_tag_present": bool(r.get("reasoning")) or "<think>" in r["response"] or "<analysis>" in r["response"], "ended_at": now()}
    except RequestFailure as e:
        return {**base, "status": "failed", "prediction": None, "invalid": False, "truncated": False, "error": str(e), "retryable": e.retryable, "oom": e.oom, "ended_at": now()}


def create_reports(phase=None):
    args = [sys.executable, str(ROOT / "generate_report.py"), "--project", str(ROOT)]
    if phase:
        args += ["--phase", phase]
    with (ROOT / "logs/report.log").open("a") as f:
        p = subprocess.run(args, stdout=f, stderr=f)
    if p.returncode:
        append_jsonl(ROOT / "logs/errors.jsonl", {"timestamp": now(), "event": "report_generation_failed", "returncode": p.returncode})


def phase_run(cfg, rows, phase, concurrency, run_fingerprint, seed_records=None, validation_passed=False):
    phase_dir = ROOT / "results" / phase
    phase_dir.mkdir(exist_ok=True)
    journal = phase_dir / "journal.jsonl"
    fields = ["category", "expected_questions", "evaluated_questions", "failed_questions", "strict_correct", "official_correct", "invalid_answers", "truncated_answers", "strict_accuracy", "official_accuracy"]

    def publish(summary, categories, ordered):
        # The journal is primary; these unique-record snapshots are replaced
        # atomically after each completed batch, including after interruption.
        targets = [phase_dir]
        if phase in ("quick", "full"):
            targets.append(ROOT / "results")
        for target in targets:
            predictions = target / "predictions.jsonl"
            temporary = predictions.with_name(predictions.name + f".{os.getpid()}.tmp")
            with temporary.open("w", encoding="utf-8") as stream:
                for record in ordered:
                    stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, predictions)
            write_csv(target / "category_scores.csv", categories, fields)
            # Write the summary last, after its corresponding result snapshots.
            atomic_json(target / "summary.json", summary)

    meta_path = ROOT / "checkpoints" / f"{phase}.json"
    prior = read_json(meta_path, {})
    if prior and prior.get("fingerprint") != run_fingerprint:
        raise RuntimeError(f"Refusing incompatible checkpoint for {phase}")
    source_byid = {r["question_id"]: r for r in rows}
    if len(source_byid) != len(rows):
        raise RuntimeError("Duplicate source question IDs")
    expected_ids = set(source_byid)
    records, attempts = {}, load_jsonl(journal, repair=True)
    for record in attempts:
        qid = record["question_id"]
        if qid not in source_byid:
            raise RuntimeError(f"Unknown question ID {qid} in {phase} checkpoint")
        if record.get("fingerprint") != run_fingerprint or record.get("prompt_sha256") != hashlib.sha256(source_byid[qid]["prompt"].encode()).hexdigest():
            raise RuntimeError(f"Mismatched result provenance for question {qid}")
        if record.get("status") not in ("ok", "failed"):
            raise RuntimeError(f"Unknown result status for question {qid}")
        if qid in records:
            previous = records[qid]
            if previous["status"] == "ok" or record.get("attempts", 0) != previous.get("attempts", 0) + 1:
                raise RuntimeError(f"Duplicate successful result or invalid attempt sequence for question {qid}")
        records[qid] = record
    saved_summary = read_json(phase_dir / "summary.json", {})
    saved_predictions = load_jsonl(phase_dir / "predictions.jsonl")
    if (len(records) == len(rows) and all(r["status"] == "ok" for r in records.values())
            and saved_summary.get("status") == "COMPLETE"
            and len(saved_predictions) == len(rows)
            and {r["question_id"] for r in saved_predictions} == expected_ids):
        categories = saved_summary.get("categories", [])
        publish(saved_summary, categories, saved_predictions)
        return saved_summary, saved_predictions

    # Persist reused wall time before copying records: even an all-reused phase,
    # or interruption during seeding, must retain the measured quick-phase cost.
    eligible_seeds = [r for r in (seed_records or []) if r["question_id"] in expected_ids and r["status"] == "ok"]
    reused_elapsed = prior.get("reused_quick_elapsed_seconds", 0)
    if not reused_elapsed and (any(r.get("reused_from_phase") == "quick" for r in records.values())
                              or any(r.get("phase") == "quick" for r in eligible_seeds)):
        reused_elapsed = read_json(ROOT / "results/quick/summary.json", {}).get("elapsed_seconds", 0)
    concurrency = int(prior.get("concurrency", concurrency))
    if concurrency < 1:
        raise RuntimeError("Invalid saved concurrency")
    # A crash after recording an OOM but before writing the batch checkpoint must
    # still resume at a reduced concurrency.
    for record in attempts:
        if record.get("oom"):
            concurrency = min(concurrency, max(1, int(record.get("concurrency", concurrency)) // 2))
    atomic_json(meta_path, {**prior, "fingerprint": run_fingerprint, "concurrency": concurrency,
                           "reused_quick_elapsed_seconds": reused_elapsed, "updated_at": now()})
    for record in eligible_seeds:
        qid = record["question_id"]
        if qid in records:
            continue
        if record.get("fingerprint") != run_fingerprint or record.get("prompt_sha256") != hashlib.sha256(source_byid[qid]["prompt"].encode()).hexdigest():
            raise RuntimeError(f"Mismatched reused result provenance for question {qid}")
        reused = {**record, "reused_from_phase": record["phase"], "phase": phase,
                  "phase_active_elapsed_seconds": 0.0}
        append_jsonl(journal, reused)
        attempts.append(reused)
        records[qid] = reused
    client = Client(cfg)
    pending = [r for r in rows if r["question_id"] not in records or (records[r["question_id"]]["status"] == "failed" and records[r["question_id"]].get("retryable") and records[r["question_id"]].get("attempts", 0) < cfg["execution"]["max_attempts"])]

    # The journal is authoritative for counters after a crash between append and
    # batch checkpoint. Downtime is excluded; active elapsed is recovered only
    # from durable measured monotonic milestones, never inferred from wall time.
    local_attempts = [r for r in attempts if not r.get("reused_from_phase")]
    prior_perf = dict(prior.get("performance", {}))
    journal_elapsed = max((r.get("phase_active_elapsed_seconds", 0) for r in local_attempts), default=0)
    prior_perf["active_elapsed_seconds"] = max(prior_perf.get("active_elapsed_seconds", 0), journal_elapsed)
    prior_perf["prompt_tokens"] = sum(r.get("prompt_tokens", 0) for r in local_attempts if r["status"] == "ok")
    prior_perf["completion_tokens"] = sum(r.get("completion_tokens", 0) for r in local_attempts if r["status"] == "ok")
    prior_perf["completed"] = sum(r["status"] == "ok" for r in local_attempts)
    prior_perf["failed"] = sum(r["status"] == "failed" for r in local_attempts)
    elapsed_recovery_exact = not any("phase_active_elapsed_seconds" not in r for r in local_attempts)
    written_count = len(records)
    with Telemetry(cfg, phase, concurrency, prior_perf) as telemetry:
        initial_perf = telemetry.snapshot()
        initial_elapsed = initial_perf["active_elapsed_seconds"] + reused_elapsed
        initial_summary, initial_categories, initial_records = score(
            cfg, rows, records, phase, initial_elapsed, initial_perf, valid=validation_passed)
        initial_summary["infrastructure_failed_attempts"] = initial_perf["failed"]
        publish(initial_summary, initial_categories, initial_records)
        atomic_json(ROOT / "checkpoints/progress.json", {
            "timestamp": now(), "pid": os.getpid(), "phase": phase, "status": "RUNNING",
            "concurrency": concurrency, "completed": initial_summary["evaluated_questions"],
            "failed": initial_summary["failed_questions"], "expected": len(rows),
            "running_accuracy": initial_summary["running_strict_accuracy"],
            "elapsed_seconds": initial_elapsed, "eta_seconds": None, "fingerprint": run_fingerprint})
        while pending and not STOP.is_set():
            mem = memory()
            if mem["available_bytes"] < cfg["execution"]["minimum_available_memory_gib"] * 1024**3 and concurrency > 1:
                concurrency = max(1, concurrency // 2)
                append_jsonl(ROOT / "logs/errors.jsonl", {"timestamp": now(), "event": "memory_headroom_concurrency_reduction", "phase": phase, "concurrency": concurrency, "available_bytes": mem["available_bytes"]})
            telemetry.concurrency = concurrency
            batch, pending = pending[:concurrency], pending[concurrency:]
            retry_rows, had_oom = [], False
            with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
                futures = {pool.submit(run_question, client, src, phase, concurrency, records.get(src["question_id"], {}).get("attempts", 0)+1): src for src in batch}
                for future in concurrent.futures.as_completed(futures):
                    src, result = futures[future], future.result()
                    result["fingerprint"] = run_fingerprint
                    result["phase_active_elapsed_seconds"] = telemetry.snapshot()["active_elapsed_seconds"]
                    append_jsonl(journal, result)
                    attempts.append(result)
                    records[result["question_id"]] = result
                    if result["status"] == "ok":
                        telemetry.completed += 1
                        telemetry.input_tokens += result["prompt_tokens"]
                        telemetry.output_tokens += result["completion_tokens"]
                    else:
                        telemetry.failed += 1
                        append_jsonl(ROOT / "logs/errors.jsonl", result)
                        had_oom |= result.get("oom", False)
                        if result.get("retryable") and result["attempts"] < cfg["execution"]["max_attempts"]:
                            retry_rows.append(src)
            if had_oom:
                concurrency = max(1, concurrency // 2)
                append_jsonl(ROOT / "logs/errors.jsonl", {"timestamp": now(), "event": "oom_concurrency_reduction", "phase": phase, "concurrency": concurrency})
                try:
                    client.request("/health", timeout=10)
                except RequestFailure:
                    # Restart only the labeled project-owned server, never another workload.
                    with (ROOT / "logs/engine_recovery.log").open("a") as recovery_log:
                        start_result = subprocess.run([str(ROOT / "engine.sh"), "start"], stdout=recovery_log, stderr=recovery_log, timeout=120)
                        if start_result.returncode == 0:
                            subprocess.run([str(ROOT / "engine.sh"), "wait"], stdout=recovery_log, stderr=recovery_log, timeout=3700)
            if retry_rows:
                # Infrastructure retries only. Wrong/invalid/truncated successful
                # responses never enter this path.
                STOP.wait(min(10, 2 ** max(records[r["question_id"]]["attempts"] for r in retry_rows)))
                pending.extend(retry_rows)
            perf = telemetry.snapshot()
            elapsed = perf["active_elapsed_seconds"] + reused_elapsed
            summary, cats, ordered = score(cfg, rows, records, phase, elapsed, perf, valid=validation_passed)
            summary["infrastructure_failed_attempts"] = perf["failed"]
            publish(summary, cats, ordered)
            progress = {"timestamp": now(), "pid": os.getpid(), "phase": phase, "status": "RUNNING", "concurrency": concurrency, "completed": summary["evaluated_questions"], "failed": summary["failed_questions"], "expected": len(rows), "running_accuracy": summary["running_strict_accuracy"], "elapsed_seconds": elapsed, "eta_seconds": elapsed * (len(rows)-len(records)) / len(records) if records else None, "fingerprint": run_fingerprint}
            atomic_json(ROOT / "checkpoints/progress.json", progress)
            atomic_json(meta_path, {"fingerprint": run_fingerprint, "performance": perf, "concurrency": concurrency,
                                   "updated_at": now(), "reused_quick_elapsed_seconds": reused_elapsed})
            print(f"{now()} {phase}: {summary['evaluated_questions']}/{len(rows)} ok, {summary['failed_questions']} failed; strict running={summary['running_strict_accuracy']}; output={perf['output_tokens_per_second']:.2f} tok/s; concurrency={concurrency}", flush=True)
            if len(records) - written_count >= cfg["execution"]["report_every_questions"] and phase == "full":
                atomic_json(ROOT / "results/summary.json", summary)
                written_count = len(records)
    perf = telemetry.snapshot()
    elapsed = perf["active_elapsed_seconds"] + reused_elapsed
    atomic_json(meta_path, {"fingerprint": run_fingerprint, "performance": perf, "concurrency": concurrency,
                           "updated_at": now(), "reused_quick_elapsed_seconds": reused_elapsed})
    final_status = "COMPLETE" if len(records) == len(rows) and all(r["status"] == "ok" for r in records.values()) else "INCOMPLETE"
    valid_mode = validation_passed and not any(r.get("native_thinking_tag_present") for r in records.values())
    summary, categories, ordered = score(cfg, rows, records, phase, elapsed, perf, final_status, valid_mode)
    summary["interrupted"] = STOP.is_set()
    summary["selected_concurrency"] = concurrency
    summary["infrastructure_failed_attempts"] = perf["failed"]
    summary["reused_quick_elapsed_seconds"] = reused_elapsed
    summary["new_inference_active_seconds"] = perf["active_elapsed_seconds"]
    summary["elapsed_recovery_exact"] = elapsed_recovery_exact
    if not elapsed_recovery_exact:
        summary["performance_limitation"] = "Legacy journal entries lack measured active-time milestones; recovered elapsed is a lower bound and throughput may be overstated. Accuracy records remain intact."
    publish(summary, categories, ordered)
    atomic_json(ROOT / "checkpoints/progress.json", {"timestamp": now(), "pid": os.getpid(), "phase": phase, "status": final_status, "concurrency": concurrency, "completed": summary["evaluated_questions"], "failed": summary["failed_questions"], "expected": len(rows), "running_accuracy": summary["running_strict_accuracy"], "elapsed_seconds": elapsed, "eta_seconds": 0 if final_status == "COMPLETE" else None})
    return summary, ordered


def validate(cfg, rows, run_fingerprint):
    from official import DATASET_REVISION, OFFICIAL_REVISION
    from prepare import SOURCE_SHA256
    client = Client(cfg)
    ids = [r["question_id"] for r in rows]
    if len(rows) != 12032 or len(set(ids)) != len(rows) or len({r["category"] for r in rows}) != 14:
        raise RuntimeError("Dataset count/category/unique-ID validation failed")
    provenance = read_json(ROOT / "checkpoints/provenance.json", {})
    dataset = provenance.get("dataset", {})
    methodology = provenance.get("methodology", {})
    if (cfg["dataset"]["revision"] != DATASET_REVISION or dataset.get("revision") != DATASET_REVISION
            or dataset.get("repository") != cfg["dataset"]["repository"]
            or cfg["official"]["revision"] != OFFICIAL_REVISION
            or methodology.get("official_revision") != OFFICIAL_REVISION):
        raise RuntimeError("Pinned dataset/official methodology provenance is missing or mismatched")
    def file_digest(path):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    for name in ("test.jsonl", "validation.jsonl", "prepared.jsonl"):
        path = ROOT / "data" / name
        expected = dataset.get("derived_files_sha256", {}).get(name)
        if not expected or not path.exists() or file_digest(path) != expected:
            raise RuntimeError(f"Prepared dataset checksum mismatch: {name}")
    for name, expected in SOURCE_SHA256.items():
        if name in ("test", "validation"):
            path = ROOT / "data/source" / DATASET_REVISION / f"{name}-00000-of-00001.parquet"
            recorded = dataset.get("source_files", {}).get(name, {})
        else:
            path = ROOT / "references" / name
            recorded = methodology.get("reference_files", {}).get(name, {})
        if recorded.get("sha256") != expected or not path.exists() or file_digest(path) != expected:
            raise RuntimeError(f"Pinned official source checksum mismatch: {name}")
    prompt_hashes = provenance.get("preparation", {}).get("prompt_sha256_by_question_id", {})
    for row in rows:
        actual_hash = hashlib.sha256(row["prompt"].encode()).hexdigest()
        if (row.get("prompt_sha256") != actual_hash or prompt_hashes.get(str(row["question_id"])) != actual_hash
                or row.get("few_shot_count") != 5):
            raise RuntimeError(f"Prompt provenance mismatch for question {row['question_id']}")
    state = read_json(ROOT / "checkpoints/engine.json", {})
    if not state or state.get("model_revision") != cfg["model"]["revision"]:
        raise RuntimeError("Missing exact engine/model revision evidence in checkpoints/engine.json")
    if state.get("model_repository") != cfg["model"]["repository"] or state.get("image_digest") != cfg["engine"]["image"]:
        raise RuntimeError("Engine model or immutable container image does not match configuration")
    models = client.request("/v1/models")
    if cfg["model"]["served_model_name"] not in [m["id"] for m in models.get("data", [])]:
        raise RuntimeError("Expected model not served")
    old = read_json(ROOT / "checkpoints/validation.json", {})
    token_hash_path = ROOT / "checkpoints/rendered_prompt_tokens.json"
    prompt_length_path = ROOT / "checkpoints/prompt_lengths.json"
    if (old.get("fingerprint") == run_fingerprint and old.get("valid")
            and token_hash_path.exists() and prompt_length_path.exists()
            and old.get("rendered_prompt_tokens_sha256") == file_digest(token_hash_path)
            and old.get("prompt_lengths_sha256") == file_digest(prompt_length_path)):
        print("Reusing complete prompt/token validation for unchanged fingerprint", flush=True)
        return old
    prompt_lengths, rendered_tokens = {}, {}
    def count(src):
        d = client.request("/tokenize", {"model": cfg["model"]["served_model_name"], "messages": [{"role": "user", "content": src["prompt"]}], "chat_template_kwargs": {"enable_thinking": False}, "add_generation_prompt": True}, timeout=120)
        tokens = d.get("tokens")
        n = d.get("count", len(tokens) if isinstance(tokens, list) else 0)
        if (type(n) is not int or n <= 0 or not isinstance(tokens, list) or len(tokens) != n
                or any(type(token) is not int or token < 0 for token in tokens)):
            raise RuntimeError("Tokenizer must return the exact positive-length integer token sequence and matching count")
        if n + 2048 > cfg["engine"]["max_model_len"]:
            raise RuntimeError(f"Question {src['question_id']} exceeds context: {n}+2048")
        token_hash = hashlib.sha256(json.dumps(tokens, separators=(",", ":")).encode("utf-8")).hexdigest()
        return src["question_id"], n, token_hash
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for i, (qid, n, token_hash) in enumerate(pool.map(count, rows), 1):
            prompt_lengths[str(qid)] = n
            rendered_tokens[str(qid)] = {"count": n, "sha256": token_hash}
            if i % 1000 == 0:
                print(f"Validated {i}/{len(rows)} rendered prompt lengths and token hashes", flush=True)
            if STOP.is_set():
                raise RuntimeError("Interrupted during validation")
    atomic_json(prompt_length_path, prompt_lengths)
    atomic_json(token_hash_path, {"fingerprint": run_fingerprint,
                "hash_encoding": "SHA256 of UTF-8 JSON integer token array, separators comma/colon, no whitespace",
                "request_format": {"messages": "one user message containing the official five-shot CoT prompt",
                                   "chat_template_kwargs": {"enable_thinking": False}, "add_generation_prompt": True},
                "questions": rendered_tokens})
    # Non-test arithmetic smoke test; never used in accuracy calculation.
    smoke_prompt = "The following are multiple choice questions (with answers) about math. Think step by step and then finish your answer with \"the answer is (X)\" where X is the correct letter choice.\n\nQuestion: What is 2 + 2?\nOptions:\nA. 3\nB. 4\nC. 5\nAnswer: Let's think step by step."
    result = client.complete(smoke_prompt)
    from official import extract_answer
    if extract_answer(result["response"]) != "B":
        atomic_json(ROOT / "checkpoints/smoke.json", result)
        raise RuntimeError("Arithmetic smoke test failed; inspect checkpoints/smoke.json")
    if result.get("reasoning") or any(t in result["response"] for t in ("<think>", "<analysis>")):
        raise RuntimeError("Native thinking appeared despite enable_thinking=False in smoke test")
    atomic_json(ROOT / "checkpoints/smoke.json", {"timestamp": now(), "prompt": smoke_prompt, **result, "output_tokens_per_second": result["completion_tokens"] / result["latency_seconds"]})
    validation = {"valid": True, "timestamp": now(), "fingerprint": run_fingerprint, "test_count": len(rows), "category_count": 14, "prompt_count": len(prompt_lengths), "min_prompt_tokens": min(prompt_lengths.values()), "max_prompt_tokens": max(prompt_lengths.values()), "all_five_demonstrations_retained": True, "native_thinking": cfg["evaluation"]["native_thinking"], "smoke_passed": True, "provenance_available": True,
                  "rendered_prompt_tokens_sha256": file_digest(token_hash_path), "prompt_lengths_sha256": file_digest(prompt_length_path),
                  "source_manifest_verified": True, "prepared_sha256": dataset["derived_files_sha256"]["prepared.jsonl"]}
    atomic_json(ROOT / "checkpoints/validation.json", validation)
    return validation


def pipeline(cfg, command):
    rows = prepared_rows()
    fp = fingerprint(cfg)
    validate(cfg, rows, fp)
    if command == "validate":
        return
    calibration = read_json(ROOT / "checkpoints/calibration.json", {})
    if calibration and calibration.get("fingerprint") != fp:
        raise RuntimeError("Calibration fingerprint mismatch")
    if not calibration.get("selected_concurrency"):
        subset = select_rows(rows, cfg["execution"]["calibration_per_category"], cfg["evaluation"]["seed"] + 1)
        trials = calibration.get("trials", [])
        for c in cfg["execution"]["concurrency_candidates"]:
            if any(t["requested_concurrency"] == c for t in trials):
                continue
            if STOP.is_set():
                return
            if c == 32 and memory()["available_bytes"] < 24 * 1024**3:
                trials.append({"requested_concurrency": c, "stable": False, "skipped": "less than24GiB measured available before32-request trial"})
            else:
                summary, _ = phase_run(cfg, subset, f"calibration-{c}", c, fp, validation_passed=True)
                stable = summary["status"] == "COMPLETE" and summary["selected_concurrency"] == c and summary["infrastructure_failed_attempts"] == 0
                trials.append({"requested_concurrency": c, "stable": stable, **summary})
            calibration = {"fingerprint": fp, "trials": trials, "selection_criterion": "maximum measured aggregate generated tokens/second among trials with no unresolved errors or memory-induced concurrency reduction; accuracy never used"}
            atomic_json(ROOT / "checkpoints/calibration.json", calibration)
        stable = [t for t in trials if t["stable"] and t.get("output_tokens_per_second")]
        if not stable:
            raise RuntimeError("No stable calibration configuration")
        best = max(stable, key=lambda t: t["output_tokens_per_second"])
        calibration["selected_concurrency"] = best["requested_concurrency"]
        atomic_json(ROOT / "checkpoints/calibration.json", calibration)
    c = calibration["selected_concurrency"]
    if command == "calibrate":
        return
    quick_rows = select_rows(rows, 10, cfg["evaluation"]["seed"])
    quick, records = phase_run(cfg, quick_rows, "quick", c, fp, validation_passed=True)
    if quick["evaluated_questions"]:
        quick["estimated_full_duration_seconds"] = quick["elapsed_seconds"] * len(rows) / quick["evaluated_questions"]
        quick["estimated_remaining_full_duration_seconds"] = quick["estimated_full_duration_seconds"] * (len(rows) - quick["evaluated_questions"]) / len(rows)
        atomic_json(ROOT / "results/quick/summary.json", quick)
        atomic_json(ROOT / "results/summary.json", quick)
    create_reports("quick")
    print("PRELIMINARY QUICK BENCHMARK\n" + json.dumps(quick, ensure_ascii=False, indent=2), flush=True)
    if command == "quick" or STOP.is_set():
        return
    if quick["status"] != "COMPLETE" or any(r.get("native_thinking_tag_present") for r in records):
        raise RuntimeError("Quick validation has execution failures or native thinking tags; full run gated")
    full, _ = phase_run(cfg, rows, "full", c, fp, seed_records=records, validation_passed=True)
    create_reports("full")
    print("FULL BENCHMARK\n" + json.dumps(full, ensure_ascii=False, indent=2), flush=True)


def duration(seconds):
    if seconds is None:
        return "N/A"
    seconds = max(0, int(seconds))
    return f"{seconds//3600:02d}:{seconds//60%60:02d}:{seconds%60:02d}"


def dashboard(once=False):
    while True:
        p = read_json(ROOT / "checkpoints/progress.json", {})
        t = read_json(ROOT / "checkpoints/telemetry.json", {})
        cfg = config()
        done, total = p.get("completed", 0), p.get("expected", 0)
        ratio = done / total if total else 0
        bar = "█" * int(24*ratio) + "░" * (24-int(24*ratio))
        mem, g = t.get("memory", {}), t.get("gpu", {})
        def val(v, fmt=".2f"):
            return "N/A" if v is None else format(v, fmt)
        stale = time.time() - dt.datetime.fromisoformat(t["timestamp"]).timestamp() if t.get("timestamp") else None
        if not once:
            print("\033[2J\033[H", end="")
        print("="*64)
        print(" OpenThai2.2 NVFP4 | MMLU-Pro Benchmark")
        print("="*64)
        print(f" Hardware          {g.get('name', 'not yet measured')}")
        print(f" Model             {cfg['model']['repository']}")
        print(" Quantization      Published NVFP4 / FP8 / BF16 mixed checkpoint")
        print(" Evaluation        5-shot CoT, thinking off, T=0, max2048")
        print(f" Phase / state     {p.get('phase','not started')} / {p.get('status','NOT STARTED')}")
        print(f" Concurrency       {p.get('concurrency', 'N/A')}")
        print(f" Progress          [{bar}] {ratio:.2%}")
        print(f" Completed         {done:,} / {total:,}; failed {p.get('failed',0)}")
        print(f" Running strict    {val(None if p.get('running_accuracy') is None else p['running_accuracy']*100)}%")
        print(f" Output throughput {val(t.get('output_tokens_per_second'))} tokens/s")
        print(f" Logical input     {val(t.get('input_tokens_per_second'))} tokens/s")
        print(f" Unified memory    {val(None if not mem else mem['used_bytes']/1024**3)} / {val(None if not mem else mem['total_bytes']/1024**3)} GiB (all host workloads)")
        print(f" GPU utilization   {val(g.get('utilization_percent'))}%")
        print(f" Active elapsed    {duration(p.get('elapsed_seconds'))}")
        print(f" ETA               {duration(p.get('eta_seconds'))}")
        print(f" Telemetry age     {val(stale)} s; sample {t.get('timestamp','N/A')}")
        print("="*64, flush=True)
        if once:
            return
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["pipeline", "validate", "calibrate", "quick", "status"])
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    if args.command == "status":
        dashboard(args.once)
        return 0
    for d in ("logs", "checkpoints", "results", "reports"):
        (ROOT/d).mkdir(exist_ok=True)
    lock = (ROOT / "checkpoints/run.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Another benchmark process holds the project lock")
    atomic_json(ROOT / "checkpoints/process.json", {"pid": os.getpid(), "project": str(ROOT), "started_at": now(), "command": args.command})
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    try:
        pipeline(config(), args.command)
        return 130 if STOP.is_set() else 0
    except Exception as e:
        import traceback
        append_jsonl(ROOT / "logs/errors.jsonl", {"timestamp": now(), "event": "pipeline_error", "error": str(e), "traceback": traceback.format_exc()})
        p = read_json(ROOT / "checkpoints/progress.json", {})
        atomic_json(ROOT / "checkpoints/progress.json", {**p, "timestamp": now(), "status": "INCOMPLETE", "error": str(e)})
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        return 1
    finally:
        p = read_json(ROOT / "checkpoints/process.json", {})
        if p.get("pid") == os.getpid():
            atomic_json(ROOT / "checkpoints/process.json", {**p, "finished_at": now(), "interrupted": STOP.is_set()})


if __name__ == "__main__":
    sys.exit(main())
