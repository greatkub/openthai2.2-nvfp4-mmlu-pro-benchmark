# Third-party sources and licenses

These notices identify upstream material included in this benchmark snapshot.
They do not assign a single license to every file in the repository.

## MMLU-Pro dataset

The dataset is published by TIGER-Lab as
[`TIGER-Lab/MMLU-Pro`](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro),
revision `b189ec765aa7ed75c8acfea42df31fdae71f97be`.
Questions, choices, answers, demonstrations, and their derived prompt displays
originate from this dataset. Its pinned dataset card declares `license: mit`.

The [pinned card](references/MMLU-Pro-dataset-card.md) is retained verbatim.
The [MIT terms](references/DATASET-LICENSE-MIT.txt) are included separately.
The pinned card and root tree contain no separate copyright-holder/year
notice; this repository does not invent one.

## Official evaluator and prompt

Files under `references/`, including `evaluate_from_local.py` and
`cot_prompt_lib/initial_prompt.txt`, originate from
[`TIGER-AI-Lab/MMLU-Pro`](https://github.com/TIGER-AI-Lab/MMLU-Pro/tree/f418b116db00b065c2aea046518d8fcf74d39872),
revision `f418b116db00b065c2aea046518d8fcf74d39872`.
The upstream Apache License 2.0 is retained verbatim at
[`references/LICENSE`](references/LICENSE). The pinned upstream tree contains
no separate NOTICE file. Benchmark code documents its adapted prompting and
scoring behavior in [the reproduction guide](docs/reproduction.md).

## vLLM source excerpts

[`provenance/sampling_audit.json`](provenance/sampling_audit.json) contains
short source excerpts inspected inside the pinned vLLM container:

`vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67`

The recorded build commit is `f247de72ba79b767ef778ec3b8ae042f77f56c13`.
The inspected source headers identify `Apache-2.0` and
`Copyright contributors to the vLLM project`.
[Upstream vLLM](https://github.com/vllm-project/vllm) is credited here;
Apache License 2.0 terms are available in [references/LICENSE](references/LICENSE).
The audit records file paths, line ranges, and content hashes.

The inspected chat protocol header also credits adaptation from
[FastChat commit 168ccc29d3f7edc50823016105c024fe2282732a](https://github.com/lm-sys/FastChat/tree/168ccc29d3f7edc50823016105c024fe2282732a).
That attribution is retained here with the excerpt provenance.

## Model and report runtime

The model is
[`iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4`](https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4/tree/bdd53243ed1491a4d93299df7e3c4d43bac3b0dc),
revision `bdd53243ed1491a4d93299df7e3c4d43bac3b0dc`.
Model weights and container images are not redistributed in this repository;
their publishers' licenses apply when downloaded separately.

The private Codex Artifact Tool dependency bundle is not redistributed.
Saved reports and authored report-generation integration code are included;
[reporting documentation](docs/reporting.md) describes runtime requirements.
