# How to read this benchmark

[Overview](../README.md) · [ภาษาไทย](reading-results.th.md) · [Reproduce and audit](reproduction.md)

Values in this guide are rounded for reading. Exact counts, fractions, and
timings remain in [the full summary](../results/full/summary.json).

## What does this test measure?

MMLU-Pro is an academic multiple-choice benchmark covering 14 subjects. Its
authors designed it around more demanding knowledge and reasoning questions
than the original MMLU. See the [paper](https://arxiv.org/abs/2406.01574) and
[dataset card](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro).

This run uses the English test set and one model configuration. Thai fluency,
open-ended writing, retrieval, tool use, and application-specific quality
require evaluations of their own. The score is the fraction correct on this
recorded test, not a probability that an arbitrary real-world answer is correct.

## 1. Check coverage and status first

Read `phase`, `status`, `evaluated_questions`, `expected_questions`, and
`validation_passed` together:

- **Full / COMPLETE / 12,032 of 12,032:** the full test split finished.
- **Quick / COMPLETE / 140 of 140:** only the preliminary sample finished.
- **RUNNING:** responses are still being collected.
- **INCOMPLETE:** some execution or validation requirement remains unresolved.

In raw results, COMPLETE describes execution coverage. Read `validation_passed`
separately: all requests can finish while a protocol check fails. The generated
report also checks validation and consistency and can therefore show INCOMPLETE
for a fully answered run. None of these labels describes a target accuracy.
Software tests check the tools; they are separate from model-answer accuracy.

During an incomplete run, stored accuracy uses the entire planned population
as the denominator and is a lower bound. `running_strict_accuracy` separately
uses successfully answered questions. Always read the denominator.

## 2. Understand strict and official-style scores

| Metric | This run | Meaning |
| --- | --- | --- |
| Strict | 9,530 / 12,032 = **79.20545213%** | Invalid choices count as incorrect; the primary headline. |
| Official-style | 9,531 / 12,032 = **79.21376330%** | Applies the upstream seeded fallback when extraction is empty. |

The difference is **one correct answer**, about **0.00831 percentage points**.
Both round to 79.21%, so show counts alongside rounded percentages. Percentage
points describe a difference between percentages, not a relative improvement.

Strict scoring uses the official extraction rules. It is not separate human
grading of every explanation. The parser can find an explicit answer, an
`Answer:` letter, or a final standalone A–J letter. A parsed choice does not
establish that every reasoning step is correct.

The original script also adds `0.000001` to the aggregate denominator, giving
**79.21376329%** here. This tiny arithmetic difference is not another answer.

## 3. Separate failed, invalid, and truncated

| Field | Count | Meaning |
| --- | ---: | --- |
| Failed requests | **0** | Infrastructure prevented a usable response. |
| Invalid answers | **21** | 20 unparseable responses and one letter outside the available choices. |
| Truncated responses | **161** | Output reached the 2,048-token generation limit. |

These groups overlap: **7 responses are both invalid and truncated**, so their
union is 175, not 182. They are also not the same as the 2,502 strict-incorrect
answers. A truncated response can contain a choice before it ends; **37 of the
161 were strict-correct** under the same parser. Truncation is not automatically
scored incorrect.

All questions remain in the denominator. Wrong, invalid, and truncated
successful responses were not retried because of their content. Bounded
infrastructure retries are a separate mechanism.

## 4. Read subject scores with their question counts

![Subject accuracies and counts](../assets/category_accuracy.svg)

The overall strict result is a **micro average**:

```text
sum(correct answers across subjects) / sum(all questions) = 9,530 / 12,032
```

Every question has equal weight. Subject sizes range from 381 history
questions to 1,351 math questions. Averaging the 14 subject percentages equally
would instead give a macro average, about **78.79%** here.

This run includes biology **642/717 (89.54%)**, engineering **658/969 (67.91%)**,
and law **664/1,101 (60.31%)**. The profile reveals differences hidden by the
overall number. Content and difficulty differ across subjects; these are test
results, not a general ranking of professional competence.

## 5. Quick is a subset of the full test

Quick contained ten questions per subject: **101/140 (72.14%)**. Full covered
all questions: **9,530/12,032 (79.21%)**. The **7.06-percentage-point** difference
is not evidence that the model improved during the benchmark. No weights were
trained between phases.

The same 140 quick responses are included once within the 12,032 full results,
not added on top. IDs and generation conditions were checked. Quick predicted
9h 23m for full evaluation; the measured completed duration was 5h 51m. Small
balanced samples and response-length variation can produce imperfect estimates.

## Speed, memory, and time

| Measurement | This run | Scope |
| --- | ---: | --- |
| Aggregate output throughput | **177.38 tokens/s** | Newly issued full-phase requests, concurrency up to 32. |
| Mean request latency | **23.98 seconds** | Client waiting plus generation for one request. |
| Logical input throughput | **814.63 tokens/s** | Includes reported prefix-cached prompt tokens. |
| Average output length | **308.42 tokens/question** | Text length in model tokens, not necessarily words. |
| Evaluation elapsed | **5h 51m 06s** | Quick execution once plus new full-phase active time. |
| Benchmark-process wall time | **6h 22m 54s** | Validation, calibration, and reporting within that process; earlier setup and later refreshes are separate. |
| Sampled peak unified memory | **91.07 GiB** | All host workloads; excludes reclaimable cache. |

Throughput is **3,667,032 new output tokens / about 20,673.08 newly active
seconds**. The reused quick responses contain another 43,880 tokens and took
393.07 seconds. Their tokens are not added to the new phase's throughput
numerator. All scored responses together contain **3,710,912 output tokens**.

Concurrency 32 is a request limit. The client submits a batch and waits for it
to finish before the next batch. Short requests finish earlier, reducing active
occupancy. It does not continuously refill all 32 slots.

The concurrency-32 calibration trial measured 110.96 output tokens/s on 56
questions; the full phase measured 177.38 on its new requests. These are
different workloads with different cache histories, not interchangeable speed
measurements or a guaranteed rate for every future workload.

Tokens can be word fragments or punctuation, so tokens/s is not words/s.
Aggregate throughput does not predict one interactive user's latency. No
first-token latency or latency percentile such as p95 was measured here. Dividing
total elapsed time by question count during a parallel run does not give
individual request latency.

The 91.07 GiB memory figure is `MemTotal - MemAvailable`, sampled about every
two seconds. It includes the OS and other processes and can miss brief spikes.
The engine separately reported **22.33 GiB for loaded GPU weights**, with the
original FP8 n-gram table on CPU. These memory scopes are different.

## Prompting, thinking, and quantization

- **Five-shot:** five subject validation demonstrations precede the current question.
- **CoT:** the demonstrations and official prompt contain step-by-step reasoning, without the current test row's gold answer.
- **Native thinking off:** disables Qwen4's chat-template thinking mode while retaining the visible CoT prompt.
- **NVFP4 checkpoint:** the exact published mixed build, with native W4A4 experts observed, an FP8 n-gram table, and remaining BF16 tensors.

The unchanged official text is inside a native chat wrapper, and all five
examples are retained. The upstream local script uses raw completions and can
reduce example count to fit its context budget. Align these conditions when
comparing scores. This run did not measure a paired BF16 baseline, so it cannot
quantify the accuracy effect of quantization.

## Reproducibility and fair comparison

Pinned revisions identify the model, dataset, evaluator, and inference image.
Seeds, parameters, prompts, and hashes support rerunning and inspecting the
conditions. Original execution source digests are separate from later report
maintenance.

Concurrency 1 and 4 used the same 56 calibration prompts and settings, but
**15 parsed choices differed**. This compares two configurations; it is not an
estimate of repeated-full-run variance. The exact cause remains unproven.
Greedy decoding was confirmed, but a fixed seed does not guarantee identical
outputs across batch sizes and kernels. No repeated full runs were measured.

For accuracy comparisons, align checkpoint/precision, dataset revision and
coverage, prompting, native thinking, generation budget, scoring, engine,
and concurrency. For speed, also align hardware, cache state, and client
scheduling. This single-checkpoint result does not establish a model ranking.

## A short glossary

| Term | Meaning in this repository |
| --- | --- |
| Checkpoint | The published model-weight files being evaluated. |
| Revision | A pinned repository commit identifying an exact version of the files. |
| Validation examples | The 70 demonstration questions; five per subject are used in prompts, separate from the scored test questions. |
| Seed | A starting value for pseudo-random choices. It controls the recorded fallback procedure and request settings, without guaranteeing batch-invariant GPU output. |
| Token | A model text unit, which may be part of a word or punctuation. |
| Temperature 0 | Greedy next-token selection in the recorded engine; it does not promise identical output across kernels or batches. |
| GiB / GB | GiB uses 1,073,741,824 bytes; GB uses 1,000,000,000. Memory in the overview is in GiB. |
| Concurrency | The maximum requests submitted together; this client uses bounded batches. |
| Prefix cache | Reuses processing for shared prompt prefixes. Reported logical prompt tokens still include the cached portion. |
| NVFP4 / FP8 / BF16 | Numerical formats used in the published mixed checkpoint. The complete checkpoint is not uniformly four-bit. |

## Which file or tab should I use?

| File | Purpose |
| --- | --- |
| [PDF](../reports/full/benchmark_report.pdf) / [Markdown](../reports/full/benchmark_report.md) | Findings, explanations, methodology, and evidence appendix. |
| [Excel](../reports/full/benchmark_results.xlsx) | Browse subjects and individual answers. |
| [Summary JSON](../results/full/summary.json) | Exact machine-readable counts, fractions, and measurement definitions. |
| [Category CSV](../results/full/category_scores.csv) | Recalculate subject statistics or make charts. |
| [Predictions JSONL](../results/full/predictions.jsonl) | One final record per question; each line is a JSON object. |
| [Journal JSONL](../results/full/journal.jsonl) | Request-attempt and resume history. |
| [Configuration](../config.yaml) | Model and inference conditions. |
| [Independent audit](../provenance/full_audit.json) | Independent extraction/scoring verification. |

Start in **Summary**, then **Categories** or **Predictions**. **Calibration**
explains concurrency selection; **Performance** is time-series telemetry;
**Run** contains configuration and provenance. The workbook's **Read me** tab
provides navigation and metric explanations.

For each prediction, read `response`, parsed `prediction`, gold `answer_index`
(zero-based), and `strict_correct` together. `official_prediction` can be a
fallback choice. Check `invalid`, `truncated`, and `finish_reason` as well.
The worksheet also includes the full question, formatted choices, gold letter,
and full model response. Rows have a bounded display height for browsing;
select a text cell and expand the formula bar or row to read it in full.
Visible cell clipping is separate from the model's `truncated` flag.
Non-printing source control characters, when present, are displayed as visible
sequences such as `\u0008` for spreadsheet compatibility. This is display
encoding only; the original dataset, prompts, and recorded responses remain
in their original files.
Use `question_id` for joins to the pinned question set.

## Quoting this result

> OpenThai 2.2 NVFP4 scored 9,530/12,032 (79.21% strict) on the English
> MMLU-Pro test split on one DGX Spark, using five-shot CoT, native thinking
> disabled, temperature 0 and a 2,048-token output limit. Concurrency was 32;
> prompt-wrapper and batching-sensitivity details are documented.

Include the exact revision and artifacts in technical citations. Avoid an
unqualified score for all OpenThai variants or inference configurations.
