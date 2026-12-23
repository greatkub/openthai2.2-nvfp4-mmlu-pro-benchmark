# Reproduce and audit the benchmark

[Overview](../README.md) · [How to read the results](reading-results.md) · [ภาษาไทย](reading-results.th.md)

These are the exact recorded inputs, execution steps, and audit details for the completed run. Start with the reader guide if you want to interpret the results before running the software.

## Frozen inputs

| Input | Pinned value |
| --- | --- |
| Model | `iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4` |
| Model revision | `bdd53243ed1491a4d93299df7e3c4d43bac3b0dc` |
| Dataset | `TIGER-Lab/MMLU-Pro` |
| Dataset revision | `b189ec765aa7ed75c8acfea42df31fdae71f97be` |
| Official evaluator revision | `f418b116db00b065c2aea046518d8fcf74d39872` |
| ARM64 vLLM container | `vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67` |
| Test / validation | 12,032 / 70 questions; 14 categories |
| Decoding | Temperature 0, seed 12345, 2,048 maximum generated tokens |
| Demonstrations | All five validation examples for the question's category |
| Native thinking | Explicitly disabled with `chat_template_kwargs.enable_thinking=False` |
| Context / KV | 16,384 tokens; engine `auto` KV dtype, no additional cache quantization |

The exact published mixed checkpoint is retained: NVFP4 routed experts, FP8
n-gram embedding, and the remaining published BF16 tensors. No model or
quantization substitute is permitted by this implementation. All model files
are verified against the published revision's Git/LFS content hashes. The
actual loaded backend and activation precision are preserved in the
published [engine excerpt](../provenance/engine_backend_excerpt.txt);
checkpoint format alone does not prove native W4A4 arithmetic.

`config.yaml` contains JSON, which is valid YAML 1.2. The standard-library
runner can read it without installing a system-wide YAML package.

## Inspect the completed public snapshot

Follow the [README commands](../README.md#run-or-refresh) for CPU-only integrity
and scoring checks. The prepared dataset and recorded responses are included.
No model cache or container image is included. Read
[publication notes](publication.md) for the curated metadata, and
[reporting setup](reporting.md) before regenerating PDF or XLSX exports.

## Run a fresh experiment on a DGX Spark

For a fresh run, use a normal terminal with Docker/GPU permissions. The engine binds only
`127.0.0.1:18083` on the host. Existing containers are not stopped or modified.

These commands assume a separate experiment directory without completed
results or checkpoints. This public checkout already has completed results;
running `start.sh` here verifies them and refreshes reports. Preserve this
published snapshot when preparing a new experiment.

```bash
cd openthai2.2-nvfp4-mmlu-pro-benchmark
./setup.sh
./start.sh
./status.sh
```

`setup.sh` downloads only the exact pinned snapshot, verifies the files,
prepares the pinned dataset, and runs evaluator parity/reliability tests. It
uses Docker and an isolated `.venv` for PyArrow. It does not install global
Python packages or modify NVIDIA drivers. The initial snapshot is about
46.9 GB; the image and runtime caches require additional disk space.

On an existing completed checkout, `start.sh` verifies the recorded results
and refreshes reports locally without starting inference. Reporting dependencies
are required for refresh; reading already saved reports requires no setup.

For a fresh or unfinished run, `start.sh` launches a persistent tmux supervisor.
The pipeline waits for engine readiness, validates every rendered prompt length, runs a non-test arithmetic
smoke test, calibrates concurrency, runs the quick subset, saves its reports,
then automatically runs the full test split after validation succeeds. It
continues after terminal disconnect. Do not run a second copy against the
same result directory.

```bash
./status.sh --once                    # One actual telemetry snapshot
tail -f logs/benchmark.log           # Progress and quick result JSON
./engine.sh logs                     # Actual engine/backend startup log
./resume.sh                          # Resume without re-answering successes
./stop.sh                            # Save in-flight requests and stop evaluator
./stop.sh --engine                   # Also stop only this project's engine
python3 generate_report.py --project "$PWD"
python3 generate_report.py --project "$PWD" --phase quick
```

The tmux session name is saved in `checkpoints/tmux_session`. The current
process identity is in `checkpoints/process.json`. `stop.sh` checks that identity
and working directory before sending SIGTERM. Active requests may finish up to
the configured 900-second timeout before a graceful stop completes.

## Methodology and declared deviations

The original English questions and options are used. Exact `N/A` options are
removed as in the official evaluator. The original validation examples and
official prompt text are preserved, and the current test row's answer/CoT is
never read while constructing its prompt. Questions are not translated. No
RAG, external tools, external inference APIs, speculative model, or answer-based
retries are used.

The pinned official local evaluator uses raw prompts, temperature 0, maximum
2,048 output tokens, and stop string `Question:`. It initially selects five
validation examples but can remove examples to fit its 4,096-token context.
This run preserves all five demonstrations as requested and uses a larger
context. Every actual native-chat prompt is tokenized before execution;
overlong prompts stop validation rather than silently dropping examples.

The model supports explicit thinking control through its native chat protocol.
Each unchanged official five-shot prompt is one user message, with
`enable_thinking=False`. The Qwen4 native renderer adds its own reasoning-off
system turn and an empty thinking prefix. This wrapper is a deliberate
deviation from the official raw-completion runner. It preserves the visible
few-shot CoT reasoning. The request settings, source prompt hashes and rendered
token hashes are retained. Any unexpected nonempty native reasoning is flagged.
This result must be described with these conditions, rather than claimed to be
a byte-identical run of the original local script.

`official.py` matches the pinned three-stage regex extraction. The original
scorer randomly guesses when extraction is empty, and calls scoring twice per
category. The reproduced fallback uses seed 12345, sorted categories, original
dataset row order, and both RNG-consuming passes. Results include:

* Strict correct/total: unparseable outputs are incorrect.
* Official-style fallback correct/total: the final upstream fallback pass.
* Original epsilon-denominator value: `official_correct / (total + 0.000001)`.

Infrastructure failures receive no random guesses and remain in the expected
denominator. Incomplete scores are lower bounds, not completed benchmark
accuracies. Running accuracy is separately labeled. Invalid and truncated
responses are kept and scored once, not retried because of their content.

## Performance selection and reliability

Calibration uses a seeded representative subset of 56 questions (four per
category), fixed before inference. It evaluates client concurrency
1, 4, 8, 12, 16, and 32 when measured available memory permits 32. Selection
uses measured generated tokens/second among stable runs; accuracy is never
used to choose a configuration. Every calibration run keeps the same model,
precision, prompts, seed, maximum tokens and extraction methodology.

The quick set is 140 seeded questions, ten per category. Quick predictions
are reused in the full run with matching configuration and prompt fingerprints.
Calibration outputs are separate and are not silently substituted into the
scored run. The full canonical predictions file contains one final record per
question. Append-only phase journals preserve infrastructure attempts and
support crash recovery; checkpoint writes use atomic replacement and fsync.
A lock prevents simultaneous writers and per-record provenance guards resume.
The original execution source hashes are preserved in
`provenance/execution_source_hashes.json`. The current tooling hashes are in
`checkpoints/source_code_hashes.json`; `start.sh` checks them before resuming.
Post-run maintenance records distinguish the completed execution from later
reporting changes. Generation settings, prompts, and measurements remain
unchanged. A completed run can regenerate reports without loading the model.

Actual calibration detected cross-concurrency sensitivity: for the same 56
questions, raw prompts, token counts, and generation parameters, concurrency 1
and 4 produced 56 different response texts and 15 different parsed answers.
The server source preserves temperature zero through greedy argmax sampling.
It also contains batch-size-dependent math paths; their exact causal
contribution has not been established. `provenance/batch_reproducibility.json`
preserves the observed comparisons and source journal hashes, and the sampling
audit records the code trace. The measured score is conditional on the selected
concurrency and recorded runtime. Fixed seeds do not establish bitwise equality
across batching configurations. Selection uses throughput, never accuracy.

Infrastructure failures have at most three attempts. Incorrect answers,
invalid parses and length-limited outputs are never retried. OOM or low measured
memory reduces concurrency. A dead engine may be restarted only if it bears
this project's ownership label. Exhausted failures remain visible and mark
execution as incomplete. There is no silent removal of failed questions.

Throughput is actual response-reported generated/logical input tokens divided
by measured active phase wall time. Input throughput includes cached prompt
tokens and is not a claim about physical prefill kernel throughput. Quick
responses reused in full scoring do not inflate full-phase throughput. Full
accuracy elapsed time includes their quick execution time. Calibration and
initial model download/startup are separately recorded rather than treated as
scoring time. Output length distribution, mean latency, failed attempts and
truncations are retained in summaries and journals.

Unified memory is measured as `/proc/meminfo` MemTotal minus MemAvailable,
sampled every two seconds. It includes all host workloads and excludes
reclaimable file cache. GPU utilization comes from `nvidia-smi`; unsupported
dedicated GPU memory accounting on GB10 is not invented. Displayed telemetry
includes its sample age. Peak memory is a sampled peak, not an exact continuous
maximum.

After an abrupt kill or power loss, active-time recovery is limited to durable
timing milestones from completed requests. Unrecorded in-flight work can make
recovered time a lower bound. Graceful stops preserve the final measured active
time. This limitation does not alter the saved answers or their scoring.

## Results and reports

* `results/quick/`: preliminary 140-question predictions, summary and categories.
* `results/full/`: full-run journal, predictions, summary and categories.
* `results/predictions.jsonl`: canonical final records for the latest scored phase.
* `results/summary.json`, `category_scores.csv`, `performance.csv`: current results.
* `checkpoints/`: hashes, source/model/software evidence, progress, selected
  concurrency and resumable state.
* `reports/benchmark_report.md`, `.pdf`, `benchmark_results.xlsx`: regenerated
  report and editable workbook. Quick reports are separately saved as well.

Strict and official-style accuracies are reported separately as exact correct
counts over the complete test split. Execution is complete only when all
expected questions have results and no infrastructure failures remain.
Validation and consistency checks accompany the scores. Incomplete scores
are labeled as such, and model developer or base-model claims are not imported
as this model's measured accuracy.

The PDF and workbook generator uses the bundled Codex Python/Node runtimes
when present (`REPORT_PYTHON` and `REPORT_NODE` can override executable paths).
PDF requires ReportLab and Thai font support; XLSX uses the bundled
`@oai/artifact-tool`. Markdown generation has no external dependency. Reporting
failures are logged separately from benchmark execution. See
[reporting setup](reporting.md) for installation commands, `--skip-xlsx`, and
the authorized runtime requirement for workbook regeneration.

## Reference sources

* [Published OpenThai model](https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4)
* [Pinned model snapshot](https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4/tree/bdd53243ed1491a4d93299df7e3c4d43bac3b0dc)
* [Official dataset revision](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/tree/b189ec765aa7ed75c8acfea42df31fdae71f97be)
* [Pinned official evaluator](https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/f418b116db00b065c2aea046518d8fcf74d39872/evaluate_from_local.py)
* [vLLM documentation](https://docs.vllm.ai/)
* [NVIDIA DGX Spark documentation](https://docs.nvidia.com/dgx/dgx-spark/)

The upstream license is retained at `references/LICENSE`. Source data and
model licenses remain those of their publishers.
