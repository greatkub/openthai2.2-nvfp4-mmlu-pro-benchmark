#!/usr/bin/env python3
"""Regenerate an evidence-based report. No model requests or score optimization.

Markdown uses the standard library. PDF and XLSX use the bundled Codex runtime
when present, or REPORT_PYTHON / REPORT_NODE overrides.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

CATEGORIES = ["biology", "business", "chemistry", "computer science", "economics", "engineering", "health", "history", "law", "math", "other", "philosophy", "physics", "psychology"]
RUNTIME = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies"
REFERENCES = [
    ("MMLU-Pro original paper", "https://arxiv.org/abs/2406.01574"),
    ("Published model", "https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4"),
    ("Official dataset", "https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro"),
    ("Official evaluation repository", "https://github.com/TIGER-AI-Lab/MMLU-Pro"),
    ("Official local evaluator", "https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/evaluate_from_local.py"),
    ("vLLM documentation", "https://docs.vllm.ai/"),
    ("DGX Spark documentation", "https://docs.nvidia.com/dgx/dgx-spark/"),
]


def read_json(path, default=None):
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def read_config(path):
    if not path.exists():
        return {}
    try:
        return read_json(path)
    except json.JSONDecodeError:
        try:
            import yaml
        except ImportError as e:
            raise RuntimeError("config.yaml must be JSON-compatible YAML or PyYAML must be available") from e
        return yaml.safe_load(path.read_text(encoding="utf-8"))


def number(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(value) if "." in str(value) else int(value)
    except ValueError:
        return None


def pick(obj, *keys, default=None):
    for key in keys:
        if key in obj and obj[key] is not None and obj[key] != "":
            return obj[key]
    return default


def pct(value):
    return "Not measured" if value is None else f"{float(value)*100:.8f}%"


def pct_short(value):
    return "Not measured" if value is None else f"{float(value)*100:.2f}%"


def pct_precise(value):
    return "Not measured" if value is None else f"{float(value)*100:.14f}%"


def duration(value):
    if value is None:
        return "Not measured"
    seconds=max(0,int(round(float(value))))
    return f"{seconds//3600:d}:{seconds//60%60:02d}:{seconds%60:02d}"


def count(value):
    return "Not measured" if value is None else f"{int(value):,}"


def show(value):
    if value is None or value == "":
        return "Not recorded"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def flattened(obj, prefix=""):
    rows = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            label = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, dict):
                rows.extend(flattened(value, label))
            else:
                rows.append([label, show(value)])
    else:
        rows.append([prefix or "value", show(obj)])
    return rows


def compact_evidence(obj, source):
    """Keep audit manifests on disk; cite their hashes rather than print 12k rows."""
    if isinstance(obj, dict):
        if len(obj) > 100:
            payload=json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
            return {"entries":len(obj),"canonical_sha256":hashlib.sha256(payload).hexdigest(),"full_manifest":source}
        return {k:compact_evidence(v,source) for k,v in obj.items()}
    if isinstance(obj,list):
        if len(obj)>20 or len(str(obj))>6000:
            payload=json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
            return {"entries":len(obj),"canonical_sha256":hashlib.sha256(payload).hexdigest(),"full_manifest":source}
        return [compact_evidence(v,source) for v in obj]
    if isinstance(obj,str) and len(obj)>1200:
        return {"characters":len(obj),"excerpt":obj[:300],"sha256":hashlib.sha256(obj.encode()).hexdigest(),"full_evidence":source}
    return obj


def report_environment(project):
    """Extract recorded hardware/software facts and identify their evidence copy."""
    source=project/"checkpoints/environment.json"
    raw=read_json(source)
    if not raw: return {}
    result={k:raw[k] for k in ["inspected_at","hardware","software","baseline","existing_hf_model_caches"] if k in raw}
    gpu=raw.get("gpu",{}).get("stdout","")
    fields={}
    for key,pattern in [("driver_version",r"Driver Version:\s*([\d.]+)"),("driver_cuda_compatibility",r"CUDA Version:\s*([\d.]+)"),("gpu_name",r"NVIDIA\s+(GB\d+)")]:
        match=re.search(pattern,gpu)
        if match: fields[key]=match.group(1)
    if fields: result["gpu"]=fields
    if raw.get("cuda_toolkit",{}).get("stdout"):
        result["cuda_toolkit"]=raw["cuda_toolkit"]["stdout"].strip()
    try:
        docker=json.loads(raw.get("docker",{}).get("stdout","{}"))
        result["docker"]={side:{key:obj.get(key) for key in ["Version","Os","Arch","ApiVersion"] if key in obj} for side,obj in docker.items() if side in ["Client","Server"]}
    except (json.JSONDecodeError,AttributeError):
        result["docker"]="See raw environment evidence"
    cpu={}
    for line in raw.get("cpu",{}).get("stdout","").splitlines():
        if ":" in line:
            key,value=line.split(":",1)
            if key.strip() in ["Architecture","CPU(s)","Vendor ID","Model name","Thread(s) per core","Core(s) per socket","Socket(s)","CPU max MHz","CPU min MHz"]:
                cpu[key.strip()]=value.strip()
    if cpu: result["cpu"]=cpu
    if "active_containers" in raw:
        result["active_containers_at_inspection"]=len([line for line in raw["active_containers"].get("stdout","").splitlines() if line.strip()])
    publication=read_json(project/"provenance/publication.json")
    redaction=next((item for item in publication.get("metadata_redactions",[])
                    if item.get("path")=="checkpoints/environment.json"),None)
    result["recorded_evidence"]={"file":"checkpoints/environment.json","sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
    if redaction:
        result["recorded_evidence"].update({
            "copy":"Public metadata copy; local identity and unrelated workloads omitted.",
            "original_inspection_sha256":redaction.get("original_sha256"),
            "publication_record":"provenance/publication.json"})
    return result


def csv_records(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def calibration_evidence(project):
    source=project/"checkpoints/calibration.json"
    raw=read_json(source)
    rows=[]
    for trial in raw.get("trials",[]):
        rows.append({"requested_concurrency":trial.get("requested_concurrency"),
                     "effective_concurrency":trial.get("selected_concurrency"),
                     "stable":trial.get("stable"),"status":trial.get("status"),
                     "output_tokens_per_second":trial.get("output_tokens_per_second"),
                     "input_tokens_per_second":trial.get("input_tokens_per_second"),
                     "average_latency_seconds":trial.get("average_latency_seconds"),
                     "peak_unified_memory_bytes":trial.get("peak_unified_memory_bytes"),
                     "failed_attempts":pick(trial,"infrastructure_failed_attempts","failed_requests"),
                     "unresolved_failures":trial.get("failed_questions"),
                     "truncated_answers":trial.get("truncated_answers"),
                     "output_token_distribution":trial.get("output_token_distribution"),
                     "skipped":trial.get("skipped")})
    return {"selected_concurrency":raw.get("selected_concurrency"),"trials":rows,
            "source_file":"checkpoints/calibration.json",
            "source_sha256":hashlib.sha256(source.read_bytes()).hexdigest() if source.exists() else None}


def pipeline_timing(project, snapshot_at):
    source=project/"checkpoints/process.json"
    if not source.exists():
        source=project/"provenance/process_timing.json"
    process=read_json(source)
    started=process.get("started_at")
    finished=process.get("finished_at")
    end=finished or snapshot_at
    seconds=None
    if started:
        def parse(value):
            parsed=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
        try:
            difference=(parse(end)-parse(started)).total_seconds()
            seconds=difference if difference>=0 else None
        except (TypeError,ValueError):
            seconds=None
    return {"started_at":started,"finished_at":finished,"measurement_end":end,
            "wall_seconds":seconds,"as_of_snapshot":not bool(finished),
            "source_file":str(source.relative_to(project)),
            "definition":"Benchmark-process wall time includes validation, calibration, evaluation and other work inside the process. It excludes preparation completed before process start and later report refreshes."}


def reproducibility_evidence(project):
    batch_path=project/"provenance/batch_reproducibility.json"
    sampling_path=project/"provenance/sampling_audit.json"
    batch=read_json(batch_path)
    sampling=read_json(sampling_path)
    if not batch and not sampling:
        return {}
    findings=sampling.get("findings",{})
    params=batch.get("request_parameters",{})
    sources=[]
    for source in [batch_path,sampling_path]:
        if source.exists():
            sources.append({"path":str(source.relative_to(project)),"sha256":hashlib.sha256(source.read_bytes()).hexdigest()})
    return {"compared_concurrency":batch.get("concurrency_comparison"),
            "shared_question_count":batch.get("shared_question_count"),
            "all_raw_prompt_hashes_equal":batch.get("all_raw_prompt_hashes_equal"),
            "all_request_parameters_equal":batch.get("all_request_parameters_equal"),
            "reported_prompt_counts_match_prevalidated_counts":batch.get("rendered_token_validation",{}).get("all_56_request_prompt_token_counts_match_saved_native_counts"),
            "temperature":params.get("temperature"),"seed":params.get("seed"),
            "enable_thinking":params.get("chat_template_kwargs",{}).get("enable_thinking"),
            "different_response_texts":batch.get("different_response_texts"),
            "different_parsed_answers":batch.get("different_parsed_answers"),
            "temperature_zero_preserved_by_chat_request":findings.get("temperature_zero_preserved_by_chat_request"),
            "zero_temperature_sampling":findings.get("zero_temperature_sampling"),
            "batch_invariance_environment":findings.get("batch_invariance_environment"),
            "causal_limit":findings.get("causal_limit"),
            "interpretation":findings.get("interpretation"),
            "source_files":sources}


def reproducibility_paragraphs(data):
    audit=data.get("reproducibility_audit",{})
    if not audit:
        return []
    pair=audit.get("compared_concurrency") or []
    comparison=" and ".join(str(v) for v in pair)
    return [
        f"The completed concurrency-{comparison.replace(' and ',' and concurrency-')} calibration trials used the same {show(audit.get('shared_question_count'))} raw prompts and request parameters, including temperature {show(audit.get('temperature'))}, seed {show(audit.get('seed'))}, and native thinking disabled. Raw prompt hashes and reported prompt-token counts matched. Response texts differed for {show(audit.get('different_response_texts'))} questions and parsed answer choices differed for {show(audit.get('different_parsed_answers'))} questions.",
        "Inspection of the recorded inference build traces temperature 0 to greedy argmax without sampling noise. The precise cause of the observed differences has not been established. The measured score is conditional on the selected concurrency and recorded engine configuration. Concurrency was selected using measured throughput and stability, never answer accuracy.",
    ]


def load_report(project, phase=None):
    config = read_config(project / "config.yaml")
    provenance = read_json(project / "checkpoints/provenance.json")
    result_dir = project / "results"
    summary_path = result_dir / "summary.json"
    if phase and (result_dir / phase / "summary.json").exists():
        result_dir = result_dir / phase
        summary_path = result_dir / "summary.json"
    elif phase and (result_dir / f"{phase}_summary.json").exists():
        summary_path = result_dir / f"{phase}_summary.json"
    summary = read_json(summary_path)
    actual_phase = summary.get("phase", phase or "full")
    if phase and summary and actual_phase != phase:
        raise RuntimeError(f"Requested {phase} report but summary belongs to {actual_phase}")
    evaluated = int(summary.get("evaluated_questions", 0))
    expected = int(summary.get("expected_questions", 140 if actual_phase == "quick" else 12032))
    failed = int(summary.get("failed_questions", 0))
    validation = read_json(project / "checkpoints/validation.json")
    validation_ok = summary["validation_passed"] is True if "validation_passed" in summary else (validation.get("valid") is True or validation.get("passed") is True)
    source_status = summary.get("status", "INCOMPLETE")
    # Derive percentages from recorded integer counts and the planned population.
    strict_correct = number(summary.get("strict_correct"))
    official_correct = number(summary.get("official_correct"))
    denominator = int(summary.get("score_denominator", expected))
    strict_accuracy = None if not evaluated or strict_correct is None or not denominator else strict_correct / denominator
    official_accuracy = None if not evaluated or official_correct is None or not denominator else official_correct / denominator
    summary = {**summary, "phase": actual_phase, "expected_questions": expected, "evaluated_questions": evaluated,
               "failed_questions": failed, "strict_correct": strict_correct, "official_correct": official_correct,
               "strict_accuracy": strict_accuracy, "official_accuracy": official_accuracy,
               "score_denominator": denominator,
               "running_strict_accuracy": strict_correct/evaluated if evaluated and strict_correct is not None else None,
               "unattempted_questions": int(summary.get("unattempted_questions", expected-evaluated-failed)),
               "validation_passed": validation_ok,
               "source_execution_status":source_status,
               "status":source_status if source_status in ["COMPLETE","RUNNING","INCOMPLETE"] else "INCOMPLETE"}
    recorded_deviations = summary.get("deviations", []) + provenance.get("methodology", {}).get("deviations", []) + config.get("evaluation", {}).get("deviations", [])
    summary["deviations"] = list(dict.fromkeys(show(v) for v in recorded_deviations))
    categories = []
    category_source = csv_records(result_dir / "category_scores.csv")
    if not category_source:
        counts = provenance.get("dataset", {}).get("category_counts", {})
        category_source = [{"category": name, "expected_questions": counts.get(name), "evaluated_questions": 0} for name in CATEGORIES]
    for row in category_source:
        n = number(pick(row, "evaluated_questions", "evaluated", "total", "questions"))
        correct = number(pick(row, "strict_correct", "correct"))
        official = number(row.get("official_correct"))
        planned = number(pick(row, "expected_questions", "total", "questions"))
        categories.append({"category": row.get("category", row.get("subject", "Unknown")),
                           "expected_questions": planned,
                           "evaluated_questions": n, "strict_correct": correct, "official_correct": official,
                           "failed_questions": number(pick(row, "failed_questions", "failed")),
                           "invalid_answers": number(pick(row, "invalid_answers", "invalid")),
                           "truncated_answers": number(pick(row, "truncated_answers", "truncated")),
                           "strict_accuracy": correct/planned if planned and correct is not None and n else None,
                           "official_accuracy": official/planned if planned and official is not None and n else None})
    predictions = []
    prediction_path = result_dir / "predictions.jsonl"
    if prediction_path.exists():
        with prediction_path.open(encoding="utf-8") as source:
            for line in source:
                if line.strip():
                    predictions.append(json.loads(line))
    # Iterate actual LF-delimited records; Unicode line separators can occur
    # inside legitimate question strings and must not split JSON records.
    source_rows=[]
    if (project/"data/test.jsonl").exists():
        with (project/"data/test.jsonl").open(encoding="utf-8") as source:
            source_rows=[json.loads(line) for line in source if line.strip()]
    by_id={r["question_id"]:r for r in source_rows}
    checks=[]
    if source_status=="COMPLETE":
        if expected<=0 or evaluated!=expected or failed!=0:
            checks.append("Completed execution requires every planned question to have a successful response and no unresolved infrastructure failures.")
        if actual_phase=="full" and expected!=12032:
            checks.append("The full test split must contain exactly 12,032 questions.")
        if not validation_ok:
            checks.append("Protocol validation is not complete.")
        if denominator!=expected:
            checks.append("The score denominator must equal the planned question population.")
        if strict_correct is None or official_correct is None or not 0<=strict_correct<=evaluated or not 0<=official_correct<=evaluated:
            checks.append("Correct-answer totals are missing or outside the evaluated population.")
        ids=[r.get("question_id") for r in predictions]
        if len(ids)!=expected or len(set(ids))!=expected or None in ids:
            checks.append(f"Completed execution requires {expected:,} unique canonical prediction IDs.")
        if any(r.get("status")!="ok" for r in predictions):
            checks.append("Canonical predictions contain unresolved infrastructure failures.")
        if any(r.get("native_thinking_tag_present") for r in predictions):
            checks.append("Native thinking output was detected in a primary benchmark configured with thinking disabled.")
        if set(r.get("category") for r in predictions)!=set(CATEGORIES):
            checks.append("Canonical prediction categories do not match all 14 official categories.")
        if any(not isinstance(r.get("answer_index"),int) or not isinstance(r.get("options"),list) or not 0<=r["answer_index"]<len(r["options"]) for r in predictions):
            checks.append("Gold answer indices or option lists are missing or invalid.")
        if any(not isinstance(r.get("strict_correct"),bool) or not isinstance(r.get("official_correct"),bool) for r in predictions):
            checks.append("Canonical predictions lack explicit strict and official scoring flags.")
        if any(isinstance(r.get("answer_index"),int) and r.get("strict_correct") != (r.get("prediction")==chr(65+r["answer_index"])) for r in predictions):
            checks.append("Strict correctness flags disagree with parsed predictions and gold indices.")
        if sum(r.get("strict_correct") is True for r in predictions)!=strict_correct or sum(r.get("official_correct") is True for r in predictions)!=official_correct:
            checks.append("Canonical correct totals do not reconcile to summary counts.")
        if (project/"data/test.jsonl").exists():
            source_ids={r["question_id"] for r in source_rows}
            if (actual_phase=="full" and set(ids)!=source_ids) or not set(ids)<=source_ids:
                checks.append("Canonical IDs do not match the pinned test split for this phase.")
            if any(r.get("question_id") in by_id and (r.get("answer_index")!=by_id[r["question_id"]].get("answer_index") or r.get("options")!=[o for o in by_id[r["question_id"]]["options"] if o!="N/A"]) for r in predictions):
                checks.append("Canonical gold indices/options differ from the pinned test split after official N/A filtering.")
        else:
            checks.append("Pinned raw test split is missing for independent ID verification.")
        if checks:
            summary["status"]="INCOMPLETE"
            summary["validation_passed"]=False
            summary["deviations"].extend(checks)
    presented=[]
    for record in predictions:
        original=by_id.get(record.get("question_id"),{})
        options=record.get("options",[value for value in original.get("options",[]) if value!="N/A"])
        answer=record.get("answer_index",original.get("answer_index"))
        presented.append({**record,"question":original.get("question"),
                          "options_text":"\n".join(f"{chr(65+i)}. {value}" for i,value in enumerate(options)),
                          "gold_answer":chr(65+answer) if isinstance(answer,int) and 0<=answer<len(options) else None})
    predictions=presented
    performance=csv_records(result_dir/"performance.csv")
    if not performance:
        performance=[r for r in csv_records(project/"results/performance.csv") if r.get("phase")==actual_phase]
    engine={}
    engine_seen={}
    for source_path in ["checkpoints/engine.json","provenance/engine_metadata.json","provenance/model_integrity.json"]:
        obj=read_json(project/source_path)
        if obj:
            signature=hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
            if signature in engine_seen:
                engine[source_path]={"same_content_as":engine_seen[signature],"canonical_sha256":signature}
            else:
                engine[source_path]=compact_evidence(obj,source_path)
                engine_seen[signature]=source_path
    for name in ["prompt_template.txt", "prompt_template.json"]:
        prompt_path = project / "references" / name
        if prompt_path.exists():
            prompt = prompt_path.read_text(encoding="utf-8")
            break
    else:
        prompt = "Exact prompt template has not been recorded. See methodology and saved prompts once validation succeeds."
    generated_at=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat(timespec="seconds")
    data={"generated_at": generated_at,
            "summary": summary, "config": config, "categories": categories, "predictions": predictions,
            "performance": performance,
            "environment": report_environment(project),
            "provenance": compact_evidence(provenance,"checkpoints/provenance.json"),
            "validation": compact_evidence(validation,"checkpoints/validation.json"), "report_consistency_checks":checks,
            "calibration":calibration_evidence(project),"pipeline_timing":pipeline_timing(project,generated_at),
            "reproducibility_audit":reproducibility_evidence(project),
            "engine":engine,"prompt_template": prompt, "references": REFERENCES,
            "input_files": {"summary": str(summary_path.relative_to(project)), "predictions": str(prediction_path.relative_to(project))}}
    data["reader_guide"]=reader_guide(data,project)
    return data


def reader_guide(data,project):
    s=data["summary"]
    rows=data["predictions"]
    valid_rows=[r for r in rows if r.get("status")=="ok"]
    invalid=sum(bool(r.get("invalid")) for r in valid_rows)
    unparseable=sum(r.get("prediction") is None for r in valid_rows)
    outside=sum(bool(r.get("invalid")) and r.get("prediction") is not None for r in valid_rows)
    truncated=sum(bool(r.get("truncated")) for r in valid_rows)
    overlap=sum(bool(r.get("invalid")) and bool(r.get("truncated")) for r in valid_rows)
    truncated_correct=sum(bool(r.get("truncated")) and bool(r.get("strict_correct")) for r in valid_rows)
    snapshots={}
    for phase in ["quick","full"]:
        raw=read_json(project/f"results/{phase}/summary.json")
        total=raw.get("expected_questions")
        correct=raw.get("strict_correct")
        if total and correct is not None:
            snapshots[phase]={"correct":correct,"total":total,"strict_accuracy":correct/total,"source_file":f"results/{phase}/summary.json"}
    engine=read_json(project/"checkpoints/engine.json")
    gain=None if s["strict_correct"] is None or s["official_correct"] is None else s["official_correct"]-s["strict_correct"]
    c=data.get("calibration",{}).get("selected_concurrency")
    output=s.get("output_tokens_per_second")
    latency=s.get("average_latency_seconds")
    memory=s.get("peak_unified_memory_bytes")
    memory_gib=memory/1024**3 if memory is not None else None
    speed="Not measured" if output is None else f"{output:.2f} output tokens/s"
    latency_text="Not measured" if latency is None else f"{latency:.2f} s"
    memory_text="Not measured" if memory_gib is None else f"{memory_gib:.2f} GiB"
    loaded=engine.get("model_loading_memory_gib")
    loaded_text="Not recorded" if loaded is None else f"{loaded:.2f} GiB"
    comparison_en="The quick subset is preliminary; use a completed full split when available."
    comparison_th="ผลจากชุดย่อยเป็นผลเบื้องต้น ควรอ่านแยกจากผลข้อสอบเต็มชุด"
    reuse_en=" and includes reused quick time once" if s["phase"]=="full" else ""
    reuse_th=" และรวมเวลาชุดย่อยที่นำกลับมาใช้หนึ่งครั้ง" if s["phase"]=="full" else ""
    if "quick" in snapshots and "full" in snapshots:
        q,f=snapshots["quick"],snapshots["full"]
        comparison_en=f"Quick {pct_short(q['strict_accuracy'])} ({count(q['correct'])}/{count(q['total'])}) is a balanced subset of the full test, {pct_short(f['strict_accuracy'])} ({count(f['correct'])}/{count(f['total'])}). Its 140 responses are reused in this full result. Question coverage and subject weights differ; the gap is not model improvement."
        comparison_th=f"Quick {pct_short(q['strict_accuracy'])} ({count(q['correct'])}/{count(q['total'])}) เป็นชุดย่อยที่เลือกจำนวนข้อเท่ากันทุกวิชา ส่วน Full {pct_short(f['strict_accuracy'])} ({count(f['correct'])}/{count(f['total'])}) ครอบคลุมทั้งหมดและใช้คำตอบ 140 ข้อเดิมด้วย ความครอบคลุมและน้ำหนักรายวิชาต่างกัน จึงไม่ได้แปลว่าโมเดลดีขึ้นระหว่างรัน"
    audit=data.get("reproducibility_audit",{})
    shared=audit.get("shared_question_count")
    changed=audit.get("different_parsed_answers")
    sections=[
        {"title_en":"What this benchmark measures","title_th":"ทดสอบอะไรและทำไมจึงต้องตรึงวิธีทดสอบ",
         "en":"A fixed dataset, prompt and scoring method make a run inspectable. MMLU-Pro targets reasoning-focused academic multiple-choice questions. This run uses English, 14 subjects and up to 10 options after N/A removal; it does not directly measure Thai conversation quality.",
         "th":"การตรึงชุดข้อมูล พรอมป์ต์ และวิธีให้คะแนนช่วยให้ตรวจสอบผลได้ MMLU-Pro เน้นข้อสอบปรนัยเชิงวิชาการที่ต้องให้เหตุผล การรันนี้ใช้ภาษาอังกฤษ 14 วิชา ตัวเลือกสูงสุด 10 ข้อหลังตัด N/A จึงไม่ได้วัดคุณภาพการสนทนาภาษาไทยโดยตรง"},
        {"title_en":"Read a score as a count","title_th":"อ่านคะแนนจากจำนวนข้อที่ตอบถูก",
         "en":f"{pct_short(s['strict_accuracy'])} means {count(s['strict_correct'])}/{count(s['score_denominator'])} scored correct, not confidence in a new answer. The extracted choice is graded, not explanation quality. Overall accuracy sums correct counts across subjects; subjects with more questions carry more weight.",
         "th":f"{pct_short(s['strict_accuracy'])} หมายถึงตอบถูก {count(s['strict_correct'])}/{count(s['score_denominator'])} ข้อ ไม่ใช่ความมั่นใจในคำตอบใหม่ ตัวประเมินตรวจตัวเลือกที่แยกได้ ไม่ตรวจคุณภาพคำอธิบาย คะแนนรวมใช้ข้อถูกทั้งหมดหารด้วยข้อทั้งหมด วิชาที่มีข้อสอบมากจึงมีน้ำหนักมาก"},
        {"title_en":"Strict and reference scoring","title_th":"คะแนน strict กับคะแนนตามตัวประเมินอ้างอิง",
         "en":f"Strict counts invalid outputs as incorrect. Reference scoring adds the original seeded fallback for unparseable outputs: {count(s['official_correct'])} correct here, {show(gain)} extra. Rounded percentages can look identical. Exact counts and precise scores remain in the appendix and JSON.",
         "th":f"แบบ strict นับคำตอบที่ใช้ไม่ได้เป็นผิด แบบอ้างอิงสุ่มคำตอบทดแทนเมื่อแยกไม่ได้ด้วย seed ตามต้นฉบับ จึงนับถูก {count(s['official_correct'])} ข้อ เพิ่ม {show(gain)} ข้อ เปอร์เซ็นต์สองทศนิยมอาจดูเท่ากัน ค่าละเอียดยังอยู่ในภาคผนวกและ JSON"},
        {"title_en":"Flags overlap with scoring","title_th":"สถานะคำตอบซ้อนทับกันได้",
         "en":f"Invalid {invalid} = {unparseable} unparseable + {outside} outside the choices. Truncated {truncated}; {overlap} overlap, giving {invalid+truncated-overlap} distinct flagged outputs. The parser still scored {truncated_correct} truncated outputs strict-correct. All questions stay in the denominator. Infrastructure failures ({s['failed_questions']}) are separate.",
         "th":f"คำตอบใช้ไม่ได้ {invalid} ข้อ = แยกไม่ได้ {unparseable} + นอกตัวเลือก {outside} ข้อ ถึงขีดจำกัดความยาว {truncated} ข้อ ซ้อนกัน {overlap} ข้อ รวม {invalid+truncated-overlap} คำตอบ โดย {truncated_correct} คำตอบที่ถึงขีดจำกัดยังถูกแบบ strict ทุกข้ออยู่ในตัวหาร ข้อผิดพลาดระบบ ({s['failed_questions']} ข้อ) เป็นอีกตัววัดหนึ่ง"},
        {"title_en":"Speed, latency and memory use different units","title_th":"ความเร็ว เวลาแฝง และหน่วยความจำเป็นคนละตัววัด",
         "en":f"{speed} aggregates new requests at up to {show(c)} concurrency; mean latency is {latency_text} per request. Tokens are model text units, not words. Logical input includes cached prompts. Peak {memory_text} covers the whole host. The separate {loaded_text} load log describes device-resident allocations, with n-gram CPU offload.",
         "th":f"{speed} เป็นอัตรารวมเมื่อมีคำขอพร้อมกันได้สูงสุด {show(c)} คำขอ เวลาเฉลี่ยคือ {latency_text} ต่อคำขอ โทเคนไม่เท่ากับจำนวนคำ อัตราขาเข้ารวมแคช หน่วยความจำสูงสุด {memory_text} ครอบคลุมทั้งระบบ ส่วน {loaded_text} เป็นการจัดสรรบนอุปกรณ์ขณะโหลด และมี n-gram อยู่บน CPU"},
        {"title_en":"Keep the two clocks separate","title_th":"เวลาประเมินกับเวลาของกระบวนการทั้งหมด",
         "en":f"Evaluation elapsed {duration(s.get('elapsed_seconds'))} includes answer generation{reuse_en}. Pipeline {duration(data.get('pipeline_timing',{}).get('wall_seconds'))} covers all phases from process start to finish/snapshot, including validation, calibration and process work. Earlier setup/downloads and later report refreshes are outside it. Throughput uses new inference time only.",
         "th":f"เวลาประเมิน {duration(s.get('elapsed_seconds'))} รวมการสร้างคำตอบ{reuse_th} เวลากระบวนการรวมทุกเฟส {duration(data.get('pipeline_timing',{}).get('wall_seconds'))} นับจากเริ่มถึงจบหรือเวลาที่บันทึก รวมการตรวจสอบและปรับเทียบ ไม่รวมการตั้งค่าหรือดาวน์โหลดก่อนเริ่มและรายงานใหม่ภายหลัง ส่วนความเร็วใช้เวลาประมวลผลคำขอใหม่เท่านั้น"},
        {"title_en":"Quick is a subset of the full test","title_th":"Quick เป็นชุดย่อย ส่วน Full ครอบคลุมข้อสอบทั้งหมด","en":comparison_en,"th":comparison_th},
        {"title_en":"Prompt controls and comparison scope","title_th":"การตั้งค่าพรอมป์ต์และขอบเขตการเปรียบเทียบ",
         "en":"Native-thinking Off is a chat-template control; five worked CoT examples and the request for written steps remain. This single NVFP4 checkpoint/engine run has no paired BF16 baseline, so quantization's accuracy cost was not measured.",
         "th":"ปิด native thinking ในเทมเพลตแชต แต่ยังคงตัวอย่าง CoT ที่อธิบายเป็นขั้นตอน 5 ข้อและคำสั่งให้เขียนวิธีคิด การรันเช็กพอยต์ NVFP4 นี้ไม่ได้เทียบคู่กับ BF16 จึงไม่ได้วัดผลของการควอนไทซ์ต่อความแม่นยำ"},
        {"title_en":"Reproducibility has an observed limit","title_th":"ข้อจำกัดการทำซ้ำที่พบจริง",
         "en":f"Matching prompts/settings at temperature 0 and seed 12345 still gave {show(changed)}/{show(shared)} changed choices between concurrency 1 and 4. Cause unproven. The result applies to selected concurrency {show(c)} and its engine, chosen by throughput/stability rather than accuracy.",
         "th":f"ที่ temperature=0 และ seed=12345 พรอมป์ต์และค่าคำขอตรงกัน แต่เมื่อเทียบคำขอพร้อมกัน 1 กับ 4 ตัวเลือกเปลี่ยน {show(changed)}/{show(shared)} ข้อ สาเหตุยังไม่พิสูจน์ ผลจึงผูกกับจำนวนคำขอพร้อมกัน {show(c)} และเอนจินที่เลือกจากความเร็วและความเสถียร"},
    ]
    overview=[
        ["Strict accuracy",f"{pct_short(s['strict_accuracy'])} ({count(s['strict_correct'])}/{count(s['score_denominator'])})"],
        ["Reference accuracy",f"{pct_short(s['official_accuracy'])} ({count(s['official_correct'])}/{count(s['score_denominator'])})"],
        ["Invalid / truncated outputs",f"{invalid} invalid; {truncated} truncated; {overlap} overlap"],
        ["Aggregate output rate",speed], ["Mean request latency",latency_text],
        ["Peak system memory",memory_text], ["Evaluation elapsed (h:mm:ss)",duration(s.get("elapsed_seconds"))],
        ["Recorded pipeline (h:mm:ss)",duration(data.get("pipeline_timing",{}).get("wall_seconds"))],
    ]
    return {"overview":overview,"sections":sections,"snapshots":snapshots,
            "flags":{"invalid":invalid,"unparseable":unparseable,"out_of_range":outside,"truncated":truncated,"overlap":overlap,"union":invalid+truncated-overlap,"truncated_strict_correct":truncated_correct},
            "model_device_allocation_gib":loaded,"model_ngram_cpu_offload":engine.get("ngram_cpu_offload"),
            "documents":[{"path":name,"label":label} for name,label in [
                ("docs/reading-results.md","Reading the results (English)"),
                ("docs/reading-results.th.md","อ่านผลการทดสอบ (ภาษาไทย)"),
                ("docs/reproduction.md","Reproducing the benchmark"),
                ("assets/category_accuracy.svg","Full-split category accuracy chart (reference)")]
                if (project/name).exists()],"design_source":"https://arxiv.org/abs/2406.01574"}


def thai_summary(data):
    s = data["summary"]
    phase_note="ผลชุดย่อยเป็นผลเบื้องต้น" if s["phase"]!="full" else "ผลนี้ครอบคลุมข้อสอบเต็มชุด"
    finding=(f"สถานะ {s['status']} ประเมินแล้ว {count(s['evaluated_questions'])}/{count(s['expected_questions'])} ข้อ "
             f"คะแนน strict {pct_short(s['strict_accuracy'])} ({count(s['strict_correct'])}/{count(s['score_denominator'])}) "
             f"และแบบอ้างอิง {pct_short(s['official_accuracy'])} ({count(s['official_correct'])}/{count(s['score_denominator'])}) "
             f"{phase_note} ค่าละเอียดและจำนวนข้อยังอยู่ในภาคผนวก")
    paragraphs=[
        "การวัดอย่างอิสระนี้ใช้ OpenThai 2.2 NVFP4 ของทีม OpenThai (iApp/AIEAT) บน NVIDIA DGX Spark กับข้อสอบ MMLU-Pro ภาษาอังกฤษ 14 วิชา จึงเป็นการวัดการตอบข้อสอบชุดนี้โดยตรง",
        finding,
        f"มีคำตอบใช้ไม่ได้ {show(s.get('invalid_answers'))} ข้อ ถึงขีดจำกัดความยาว {show(s.get('truncated_answers'))} ข้อ และข้อผิดพลาดระบบ {count(s['failed_questions'])} ข้อ สถานะคำตอบอาจซ้อนกัน ทุกข้อยังอยู่ในตัวหาร คะแนนรวมไม่ใช่ความมั่นใจในคำตอบใหม่ และไม่ได้วัดคุณภาพคำอธิบายหรือภาษาไทยโดยตรง",
    ]
    audit=data.get("reproducibility_audit",{})
    if audit.get("shared_question_count") is not None:
        paragraphs.append(f"ข้อจำกัดสำคัญ: เมื่อเปลี่ยนคำขอพร้อมกันจาก 1 เป็น 4 ตัวเลือกเปลี่ยน {show(audit.get('different_parsed_answers'))}/{audit['shared_question_count']} ข้อ แม้พรอมป์ต์และค่าคำขอที่บันทึกไว้ตรงกัน สาเหตุยังไม่พิสูจน์ ผลจึงผูกกับเอนจินและจำนวนคำขอพร้อมกันที่เลือกจากความเร็วและความเสถียร ไม่ใช่จากความแม่นยำ")
    return paragraphs


def md_table(rows, headers):
    def clean(v):
        return show(v).replace("|", "\\|").replace("\n", "<br>")
    return "\n".join(["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"] + ["| " + " | ".join(clean(v) for v in row) + " |" for row in rows])


def metric_rows(data):
    s = data["summary"]
    pipeline=data.get("pipeline_timing",{})
    rows = [["Phase", s["phase"]], ["Benchmark status", s["status"]], ["Source execution status",s.get("source_execution_status")],
            ["Expected questions", s["expected_questions"]], ["Evaluated questions", s["evaluated_questions"]],
            ["Correct, strict", s["strict_correct"]],
            ["Incorrect or unattempted, strict", None if s["strict_correct"] is None else s["expected_questions"]-s["strict_correct"]],
            ["Incorrect answered questions, strict", None if s["strict_correct"] is None else s["evaluated_questions"]-s["strict_correct"]],
            ["Unattempted questions", s["unattempted_questions"]], ["Score denominator (questions)",s["score_denominator"]],
            ["Correct, official-style", s["official_correct"]],
            ["Incorrect or unattempted, official-style",None if s["official_correct"] is None else s["expected_questions"]-s["official_correct"]],
            ["Strict accuracy", pct_precise(s["strict_accuracy"])],
            ["Official-style accuracy", pct_precise(s["official_accuracy"])], ["Unresolved execution failures", s["failed_questions"]],
            ["Official original epsilon-denominator score",pct_precise(s.get("official_original_epsilon_score"))],
            ["Running strict accuracy among answered questions",pct_precise(s["running_strict_accuracy"])],
            ["Invalid answers", s.get("invalid_answers")], ["Truncated answers", s.get("truncated_answers")],
            ["Selected concurrency",data.get("calibration",{}).get("selected_concurrency")],
            ["Pipeline wall seconds"+(" (as of snapshot)" if pipeline.get("as_of_snapshot") else " (finished)"),pipeline.get("wall_seconds")],
            ["Evaluation elapsed seconds (generation included)", s.get("elapsed_seconds")],
            ["New inference active seconds",s.get("new_inference_active_seconds")],
            ["Reused quick phase seconds",s.get("reused_quick_elapsed_seconds")],
            ["Aggregate output tokens/s", s.get("output_tokens_per_second")],
            ["Aggregate input tokens/s", s.get("input_tokens_per_second")],
            ["Average generated tokens", pick(s, "average_generated_tokens", "mean_completion_tokens", "average_completion_tokens")],
            ["Average request latency seconds",s.get("average_latency_seconds")],
            ["Estimated full duration seconds",s.get("estimated_full_duration_seconds")],
            ["Peak unified memory bytes", s.get("peak_unified_memory_bytes")],
            ["Mean GPU utilization (%)", pick(s, "mean_gpu_utilization", "mean_gpu_utilization_percent")],
            ["Validation passed", s["validation_passed"]]]
    return rows


def calibration_rows(data):
    def rounded(value,places=3):
        return "n.a." if value is None else f"{float(value):.{places}f}"
    rows=[]
    for trial in data.get("calibration",{}).get("trials",[]):
        memory=trial.get("peak_unified_memory_bytes")
        stable=trial.get("stable")
        rows.append([trial.get("requested_concurrency"),"Yes" if stable is True else ("No" if stable is False else "n.a."),
                     rounded(trial.get("output_tokens_per_second")),rounded(trial.get("input_tokens_per_second")),
                     rounded(trial.get("average_latency_seconds")),rounded(memory/(1024**3) if memory is not None else None,2),
                     trial.get("failed_attempts"),trial.get("unresolved_failures"),trial.get("truncated_answers")])
    return rows


def methodology_text(data):
    return [
        "Target protocol: the original English TIGER-Lab/MMLU-Pro test questions, all 14 categories, category validation demonstrations for five-shot Chain-of-Thought, greedy decoding (temperature 0), at most 2,048 generated tokens, and seed 12345. The recorded configuration and prompt template below are authoritative for this run.",
        "The official local evaluator uses raw completion prompts and stop string Question:. Its context-budget logic can reduce the number of demonstrations. This project records any choice to retain five demonstrations, use a larger context, or apply a model chat wrapper as a deviation.",
        "Answer parsing and any seeded random fallback are reported separately from strict scoring. Strict scoring counts unparseable outputs as incorrect. Incorrect model answers are never retried merely because they are incorrect. Infrastructure failures remain visible and make execution incomplete until resolved.",
        "Scores use integer correct counts divided by the entire planned population, including failed and unattempted questions. Incomplete scores are lower bounds, not final measured accuracies. Running strict accuracy among successfully answered questions is shown separately. Exact numerators and denominators are retained alongside the displayed percentages. Quick-phase results are preliminary.",
        "Unified memory in use is MemTotal minus MemAvailable, includes all host workloads, and excludes reclaimable cache. GB10 does not provide conventional GPU memory accounting. Throughput divides request-reported generated or logical input tokens by active phase wall time. Logical input tokens include prefix-cached tokens. Missing measurements are marked explicitly.",
        "When quick responses are reused in the full result, full evaluation elapsed time includes quick elapsed time once. Evaluation elapsed includes answer generation. Full throughput uses only newly issued inference tokens and their newly active inference seconds. The reused quick token totals must not be divided by the new full-phase interval to invent a higher throughput.",
        "The duration estimate from the balanced 140-question quick sample is preliminary. The full split has a different subject mix, and response lengths, batching, caching, and infrastructure retries can change duration. It is an estimate rather than a promised completion time.",
        "Prefix caching remains enabled throughout calibration. The same 56 prompts are repeated in the fixed concurrency order 1, 4, 8, 12, 16, 32, so later trials can use a warm cache. These are not isolated cold-cache prefill measurements. A pinned seed and configuration do not guarantee bit-identical GPU outputs across batching or kernel implementations; request concurrency and token usage are retained in the records.",
        "The client dispatches batches of up to the selected concurrency and waits for a batch to finish before dispatching the next. Occupancy falls as shorter requests finish; it is not kept constantly at the concurrency limit. Reported throughput measures this actual client dispatch pattern.",
    ]


def write_markdown(data, path):
    s = data["summary"]
    project=next((parent.parent for parent in path.parents if parent.name=="reports"),Path(__file__).resolve().parent)
    local=lambda name:os.path.relpath(project/name,path.parent).replace(os.sep,"/")
    categories = [[r["category"], r["evaluated_questions"], r["strict_correct"], pct(r["strict_accuracy"]), r["official_correct"], pct(r["official_accuracy"]), r["invalid_answers"], r["truncated_answers"], r["failed_questions"]] for r in data["categories"]]
    content = ["# OpenThai 2.2 NVFP4: Independent MMLU-Pro Benchmark", f"Generated: {data['generated_at']} (Asia/Bangkok)",
               f"**Benchmark status: {s['status']}**. Phase: {s['phase']}.",
               "Independently conducted benchmark of the published OpenThai 2.2 NVFP4 checkpoint.",
               "## At a glance",md_table(data["reader_guide"]["overview"],["Metric","This phase"]),
               "Overview values use human units and two decimals. Exact counts, full-precision scores and raw measurements remain in the technical appendix and JSON.",
               "## สรุปผลการทดสอบ", *thai_summary(data),
               "## Reader's guide",
               "Benchmark design: [original MMLU-Pro paper](https://arxiv.org/abs/2406.01574). The actual run uses the pinned [official dataset](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro)."]
    content.extend(f"### {section['title_en']}\n\n{section['en']}" for section in data["reader_guide"]["sections"])
    content.extend(["Latency percentiles and time to first token (TTFT) were not measured.",
                    "## คู่มืออ่านผล",
                    "อ่านแนวคิดของชุดทดสอบจาก[บทความ MMLU-Pro](https://arxiv.org/abs/2406.01574) และตรวจ[ชุดข้อมูลต้นฉบับ](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro) ส่วนตัวเลขในรายงานมาจากผลการรันที่บันทึกไว้"])
    content.extend(f"### {section['title_th']}\n\n{section['th']}" for section in data["reader_guide"]["sections"])
    content.extend(["การรันนี้ไม่ได้วัดเปอร์เซ็นไทล์ของเวลาแฝงหรือเวลาถึงโทเคนแรก (TTFT)",
                    "## Further reading",
                    *[f"- [{item['label']}]({local(item['path'])})" for item in data["reader_guide"]["documents"]],
                    "## Technical appendix",
                    "### Exact measured results",md_table(metric_rows(data), ["Metric", "Value"]),
               "### Concurrency calibration",f"Selected concurrency: {show(data.get('calibration',{}).get('selected_concurrency'))}.",
               md_table(calibration_rows(data),["Requested concurrency","Stable","Output tokens/s","Input tokens/s","Mean latency (s)","Peak host memory (GiB)","Failed attempts","Unresolved failures","Truncated"]) if calibration_rows(data) else "Calibration trials have not been recorded yet.",
               "Calibration selection uses throughput and infrastructure stability. Skipped trials and detailed output-token distributions remain in checkpoints/calibration.json.",
               "### Observed reproducibility limitation", *(reproducibility_paragraphs(data) or ["No empirical cross-concurrency audit has been recorded."]),
               "### Accuracy by category", md_table(categories, ["Category", "Evaluated", "Strict correct", "Strict accuracy", "Official correct", "Official accuracy", "Invalid", "Truncated", "Failures"]),
               "### Methodology", *methodology_text(data), "### Prompt template", "```text\n" + data["prompt_template"].rstrip() + "\n```",
               "### Limitations and deviations"])
    deviations = s.get("deviations", [])
    content.extend([f"- {show(d)}" for d in deviations] if deviations else ["No deviations have been recorded yet. This is not proof of protocol equivalence; review the validation evidence and configuration."])
    if s["status"] != "COMPLETE":
        content.append("Execution is not complete for this phase. Reported partial scores retain all planned questions in the denominator.")
    content.extend(["### Hardware and software evidence", "```json\n" + json.dumps(data["environment"], ensure_ascii=False, indent=2) + "\n```",
                    "### Model, dataset, and evaluator provenance", "```json\n" + json.dumps(data["provenance"], ensure_ascii=False, indent=2) + "\n```",
                    "### Inference engine and exact model integrity", "```json\n" + json.dumps(data["engine"], ensure_ascii=False, indent=2) + "\n```",
                    "### Pipeline timing evidence", "```json\n"+json.dumps(data["pipeline_timing"],ensure_ascii=False,indent=2)+"\n```",
                    "### Reproducibility audit evidence", "```json\n"+json.dumps(data["reproducibility_audit"],ensure_ascii=False,indent=2)+"\n```",
                    *[f"- [{item['path']}]({local(item['path'])}) SHA-256: `{item['sha256']}`" for item in data.get("reproducibility_audit",{}).get("source_files",[])],
                    "### Reproducible configuration", "```json\n" + json.dumps(data["config"], ensure_ascii=False, indent=2) + "\n```",
                    "### Validation evidence", "```json\n" + json.dumps(data["validation"], ensure_ascii=False, indent=2) + "\n```",
                    "### Reproduction", "Run from the project directory. Keep the saved configuration and pinned revisions unchanged.",
                    "```bash\n./setup.sh\n./start.sh\n./status.sh\n./resume.sh\n./stop.sh\npython3 generate_report.py --project .\n```",
                    "Use start.sh only after checking the existing run state. resume.sh must preserve completed question IDs. stop.sh should stop only this benchmark's processes.",
                    "### Official references", *[f"- [{label}]({url})" for label, url in data["references"]],
                    "### Source files", *[f"- {key}: [{value}]({local(value)})" for key, value in data["input_files"].items()]])
    path.write_text("\n\n".join(content) + "\n", encoding="utf-8")


def write_pdf(data, path):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, CondPageBreak
    font = Path("/usr/share/fonts/truetype/tlwg/Garuda.ttf")
    bold = Path("/usr/share/fonts/truetype/tlwg/Garuda-Bold.ttf")
    if not font.exists():
        raise RuntimeError("A Thai-capable TrueType font is required: install Garuda or set up an equivalent font in write_pdf")
    pdfmetrics.registerFont(TTFont("ReportThai", str(font)))
    pdfmetrics.registerFont(TTFont("ReportThaiBold", str(bold if bold.exists() else font)))
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("ReportTitle", fontName="ReportThaiBold", fontSize=21, leading=27, textColor=colors.HexColor("#143C50"), spaceAfter=12))
    styles.add(ParagraphStyle("ReportH1", fontName="ReportThaiBold", fontSize=14, leading=20, textColor=colors.HexColor("#143C50"), spaceBefore=14, spaceAfter=7))
    styles.add(ParagraphStyle("ReportBody", fontName="ReportThai", fontSize=9.5, leading=15, spaceAfter=7, wordWrap="CJK"))
    styles.add(ParagraphStyle("ReportSmall", fontName="ReportThai", fontSize=8, leading=11, wordWrap="CJK"))
    styles.add(ParagraphStyle("ReportThaiBody", fontName="ReportThai", fontSize=10.5, leading=17, spaceAfter=10, wordWrap="CJK"))
    styles.add(ParagraphStyle("ReaderBody",fontName="ReportThai",fontSize=10.3,leading=14.5,spaceAfter=4,wordWrap="CJK"))
    styles.add(ParagraphStyle("ReaderThai",fontName="ReportThai",fontSize=10.3,leading=15.2,spaceAfter=4,wordWrap="CJK"))
    styles.add(ParagraphStyle("ReaderHead",fontName="ReportThaiBold",fontSize=10.5,leading=15,spaceBefore=5,spaceAfter=2,keepWithNext=True))
    esc = lambda value: html.escape(show(value)).replace("\n", "<br/>")
    p = lambda text, style="ReportBody": Paragraph(esc(text), styles[style])
    story = []
    def heading(text):
        story.append(CondPageBreak(40*mm))
        story.append(p(text, "ReportH1"))
    def table(rows, widths=None, header=True, body_style="ReportSmall"):
        expanded=[]
        for row in rows:
            # Long process listings remain complete, but cannot occupy one
            # unsplittable ReportLab table row taller than a page.
            chunks=[]
            for value in row:
                text=show(value)
                chunks.append([text[i:i+1200] for i in range(0,len(text),1200)] or [""])
            for i in range(max(map(len,chunks))):
                expanded.append([parts[i] if i<len(parts) else "" for parts in chunks])
        if widths and sum(widths)>166*mm:
            widths=[value*166*mm/sum(widths) for value in widths]
        wrapped = [[p(value, body_style) for value in row] for row in expanded]
        out = Table(wrapped, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
        commands = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0,0),(-1,-1),6), ("RIGHTPADDING", (0,0),(-1,-1),6), ("TOPPADDING", (0,0),(-1,-1),5), ("BOTTOMPADDING",(0,0),(-1,-1),5), ("LINEBELOW", (0,0),(-1,0),0.6,colors.HexColor("#A9C0CA"))]
        if header: commands += [("BACKGROUND",(0,0),(-1,0),colors.HexColor("#E6EFF3"))]
        for i in range(1, len(expanded)):
            if i % 2 == 0: commands.append(("BACKGROUND", (0,i),(-1,i),colors.HexColor("#F7F9FA")))
        out.setStyle(TableStyle(commands))
        story.append(out)
        story.append(Spacer(1, 4*mm))
    s = data["summary"]
    story.append(p("OpenThai 2.2 NVFP4\nIndependent MMLU-Pro Benchmark", "ReportTitle"))
    story.append(p(f"Benchmark status: {s['status']} | Phase: {s['phase']}"))
    story.append(p(f"Generated {data['generated_at']} (Asia/Bangkok)", "ReportSmall"))
    heading("At a glance")
    table([["Metric","This phase"],*data["reader_guide"]["overview"]],[76*mm,90*mm],body_style="ReaderBody")
    story.append(p("Overview: two decimals and human units. Exact counts and precision remain in the technical appendix and JSON.","ReportSmall"))
    heading("สรุปผลการทดสอบ")
    for text in thai_summary(data): story.append(p(text, "ReportThaiBody"))
    story.append(p("Independently conducted benchmark of the published OpenThai 2.2 NVFP4 checkpoint."))
    story.append(PageBreak())
    for lang,title in [("en","Reader's guide"),("th","คู่มืออ่านผล")]:
        heading(title)
        if lang=="en":
            story.append(p("Report status combines execution coverage, protocol validation and saved-record consistency. Raw source execution status alone describes coverage.","ReaderBody"))
        else:
            story.append(p("สถานะรายงานรวมความครบถ้วน การตรวจวิธีทดสอบ และความสอดคล้องของข้อมูล ส่วนสถานะการรันดิบระบุความครบถ้วนของการประมวลผลเท่านั้น","ReaderThai"))
        for section in data["reader_guide"]["sections"]:
            story.append(p(section["title_"+lang],"ReaderHead"))
            story.append(p(section[lang],"ReaderThai" if lang=="th" else "ReaderBody"))
        story.append(p("Latency percentiles and TTFT were not measured." if lang=="en" else "ไม่ได้วัดเปอร์เซ็นไทล์เวลาแฝงหรือเวลาถึงโทเคนแรก (TTFT)","ReportSmall"))
        story.append(Paragraph('Benchmark design: <link href="https://arxiv.org/abs/2406.01574" color="#205E7A">MMLU-Pro paper</link>; data: <link href="https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro" color="#205E7A">official dataset</link>. Run figures come from saved project outputs.',styles["ReportSmall"]))
        story.append(PageBreak())
    heading("Technical appendix: exact measured results")
    table([["Metric", "Measured value"], *metric_rows(data)], [79*mm, 93*mm])
    heading("Concurrency calibration")
    story.append(p(f"Selected concurrency: {show(data.get('calibration',{}).get('selected_concurrency'))}. In the table, c is requested batch concurrency."))
    trials=calibration_rows(data)
    if trials:
        table([["c","Stable","Output tok/s","Input tok/s","Mean latency (s)","Peak host\nGiB","Failed\nattempts","Unresolved\nfailures","Truncated"],*trials],[12*mm,15*mm,23*mm,23*mm,23*mm,21*mm,21*mm,23*mm,19*mm])
    else:
        story.append(p("Calibration trials have not been recorded yet."))
    story.append(p("Selection uses measured throughput and infrastructure stability. Detailed token distributions and skipped-trial explanations are retained in checkpoints/calibration.json."))
    observed=reproducibility_paragraphs(data)
    if observed:
        heading("Observed reproducibility limitation")
        for text in observed:
            story.append(p(text))
    story.append(PageBreak())
    heading("Accuracy by category")
    rows = [["Category", "N", "Correct\nstrict", "Strict %", "Official %", "Invalid", "Trunc.", "Failed"]]
    for r in data["categories"]:
        short_pct = lambda a: "n.a." if a is None else f"{a*100:.5f}"
        nv=lambda value: "n.a." if value is None else value
        rows.append([r["category"],nv(r["evaluated_questions"]),nv(r["strict_correct"]),short_pct(r["strict_accuracy"]),short_pct(r["official_accuracy"]),nv(r["invalid_answers"]),nv(r["truncated_answers"]),nv(r["failed_questions"])])
    table(rows, [36*mm,15*mm,21*mm,25*mm,25*mm,16*mm,16*mm,18*mm])
    heading("Evaluation methodology")
    for text in methodology_text(data): story.append(p(text))
    heading("Limitations and deviations")
    for text in s.get("deviations", []) or ["No deviations have been recorded yet. Review validation evidence before asserting protocol equivalence."]: story.append(p(text))
    heading("Prompt template")
    # Paragraphs wrap long prompts without altering the machine-readable original.
    for line in data["prompt_template"].splitlines(): story.append(p(line or " ", "ReportSmall"))
    for title, obj in [("Hardware and software evidence", data["environment"]), ("Model, dataset, and evaluator provenance", data["provenance"]), ("Inference engine and model integrity",data["engine"]), ("Pipeline timing evidence",data["pipeline_timing"]), ("Reproducibility audit evidence",data["reproducibility_audit"]), ("Reproducible configuration", data["config"]), ("Validation evidence", data["validation"])]:
        heading(title)
        rows = flattened(obj)
        table([["Field", "Recorded value"], *(rows or [["Evidence", "Not recorded"]])], [63*mm,109*mm])
    heading("Reproduction")
    for item in data["reader_guide"]["documents"]:
        story.append(p(f"{item['label']}: {item['path']}","ReportSmall"))
    for text in ["Use the pinned model, dataset and evaluator revisions in the saved configuration. From the project directory:", "./setup.sh", "./start.sh", "./status.sh", "./resume.sh", "./stop.sh", "python3 generate_report.py --project .", "Start runs calibration, quick evaluation and then the full evaluation when validation succeeds. Resume preserves completed unique question IDs. Monitoring reads actual recorded measurements."]:
        story.append(p(text))
    heading("Official references")
    for label,url in data["references"]:
        story.append(Paragraph(f'{esc(label)}<br/><link href="{html.escape(url,quote=True)}" color="#205E7A">{esc(url)}</link>',styles["ReportSmall"]))
        story.append(Spacer(1,3*mm))
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#A9C0CA"))
        canvas.line(19*mm,16*mm,191*mm,16*mm)
        canvas.setFont("ReportThai",7)
        canvas.setFillColor(colors.HexColor("#56717E"))
        canvas.drawString(19*mm,11*mm,"OpenThai 2.2 | Independent benchmark")
        canvas.drawRightString(191*mm,11*mm,f"Page {doc.page}")
        canvas.restoreState()
    temp=path.with_suffix(".pdf.tmp")
    doc=SimpleDocTemplate(str(temp),pagesize=A4,leftMargin=19*mm,rightMargin=19*mm,topMargin=18*mm,bottomMargin=23*mm,title="Independent OpenThai 2.2 MMLU-Pro Benchmark",author="Independent benchmark")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--phase", choices=["quick", "full"])
    parser.add_argument("--skip-xlsx", action="store_true", help="Generate Markdown/PDF without invoking the optional XLSX runtime")
    parser.add_argument("--pdf-only", type=Path, help=argparse.SUPPRESS)
    args=parser.parse_args()
    project=args.project.resolve()
    reports=project/"reports"
    reports.mkdir(parents=True,exist_ok=True)
    if args.pdf_only:
        data=read_json(args.pdf_only)
        write_pdf(data,reports/"benchmark_report.pdf")
        return
    data=load_report(project,args.phase)
    data_path=reports/"report_data.json"
    data_path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    write_markdown(data,reports/"benchmark_report.md")
    errors=[]
    try:
        if importlib.util.find_spec("reportlab"):
            write_pdf(data,reports/"benchmark_report.pdf")
        else:
            python=os.environ.get("REPORT_PYTHON",str(RUNTIME/"python/bin/python3"))
            subprocess.run([python,str(Path(__file__).resolve()),"--project",str(project),"--pdf-only",str(data_path)],check=True)
    except Exception as e:
        errors.append(f"PDF: {e}")
    if not args.skip_xlsx:
        try:
            node=os.environ.get("REPORT_NODE",str(RUNTIME/"node/bin/node"))
            if not Path(node).exists(): node=shutil.which("node") or node
            subprocess.run([node,str(project/"report_workbook.mjs"),str(data_path),str(reports/"benchmark_results.xlsx")],check=True)
        except Exception as e:
            errors.append(f"XLSX: {e}")
    if not errors:
        snapshot=reports/data["summary"]["phase"]
        snapshot.mkdir(parents=True,exist_ok=True)
        for name in ["benchmark_report.pdf"]+([] if args.skip_xlsx else ["benchmark_results.xlsx"]):
            shutil.copy2(reports/name,snapshot/name)
        write_markdown(data,snapshot/"benchmark_report.md")
    print(json.dumps({"report_status":data["summary"]["status"],"phase":data["summary"]["phase"],"evaluated":data["summary"]["evaluated_questions"],"consistency_errors":data["report_consistency_checks"],"xlsx":"skipped" if args.skip_xlsx else "generated" if not any(e.startswith("XLSX:") for e in errors) else "failed","errors":errors},ensure_ascii=False))
    if errors: sys.exit(1)


if __name__=="__main__": main()
