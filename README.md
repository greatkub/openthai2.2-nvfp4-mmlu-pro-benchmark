# OpenThai 2.2 NVFP4 on MMLU-Pro

An independently measured benchmark of the published OpenThai 2.2 NVFP4
checkpoint on a single NVIDIA DGX Spark. Includes results, evaluation scripts,
performance measurements, and evidence needed to inspect the run.

**[อ่านวิธีตีความผลภาษาไทย](docs/reading-results.th.md)** ·
[How to read the results](docs/reading-results.md) ·
[Reproduce the run](docs/reproduction.md) ·
[Regenerate reports](docs/reporting.md)

## The result in one minute

**Strict accuracy: 79.21% — 9,530 correct answers out of 12,032 questions.**

The full run completed on **23 December 2026**, covering all **14 subjects**.
The questions are in English. This measures performance on the recorded
MMLU-Pro test with the checkpoint and settings below. Thai language ability
and application-specific quality need separate evaluations.

| What to look at | Measured result | How to read it |
| --- | ---: | --- |
| Strict accuracy | **79.21%** (9,530 / 12,032) | Primary headline: invalid answers count as wrong. |
| Official-style accuracy | **79.21%** (9,531 / 12,032) | The upstream fallback procedure adds one correct answer. |
| Test coverage | **12,032 / 12,032** | Full test split, all 14 subjects, no unresolved request failures. |
| Invalid answers | **21** (0.17%) | 20 unparseable responses and one parsed letter outside the available choices. |
| Truncated responses | **161** (1.34%) | Responses that reached the 2,048-token output limit; all are retained. |

The two accuracies round to the same headline. Exact counts differ by one,
or **0.00831 percentage points**. Invalid and truncated counts overlap:
**7 responses belong to both groups**, so do not add them as separate failures.
Full-precision values remain in [summary.json](results/full/summary.json).

## Why run this benchmark?

MMLU-Pro probes knowledge and reasoning with academic multiple-choice
questions across multiple subjects, with up to ten choices per question.
Its authors designed it as a more challenging extension of MMLU.
[Read the original paper](https://arxiv.org/abs/2406.01574).

This repository makes three things visible together:

1. **Answer quality:** how many questions this exact checkpoint answered correctly.
2. **Practical execution:** measured runtime, throughput, and system memory use on this machine.
3. **Auditability:** pinned revisions, prompting, scoring rules, and per-question records behind the headline.

The checkpoint, numerical format, prompt, and inference settings identify the
conditions behind the measurement. Recording them makes comparisons easier to
inspect and reproduce.

79.21% describes this test and configuration. It is not a probability that an
arbitrary real-world answer will be correct.

## Look beyond the overall score

![Strict MMLU-Pro accuracy by subject, with correct counts and question totals](assets/category_accuracy.svg)

The dashed line is the overall **question-weighted** strict accuracy. Subjects
contain different numbers of questions; averaging the 14 subject percentages
directly gives a different statistic.

For example, this run scored **89.54% in biology** (642/717) and **60.31% in
law** (664/1,101). These describe benchmark questions, not professional
competence in either field. [See all subject counts](results/full/category_scores.csv).

## Performance: which number answers which question?

| Question | Measured result | Interpretation |
| --- | ---: | --- |
| How long did evaluation take? | **5h 51m 06s** | Includes reused quick execution time once. |
| How long did the benchmark process run? | **6h 22m 54s** | Includes validation, calibration, and reporting within that process. Earlier preparation and later report refreshes are separate. |
| How much output was produced per second? | **177.38 tokens/s** | Aggregate throughput of newly issued full-phase requests, at concurrency up to 32. |
| How long did a request take on average? | **23.98 seconds** | Mean client-observed request latency, including waiting and generation. |
| What was the sampled peak memory use? | **91.07 GiB** | System-wide unified memory in use, including other workloads. |

A token is a model text unit, not necessarily a word. Aggregate throughput
and individual latency answer different questions. This client submits
batches of up to 32 requests and waits for each batch to finish; occupancy is
not constantly 32. Logical input throughput includes cached prompt tokens.
[Read the measurement definitions](docs/reading-results.md#speed-memory-and-time).

## Conditions to check before comparing another score

| Setting | This run |
| --- | --- |
| Checkpoint | [iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4, pinned revision](https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4/tree/bdd53243ed1491a4d93299df7e3c4d43bac3b0dc) |
| Hardware | One DGX Spark / GB10, ARM64 |
| Precision | Published NVFP4 experts, FP8 n-gram table, remaining BF16 tensors; native W4A4 expert backend observed |
| Prompt | Five category validation examples with CoT; unchanged official text inside the native chat wrapper |
| Native thinking mode | Disabled; few-shot CoT text remains in the prompt |
| Generation | Temperature 0, seed 12345, at most 2,048 generated tokens |
| Execution | Concurrency 32, selected by measured throughput and stability |

The chat wrapper and retaining all five examples are documented differences
from the upstream raw-completion script, which can reduce example count to
fit its context budget. This run measures the exact quantized checkpoint;
it does not quantify an accuracy difference from BF16.

**Observed batching sensitivity:** the concurrency-1 and concurrency-4 trials
used the same 56 prompts and request settings, but 15 parsed choices differed.
Source inspection confirmed greedy decoding; the exact cause is unproven.
This compares two configurations, not repeated full runs. Keep concurrency,
engine, prompting, and precision in view when comparing results.

## Where should I start?

| If you want to… | Open this |
| --- | --- |
| Understand the metrics | [Reader guide](docs/reading-results.md) / [คู่มือภาษาไทย](docs/reading-results.th.md) |
| Read findings and the technical appendix | [Full PDF](reports/full/benchmark_report.pdf) / [Markdown](reports/full/benchmark_report.md) |
| Explore subjects and individual predictions | [Excel workbook](reports/full/benchmark_results.xlsx) — start with Summary, then Categories |
| Use exact values in your own analysis | [Summary JSON](results/full/summary.json) / [Category CSV](results/full/category_scores.csv) |
| Inspect a model response | [Predictions JSONL](results/full/predictions.jsonl), joined by `question_id` |
| Verify independent scoring | [Full audit](provenance/full_audit.json) |
| Reproduce or inspect the methodology | [Reproduction guide](docs/reproduction.md) / [Configuration](config.yaml) |

The earlier **140-question quick sample scored 72.14%**. The full result is
79.21%. Quick covers a small balanced subset; full covers the entire test.
The difference is not an improvement to the model.
Quick artifacts are preserved in [their own folder](reports/quick/).

## Run or refresh

Reading the saved PDF, Markdown, or workbook requires no benchmark setup.
Clone this public snapshot to inspect all recorded questions and results:

```bash
git clone https://github.com/greatkub/openthai2.2-nvfp4-mmlu-pro-benchmark.git
cd openthai2.2-nvfp4-mmlu-pro-benchmark
python3 maintenance.py source-check
python3 maintenance.py completed
python3 -m unittest discover -s tests -v
```

These checks use the recorded data and a local synthetic HTTP server; they
require no GPU or model download. See [reporting setup](docs/reporting.md) to
refresh the reports. PDF generation needs ReportLab and Thai fonts; XLSX
generation requires an authorized Codex Artifact Tool runtime. The finished
workbooks are included for everyone to read.

With those reporting dependencies available, `./start.sh` verifies this
completed run and refreshes its reports without scheduling more inference.
**Run `./setup.sh` only when preparing a fresh experiment**; it downloads the
pinned model and prepares the data. See the
[reproduction guide](docs/reproduction.md) for prerequisites and run state.

This public snapshot retains measurements and curated execution evidence.
[Publication notes](docs/publication.md) explain omitted machine metadata,
archived timing, and the distinction between execution and later report hashes.

## Sources

- [MMLU-Pro paper](https://arxiv.org/abs/2406.01574)
- [Official dataset](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro)
- [Pinned upstream evaluator](https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/f418b116db00b065c2aea046518d8fcf74d39872/evaluate_from_local.py)
- [Published model](https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4)

- [Third-party material and attribution](THIRD_PARTY_NOTICES.md)

The upstream code license is retained in [references/LICENSE](references/LICENSE).
Data and model licenses remain those of their respective publishers. See
[third-party notices](THIRD_PARTY_NOTICES.md) for pinned sources and attribution.
