#!/usr/bin/env python3
"""Read-only live display; evaluation source remains frozen during a run."""
import argparse
import datetime as dt
import json
import time

from benchmark import ROOT, config, duration, read_json


class JournalTail:
    """Read each durable attempt once; an unfinished last line waits for fsync."""
    def __init__(self):
        self.path, self.offset, self.records = None, 0, {}

    def update(self, path):
        if self.path != path or (path.exists() and path.stat().st_size < self.offset):
            self.path, self.offset, self.records = path, 0, {}
        if path.exists():
            with path.open("rb") as f:
                f.seek(self.offset)
                data = f.read()
            boundary = data.rfind(b"\n") + 1
            for line in data[:boundary].splitlines():
                row = json.loads(line)
                self.records[row["question_id"]] = row
            self.offset += boundary
        return self.records


def display(once=False):
    tail = JournalTail()
    while True:
        cfg = config()
        p = read_json(ROOT / "checkpoints/progress.json", {})
        t = read_json(ROOT / "checkpoints/telemetry.json", {})
        same_phase = p.get("phase") == t.get("phase")
        elapsed = p.get("elapsed_seconds")
        if same_phase and p.get("status") == "RUNNING":
            phase_checkpoint = read_json(ROOT / "checkpoints" / f"{p['phase']}.json", {})
            elapsed = t.get("active_elapsed_seconds", 0) + phase_checkpoint.get("reused_quick_elapsed_seconds", 0)
        done, total = p.get("completed", 0), p.get("expected", 0)
        failed, running_accuracy = p.get("failed", 0), p.get("running_accuracy")
        progress_timestamp = p.get("timestamp")
        if p.get("phase"):
            records = tail.update(ROOT / "results" / p["phase"] / "journal.jsonl")
            if records:
                successful = [r for r in records.values() if r["status"] == "ok"]
                done = len(successful)
                failed = sum(r["status"] == "failed" for r in records.values())
                running_accuracy = sum(r.get("prediction") == chr(65+r["answer_index"]) for r in successful) / done if done else None
                progress_timestamp = max((r.get("ended_at", r.get("started_at", "")) for r in records.values()), default=progress_timestamp)
        ratio = done / total if total else 0
        nbar = min(24, int(24 * ratio))
        bar = "█" * nbar + "░" * (24-nbar)
        mem, g = t.get("memory", {}), t.get("gpu", {})
        def value(v, fmt=".2f"):
            return "N/A" if v is None else format(v, fmt)
        def age(timestamp):
            return time.time() - dt.datetime.fromisoformat(timestamp).timestamp() if timestamp else None
        eta = elapsed * (total-done) / done if elapsed is not None and done else None
        if p.get("status") == "COMPLETE":
            eta = 0
        if not once:
            print("\033[2J\033[H", end="")
        print("="*66)
        print(" OpenThai 2.2 NVFP4 | MMLU-Pro Benchmark")
        print("="*66)
        print(f" Hardware          {g.get('name','not yet measured')}")
        print(f" Model             {cfg['model']['repository']}")
        print(" Quantization      Published NVFP4 / FP8 / BF16 mixed checkpoint")
        print(" Evaluation        5-shot CoT, thinking off, T=0, max2048")
        print(f" Phase / state     {p.get('phase','not started')} / {p.get('status','NOT STARTED')}")
        print(f" Concurrency       {p.get('concurrency','N/A')}")
        print(f" Progress          [{bar}] {ratio:.2%}")
        print(f" Completed         {done:,} / {total:,}; failed {failed}")
        print(f" Running strict    {value(None if running_accuracy is None else 100*running_accuracy)}%")
        print(f" Output throughput {value(t.get('output_tokens_per_second'))} tokens/s (completed responses)")
        print(f" Logical input     {value(t.get('input_tokens_per_second'))} tokens/s")
        print(f" Unified memory    {value(None if not mem else mem['used_bytes']/1024**3)} / {value(None if not mem else mem['total_bytes']/1024**3)} GiB (all host workloads)")
        print(f" GPU utilization   {value(g.get('utilization_percent'))}%")
        print(f" Active elapsed    {duration(elapsed)}")
        print(f" ETA               {duration(eta)} (based on completed requests)")
        print(f" Telemetry age     {value(age(t.get('timestamp')))} s")
        print(f" Progress age      {value(age(progress_timestamp))} s (durable journal)")
        print("="*66, flush=True)
        if once:
            return
        time.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    display(parser.parse_args().once)
