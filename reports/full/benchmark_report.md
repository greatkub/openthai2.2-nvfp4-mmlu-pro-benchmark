# OpenThai 2.2 NVFP4: Independent MMLU-Pro Benchmark

Generated: 2026-12-23T23:45:15+07:00 (Asia/Bangkok)

**Benchmark status: COMPLETE**. Phase: full.

Independently conducted benchmark of the published OpenThai 2.2 NVFP4 checkpoint.

## At a glance

| Metric | This phase |
| --- | --- |
| Strict accuracy | 79.21% (9,530/12,032) |
| Reference accuracy | 79.21% (9,531/12,032) |
| Invalid / truncated outputs | 21 invalid; 161 truncated; 7 overlap |
| Aggregate output rate | 177.38 output tokens/s |
| Mean request latency | 23.98 s |
| Peak system memory | 91.07 GiB |
| Evaluation elapsed (h:mm:ss) | 5:51:06 |
| Recorded pipeline (h:mm:ss) | 6:22:54 |

Overview values use human units and two decimals. Exact counts, full-precision scores and raw measurements remain in the technical appendix and JSON.

## สรุปผลการทดสอบ

การวัดอย่างอิสระนี้ใช้ OpenThai 2.2 NVFP4 ของทีม OpenThai (iApp/AIEAT) บน NVIDIA DGX Spark กับข้อสอบ MMLU-Pro ภาษาอังกฤษ 14 วิชา จึงเป็นการวัดการตอบข้อสอบชุดนี้โดยตรง

สถานะ COMPLETE ประเมินแล้ว 12,032/12,032 ข้อ คะแนน strict 79.21% (9,530/12,032) และแบบอ้างอิง 79.21% (9,531/12,032) ผลนี้ครอบคลุมข้อสอบเต็มชุด ค่าละเอียดและจำนวนข้อยังอยู่ในภาคผนวก

มีคำตอบใช้ไม่ได้ 21 ข้อ ถึงขีดจำกัดความยาว 161 ข้อ และข้อผิดพลาดระบบ 0 ข้อ สถานะคำตอบอาจซ้อนกัน ทุกข้อยังอยู่ในตัวหาร คะแนนรวมไม่ใช่ความมั่นใจในคำตอบใหม่ และไม่ได้วัดคุณภาพคำอธิบายหรือภาษาไทยโดยตรง

ข้อจำกัดสำคัญ: เมื่อเปลี่ยนคำขอพร้อมกันจาก 1 เป็น 4 ตัวเลือกเปลี่ยน 15/56 ข้อ แม้พรอมป์ต์และค่าคำขอที่บันทึกไว้ตรงกัน สาเหตุยังไม่พิสูจน์ ผลจึงผูกกับเอนจินและจำนวนคำขอพร้อมกันที่เลือกจากความเร็วและความเสถียร ไม่ใช่จากความแม่นยำ

## Reader's guide

Benchmark design: [original MMLU-Pro paper](https://arxiv.org/abs/2406.01574). The actual run uses the pinned [official dataset](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro).

### What this benchmark measures

A fixed dataset, prompt and scoring method make a run inspectable. MMLU-Pro targets reasoning-focused academic multiple-choice questions. This run uses English, 14 subjects and up to 10 options after N/A removal; it does not directly measure Thai conversation quality.

### Read a score as a count

79.21% means 9,530/12,032 scored correct, not confidence in a new answer. The extracted choice is graded, not explanation quality. Overall accuracy sums correct counts across subjects; subjects with more questions carry more weight.

### Strict and reference scoring

Strict counts invalid outputs as incorrect. Reference scoring adds the original seeded fallback for unparseable outputs: 9,531 correct here, 1 extra. Rounded percentages can look identical. Exact counts and precise scores remain in the appendix and JSON.

### Flags overlap with scoring

Invalid 21 = 20 unparseable + 1 outside the choices. Truncated 161; 7 overlap, giving 175 distinct flagged outputs. The parser still scored 37 truncated outputs strict-correct. All questions stay in the denominator. Infrastructure failures (0) are separate.

### Speed, latency and memory use different units

177.38 output tokens/s aggregates new requests at up to 32 concurrency; mean latency is 23.98 s per request. Tokens are model text units, not words. Logical input includes cached prompts. Peak 91.07 GiB covers the whole host. The separate 22.33 GiB load log describes device-resident allocations, with n-gram CPU offload.

### Keep the two clocks separate

Evaluation elapsed 5:51:06 includes answer generation and includes reused quick time once. Pipeline 6:22:54 covers all phases from process start to finish/snapshot, including validation, calibration and process work. Earlier setup/downloads and later report refreshes are outside it. Throughput uses new inference time only.

### Quick is a subset of the full test

Quick 72.14% (101/140) is a balanced subset of the full test, 79.21% (9,530/12,032). Its 140 responses are reused in this full result. Question coverage and subject weights differ; the gap is not model improvement.

### Prompt controls and comparison scope

Native-thinking Off is a chat-template control; five worked CoT examples and the request for written steps remain. This single NVFP4 checkpoint/engine run has no paired BF16 baseline, so quantization's accuracy cost was not measured.

### Reproducibility has an observed limit

Matching prompts/settings at temperature 0 and seed 12345 still gave 15/56 changed choices between concurrency 1 and 4. Cause unproven. The result applies to selected concurrency 32 and its engine, chosen by throughput/stability rather than accuracy.

Latency percentiles and time to first token (TTFT) were not measured.

## คู่มืออ่านผล

อ่านแนวคิดของชุดทดสอบจาก[บทความ MMLU-Pro](https://arxiv.org/abs/2406.01574) และตรวจ[ชุดข้อมูลต้นฉบับ](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro) ส่วนตัวเลขในรายงานมาจากผลการรันที่บันทึกไว้

### ทดสอบอะไรและทำไมจึงต้องตรึงวิธีทดสอบ

การตรึงชุดข้อมูล พรอมป์ต์ และวิธีให้คะแนนช่วยให้ตรวจสอบผลได้ MMLU-Pro เน้นข้อสอบปรนัยเชิงวิชาการที่ต้องให้เหตุผล การรันนี้ใช้ภาษาอังกฤษ 14 วิชา ตัวเลือกสูงสุด 10 ข้อหลังตัด N/A จึงไม่ได้วัดคุณภาพการสนทนาภาษาไทยโดยตรง

### อ่านคะแนนจากจำนวนข้อที่ตอบถูก

79.21% หมายถึงตอบถูก 9,530/12,032 ข้อ ไม่ใช่ความมั่นใจในคำตอบใหม่ ตัวประเมินตรวจตัวเลือกที่แยกได้ ไม่ตรวจคุณภาพคำอธิบาย คะแนนรวมใช้ข้อถูกทั้งหมดหารด้วยข้อทั้งหมด วิชาที่มีข้อสอบมากจึงมีน้ำหนักมาก

### คะแนน strict กับคะแนนตามตัวประเมินอ้างอิง

แบบ strict นับคำตอบที่ใช้ไม่ได้เป็นผิด แบบอ้างอิงสุ่มคำตอบทดแทนเมื่อแยกไม่ได้ด้วย seed ตามต้นฉบับ จึงนับถูก 9,531 ข้อ เพิ่ม 1 ข้อ เปอร์เซ็นต์สองทศนิยมอาจดูเท่ากัน ค่าละเอียดยังอยู่ในภาคผนวกและ JSON

### สถานะคำตอบซ้อนทับกันได้

คำตอบใช้ไม่ได้ 21 ข้อ = แยกไม่ได้ 20 + นอกตัวเลือก 1 ข้อ ถึงขีดจำกัดความยาว 161 ข้อ ซ้อนกัน 7 ข้อ รวม 175 คำตอบ โดย 37 คำตอบที่ถึงขีดจำกัดยังถูกแบบ strict ทุกข้ออยู่ในตัวหาร ข้อผิดพลาดระบบ (0 ข้อ) เป็นอีกตัววัดหนึ่ง

### ความเร็ว เวลาแฝง และหน่วยความจำเป็นคนละตัววัด

177.38 output tokens/s เป็นอัตรารวมเมื่อมีคำขอพร้อมกันได้สูงสุด 32 คำขอ เวลาเฉลี่ยคือ 23.98 s ต่อคำขอ โทเคนไม่เท่ากับจำนวนคำ อัตราขาเข้ารวมแคช หน่วยความจำสูงสุด 91.07 GiB ครอบคลุมทั้งระบบ ส่วน 22.33 GiB เป็นการจัดสรรบนอุปกรณ์ขณะโหลด และมี n-gram อยู่บน CPU

### เวลาประเมินกับเวลาของกระบวนการทั้งหมด

เวลาประเมิน 5:51:06 รวมการสร้างคำตอบ และรวมเวลาชุดย่อยที่นำกลับมาใช้หนึ่งครั้ง เวลากระบวนการรวมทุกเฟส 6:22:54 นับจากเริ่มถึงจบหรือเวลาที่บันทึก รวมการตรวจสอบและปรับเทียบ ไม่รวมการตั้งค่าหรือดาวน์โหลดก่อนเริ่มและรายงานใหม่ภายหลัง ส่วนความเร็วใช้เวลาประมวลผลคำขอใหม่เท่านั้น

### Quick เป็นชุดย่อย ส่วน Full ครอบคลุมข้อสอบทั้งหมด

Quick 72.14% (101/140) เป็นชุดย่อยที่เลือกจำนวนข้อเท่ากันทุกวิชา ส่วน Full 79.21% (9,530/12,032) ครอบคลุมทั้งหมดและใช้คำตอบ 140 ข้อเดิมด้วย ความครอบคลุมและน้ำหนักรายวิชาต่างกัน จึงไม่ได้แปลว่าโมเดลดีขึ้นระหว่างรัน

### การตั้งค่าพรอมป์ต์และขอบเขตการเปรียบเทียบ

ปิด native thinking ในเทมเพลตแชต แต่ยังคงตัวอย่าง CoT ที่อธิบายเป็นขั้นตอน 5 ข้อและคำสั่งให้เขียนวิธีคิด การรันเช็กพอยต์ NVFP4 นี้ไม่ได้เทียบคู่กับ BF16 จึงไม่ได้วัดผลของการควอนไทซ์ต่อความแม่นยำ

### ข้อจำกัดการทำซ้ำที่พบจริง

ที่ temperature=0 และ seed=12345 พรอมป์ต์และค่าคำขอตรงกัน แต่เมื่อเทียบคำขอพร้อมกัน 1 กับ 4 ตัวเลือกเปลี่ยน 15/56 ข้อ สาเหตุยังไม่พิสูจน์ ผลจึงผูกกับจำนวนคำขอพร้อมกัน 32 และเอนจินที่เลือกจากความเร็วและความเสถียร

การรันนี้ไม่ได้วัดเปอร์เซ็นไทล์ของเวลาแฝงหรือเวลาถึงโทเคนแรก (TTFT)

## Further reading

- [Reading the results (English)](../../docs/reading-results.md)

- [อ่านผลการทดสอบ (ภาษาไทย)](../../docs/reading-results.th.md)

- [Reproducing the benchmark](../../docs/reproduction.md)

- [Full-split category accuracy chart (reference)](../../assets/category_accuracy.svg)

## Technical appendix

### Exact measured results

| Metric | Value |
| --- | --- |
| Phase | full |
| Benchmark status | COMPLETE |
| Source execution status | COMPLETE |
| Expected questions | 12032 |
| Evaluated questions | 12032 |
| Correct, strict | 9530 |
| Incorrect or unattempted, strict | 2502 |
| Incorrect answered questions, strict | 2502 |
| Unattempted questions | 0 |
| Score denominator (questions) | 12032 |
| Correct, official-style | 9531 |
| Incorrect or unattempted, official-style | 2501 |
| Strict accuracy | 79.20545212765957% |
| Official-style accuracy | 79.21376329787235% |
| Unresolved execution failures | 0 |
| Official original epsilon-denominator score | 79.21376329128876% |
| Running strict accuracy among answered questions | 79.20545212765957% |
| Invalid answers | 21 |
| Truncated answers | 161 |
| Selected concurrency | 32 |
| Pipeline wall seconds (finished) | 22974.32749 |
| Evaluation elapsed seconds (generation included) | 21066.15269218292 |
| New inference active seconds | 20673.077986666933 |
| Reused quick phase seconds | 393.07470551598817 |
| Aggregate output tokens/s | 177.3820038972932 |
| Aggregate input tokens/s | 814.6315711120297 |
| Average generated tokens | 308.42021276595744 |
| Average request latency seconds | 23.979112866964268 |
| Estimated full duration seconds | Not recorded |
| Peak unified memory bytes | 97783939072 |
| Mean GPU utilization (%) | 95.58518814252919 |
| Validation passed | Yes |

### Concurrency calibration

Selected concurrency: 32.

| Requested concurrency | Stable | Output tokens/s | Input tokens/s | Mean latency (s) | Peak host memory (GiB) | Failed attempts | Unresolved failures | Truncated |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Yes | 28.432 | 125.958 | 11.244 | 89.25 | 0 | 0 | 1 |
| 4 | Yes | 53.674 | 213.845 | 13.275 | 89.49 | 0 | 0 | 1 |
| 8 | Yes | 73.108 | 324.331 | 14.431 | 89.85 | 0 | 0 | 2 |
| 12 | Yes | 91.966 | 368.253 | 16.893 | 89.77 | 0 | 0 | 1 |
| 16 | Yes | 82.988 | 357.121 | 17.850 | 89.85 | 0 | 0 | 2 |
| 32 | Yes | 110.958 | 473.740 | 25.243 | 89.91 | 0 | 0 | 1 |

Calibration selection uses throughput and infrastructure stability. Skipped trials and detailed output-token distributions remain in checkpoints/calibration.json.

### Observed reproducibility limitation

The completed concurrency-1 and concurrency-4 calibration trials used the same 56 raw prompts and request parameters, including temperature 0, seed 12345, and native thinking disabled. Raw prompt hashes and reported prompt-token counts matched. Response texts differed for 56 questions and parsed answer choices differed for 15 questions.

Inspection of the recorded inference build traces temperature 0 to greedy argmax without sampling noise. The precise cause of the observed differences has not been established. The measured score is conditional on the selected concurrency and recorded engine configuration. Concurrency was selected using measured throughput and stability, never answer accuracy.

### Accuracy by category

| Category | Evaluated | Strict correct | Strict accuracy | Official correct | Official accuracy | Invalid | Truncated | Failures |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| biology | 717 | 642 | 89.53974895% | 642 | 89.53974895% | 1 | 5 | 0 |
| business | 789 | 666 | 84.41064639% | 666 | 84.41064639% | 1 | 5 | 0 |
| chemistry | 1132 | 952 | 84.09893993% | 952 | 84.09893993% | 2 | 51 | 0 |
| computer science | 410 | 338 | 82.43902439% | 338 | 82.43902439% | 0 | 3 | 0 |
| economics | 844 | 717 | 84.95260664% | 717 | 84.95260664% | 1 | 1 | 0 |
| engineering | 969 | 658 | 67.90505676% | 658 | 67.90505676% | 2 | 26 | 0 |
| health | 818 | 622 | 76.03911980% | 622 | 76.03911980% | 0 | 2 | 0 |
| history | 381 | 269 | 70.60367454% | 269 | 70.60367454% | 0 | 0 | 0 |
| law | 1101 | 664 | 60.30881017% | 664 | 60.30881017% | 0 | 0 | 0 |
| math | 1351 | 1206 | 89.26720947% | 1207 | 89.34122872% | 12 | 55 | 0 |
| other | 924 | 682 | 73.80952381% | 682 | 73.80952381% | 0 | 0 | 0 |
| philosophy | 499 | 367 | 73.54709419% | 367 | 73.54709419% | 0 | 0 | 0 |
| physics | 1299 | 1091 | 83.98768283% | 1091 | 83.98768283% | 2 | 13 | 0 |
| psychology | 798 | 656 | 82.20551378% | 656 | 82.20551378% | 0 | 0 | 0 |

### Methodology

Target protocol: the original English TIGER-Lab/MMLU-Pro test questions, all 14 categories, category validation demonstrations for five-shot Chain-of-Thought, greedy decoding (temperature 0), at most 2,048 generated tokens, and seed 12345. The recorded configuration and prompt template below are authoritative for this run.

The official local evaluator uses raw completion prompts and stop string Question:. Its context-budget logic can reduce the number of demonstrations. This project records any choice to retain five demonstrations, use a larger context, or apply a model chat wrapper as a deviation.

Answer parsing and any seeded random fallback are reported separately from strict scoring. Strict scoring counts unparseable outputs as incorrect. Incorrect model answers are never retried merely because they are incorrect. Infrastructure failures remain visible and make execution incomplete until resolved.

Scores use integer correct counts divided by the entire planned population, including failed and unattempted questions. Incomplete scores are lower bounds, not final measured accuracies. Running strict accuracy among successfully answered questions is shown separately. Exact numerators and denominators are retained alongside the displayed percentages. Quick-phase results are preliminary.

Unified memory in use is MemTotal minus MemAvailable, includes all host workloads, and excludes reclaimable cache. GB10 does not provide conventional GPU memory accounting. Throughput divides request-reported generated or logical input tokens by active phase wall time. Logical input tokens include prefix-cached tokens. Missing measurements are marked explicitly.

When quick responses are reused in the full result, full evaluation elapsed time includes quick elapsed time once. Evaluation elapsed includes answer generation. Full throughput uses only newly issued inference tokens and their newly active inference seconds. The reused quick token totals must not be divided by the new full-phase interval to invent a higher throughput.

The duration estimate from the balanced 140-question quick sample is preliminary. The full split has a different subject mix, and response lengths, batching, caching, and infrastructure retries can change duration. It is an estimate rather than a promised completion time.

Prefix caching remains enabled throughout calibration. The same 56 prompts are repeated in the fixed concurrency order 1, 4, 8, 12, 16, 32, so later trials can use a warm cache. These are not isolated cold-cache prefill measurements. A pinned seed and configuration do not guarantee bit-identical GPU outputs across batching or kernel implementations; request concurrency and token usage are retained in the records.

The client dispatches batches of up to the selected concurrency and waits for a batch to finish before dispatching the next. Occupancy falls as shorter requests finish; it is not kept constantly at the concurrency limit. Reported throughput measures this actual client dispatch pattern.

### Prompt template

```text
Primary request protocol:
  Local /v1/chat/completions
  messages = [{"role": "user", "content": OFFICIAL_FIVE_SHOT_PROMPT}]
  chat_template_kwargs = {"enable_thinking": false}
  temperature = 0; seed = 12345; max_tokens = 2048; stop = ["Question:"]

OFFICIAL_FIVE_SHOT_PROMPT (literal template text is in cot_prompt_lib/initial_prompt.txt):
The following are multiple choice questions (with answers) about {category}. Think step by step and then finish your answer with "the answer is (X)" where X is the correct letter choice.

[The exact trailing newlines in the original initial_prompt.txt are preserved.]

Repeat for each of the five category validation rows, in dataset order:
Question:
{validation question}
Options:
A. {first validation option}
B. {second validation option}
...
{validation cot_content, replacing the exact prefix A: Let's think step by step. with Answer: Let's think step by step.}

Question:
{unchanged current test question}
Options:
A. {first test option}
B. {second test option}
...
Answer: Let's think step by step.

Only exact options equal to N/A are removed, following the upstream evaluator.
No current test answer or test cot_content is used while constructing this text.
The exact 12,032 rendered source texts and their hashes are in data/prepared.jsonl.
Rendered native-chat token hashes are in checkpoints after validation.
The native Qwen4 reasoning-off wrapper is an explicit deviation from upstream raw completion.
```

### Limitations and deviations

- All five validation demonstrations are retained as requested; the official local script may reduce their count to fit its 4096-token context. Context here is 16384, with every prompt length validated before scoring.

- Native Qwen4 chat wrapper surrounds the unchanged official five-shot prompt to explicitly disable thinking. The official local script instead sends raw completions without a chat wrapper. All request kwargs and rendered token hashes are recorded.

- Persistent local HTTP chat requests replace the official in-process vLLM batching; greedy decoding, stop string, maximum output tokens and answer extraction are preserved.

- Strict accuracy counts unparseable outputs as incorrect. Official-style fallback reproduces both scoring passes per category; the original epsilon-denominator score is also reported separately.

- All five demonstrations are retained. The official local evaluator reduces demonstrations until the prompt is shorter than 2048 tokens under a 4096-token context. This project requires a larger engine context and never truncates questions.

- Client supplies an explicit generation seed in addition to the official Python fallback seed.

- Client uses asynchronous loopback requests and durable checkpoints instead of one in-process category batch; generation and extraction settings are unchanged.

- Official script adds 0.000001 to aggregate denominator; exact correct/total accuracy is reported separately without this epsilon.

- Across calibration concurrency 1 and 4, identical 56 question prompts, request parameters (temperature 0, seed 12345, max_tokens 2048, native thinking disabled) and rendered prompt-token counts yielded 56 different response texts and 15 different parsed answers. The measured score is conditional on the selected concurrency and frozen engine configuration; concurrency selection uses stable measured output tokens per second only, never accuracy. The saved artifacts do not establish the mechanism.

### Hardware and software evidence

```json
{
  "inspected_at": "2026-12-23T08:27:25.860282+00:00",
  "hardware": {
    "architecture": "aarch64",
    "platform": "Linux-7.0.0-1019-nvidia-aarch64-with-glibc2.39"
  },
  "software": {
    "python": "3.15.2"
  },
  "baseline": {
    "memory_bytes": {
      "MemTotal": 130660974592,
      "MemFree": 18470133760,
      "MemAvailable": 103193632768,
      "Cached": 81943298048,
      "SwapTotal": 17179865088,
      "SwapFree": 17130151936
    }
  },
  "gpu": {
    "driver_version": "580.178.04",
    "driver_cuda_compatibility": "13.0",
    "gpu_name": "GB10"
  },
  "cuda_toolkit": "nvcc: NVIDIA (R) Cuda compiler driver\nCopyright (c) 2005-2025 NVIDIA Corporation\nBuilt on Wed_Aug_20_01:57:39_PM_PDT_2025\nCuda compilation tools, release 13.0, V13.0.88\nBuild cuda_13.0.r13.0/compiler.36424714_0",
  "docker": {
    "Client": {
      "Version": "29.2.1",
      "Os": "linux",
      "Arch": "arm64",
      "ApiVersion": "1.53"
    },
    "Server": {
      "Version": "29.2.1",
      "Os": "linux",
      "Arch": "arm64",
      "ApiVersion": "1.53"
    }
  },
  "cpu": {
    "Architecture": "aarch64",
    "CPU(s)": "20",
    "Vendor ID": "ARM",
    "Model name": "Cortex-A725",
    "Thread(s) per core": "1",
    "Core(s) per socket": "10",
    "Socket(s)": "1",
    "CPU max MHz": "2808.0000",
    "CPU min MHz": "338.0000"
  },
  "recorded_evidence": {
    "file": "checkpoints/environment.json",
    "sha256": "ff6c99f0f0e31bbaef3bddd2a75a2ad5b89e07ca581190dd7753a04d029af5e7",
    "copy": "Public metadata copy; local identity and unrelated workloads omitted.",
    "original_inspection_sha256": "94d23499c76a12958b529cb1127b68fda178e8db7055bdf6f7a692c757bc34ed",
    "publication_record": "provenance/publication.json"
  }
}
```

### Model, dataset, and evaluator provenance

```json
{
  "dataset": {
    "repository": "TIGER-Lab/MMLU-Pro",
    "revision": "b189ec765aa7ed75c8acfea42df31fdae71f97be",
    "test_count": 12032,
    "validation_count": 70,
    "category_counts": {
      "biology": 717,
      "business": 789,
      "chemistry": 1132,
      "computer science": 410,
      "economics": 844,
      "engineering": 969,
      "health": 818,
      "history": 381,
      "law": 1101,
      "math": 1351,
      "other": 924,
      "philosophy": 499,
      "physics": 1299,
      "psychology": 798
    },
    "source_files": {
      "test": {
        "url": "https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/resolve/b189ec765aa7ed75c8acfea42df31fdae71f97be/data/test-00000-of-00001.parquet",
        "path": "data/source/b189ec765aa7ed75c8acfea42df31fdae71f97be/test-00000-of-00001.parquet",
        "sha256": "0e24a191921c2f453518a537a8b2117bd137e7714d4ef1565e9ba06c1ecb9ad8",
        "bytes": 4144185
      },
      "validation": {
        "url": "https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/resolve/b189ec765aa7ed75c8acfea42df31fdae71f97be/data/validation-00000-of-00001.parquet",
        "path": "data/source/b189ec765aa7ed75c8acfea42df31fdae71f97be/validation-00000-of-00001.parquet",
        "sha256": "139423c23722e480c807ac4a191409a710cfce4eba744c1d641cf88e730e2078",
        "bytes": 42857
      }
    },
    "derived_files_sha256": {
      "test.jsonl": "3f22e18b9e944d8b76c92a32bfc7c872b5a6c2286eac68e819bad324008a98a0",
      "validation.jsonl": "09f5a3f6933273cfa8221bc8c45a13876dde6dec34280948ecf73f6905c8fd59",
      "prepared.jsonl": "6536e1250d066402f6f695b8d506835a724bd8d8e178a0a89873565efd96efa7"
    }
  },
  "methodology": {
    "official_repository": "https://github.com/TIGER-AI-Lab/MMLU-Pro",
    "official_revision": "f418b116db00b065c2aea046518d8fcf74d39872",
    "reference_files": {
      "evaluate_from_local.py": {
        "url": "https://raw.githubusercontent.com/TIGER-AI-Lab/MMLU-Pro/f418b116db00b065c2aea046518d8fcf74d39872/evaluate_from_local.py",
        "path": "references/evaluate_from_local.py",
        "sha256": "d0a4ae51b80efa8f99713a21253ad5542913ef2ac9915e95d40c8a62174e9401",
        "bytes": 10809
      },
      "cot_prompt_lib/initial_prompt.txt": {
        "url": "https://raw.githubusercontent.com/TIGER-AI-Lab/MMLU-Pro/f418b116db00b065c2aea046518d8fcf74d39872/cot_prompt_lib/initial_prompt.txt",
        "path": "references/cot_prompt_lib/initial_prompt.txt",
        "sha256": "d7337806b4d84eef7a86bcb20bf3d64b65e72736c1603e16d08cadebac436f0a",
        "bytes": 182
      },
      "LICENSE": {
        "url": "https://raw.githubusercontent.com/TIGER-AI-Lab/MMLU-Pro/f418b116db00b065c2aea046518d8fcf74d39872/LICENSE",
        "path": "references/LICENSE",
        "sha256": "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
        "bytes": 11357
      }
    },
    "shots": 5,
    "demonstrations": "first five validation examples for the same category in original dataset order",
    "prompt_mode": "raw completion; no chat template",
    "stop": [
      "Question:"
    ],
    "temperature": 0,
    "max_tokens": 2048,
    "seed": 12345,
    "initial_prompt_text": "The following are multiple choice questions (with answers) about {$}. Think step by step and then finish your answer with \"the answer is (X)\" where X is the correct letter choice.\n\n\n",
    "answer_extraction": "exact three-stage regex from pinned evaluate_from_local.py",
    "fallback": "Python Random(12345), two scoring passes per sorted category in original row order; report second pass",
    "deviations": [
      "All five demonstrations are retained. The official local evaluator reduces demonstrations until the prompt is shorter than 2048 tokens under a 4096-token context. This project requires a larger engine context and never truncates questions.",
      "Client supplies an explicit generation seed in addition to the official Python fallback seed.",
      "Client uses asynchronous loopback requests and durable checkpoints instead of one in-process category batch; generation and extraction settings are unchanged.",
      "Official script adds 0.000001 to aggregate denominator; exact correct/total accuracy is reported separately without this epsilon.",
      "Across calibration concurrency 1 and 4, identical 56 question prompts, request parameters (temperature 0, seed 12345, max_tokens 2048, native thinking disabled) and rendered prompt-token counts yielded 56 different response texts and 15 different parsed answers. The measured score is conditional on the selected concurrency and frozen engine configuration; concurrency selection uses stable measured output tokens per second only, never accuracy. The saved artifacts do not establish the mechanism."
    ]
  },
  "preparation": {
    "completed_at_utc": "2026-12-23T08:31:24.256715+00:00",
    "python": "3.12.3 (main, Aug 31 2026, 10:18:26) [GCC 13.3.0]",
    "pyarrow": "23.0.1",
    "prompt_count": 12032,
    "prompt_sha256_by_question_id": {
      "entries": 12032,
      "canonical_sha256": "db63dd0616d6137ddfa3a87901fece1e62e5baea2fe96b6431f5dfcdf4f25e19",
      "full_manifest": "checkpoints/provenance.json"
    },
    "no_test_answers_rendered": true
  },
  "evaluation_source": {
    "frozen_at": "2026-12-23T08:34:37.174905+00:00",
    "sha256": {
      "benchmark.py": "2d89c97c87ab2e1204ce3d48f26a5174a99bbd303bfa621ace36b5ede1f78bb5",
      "official.py": "bea93bbe7efdfe2f5db614ea2303b88217361e9a15aa84e5a2d05110fc5aebab",
      "prepare.py": "2b4a9751e94dff85d941bc202d9c0ea8917be718fa0f567dd434b259c6dd486c",
      "config.yaml": "4dabb4d8b0595af14db9455ca7111e901404552057557ff384d59ed5b59b11eb"
    },
    "note": "Original execution source digests are retained separately from the current tooling guard established during post-run maintenance.",
    "kind": "original_execution_source_digests",
    "manifest_path": "provenance/execution_source_hashes.json"
  }
}
```

### Inference engine and exact model integrity

```json
{
  "checkpoints/engine.json": {
    "model_repository": "iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4",
    "model_revision": "bdd53243ed1491a4d93299df7e3c4d43bac3b0dc",
    "model_architecture": "Qwen4MoeForConditionalGeneration",
    "quantization": {
      "checkpoint": "ModelOpt MIXED_PRECISION",
      "routed_experts": "NVFP4",
      "ngram_embedding": "FP8 E4M3",
      "remaining_tensors": "BF16",
      "kv_cache": "BF16 (auto matches model dtype)",
      "online_requantization": false,
      "indexer_cache": "BF16 (auto default in Qwen4Exp QSA indexer)",
      "activation_precision": "NVFP4 for routed experts (native W4A4 backend)"
    },
    "container_repository": "vllm/vllm-openai:qwen4",
    "container_platform_manifest": "sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67",
    "container_image_id": "sha256:b20a53a612d55298b1c4fe27af64c9e41216928120adce6166129fbd0cfb56a2",
    "vllm_version": "0.1.dev26393+gf247de72b",
    "vllm_build_commit": "f247de72ba79b767ef778ec3b8ae042f77f56c13",
    "torch_version": "2.14.0+cu132",
    "transformers_version": "5.24.1",
    "container_cuda_version": "13.2.1",
    "host_driver_version": "580.178.04",
    "host_cuda_toolkit_version": "13.0.88",
    "gpu": "NVIDIA GB10",
    "compute_capability": "12.1",
    "architecture": "aarch64",
    "tiny_gpu_allocation_verified": true,
    "engine_model_load_verified": true,
    "actual_expert_backend": "FlashInferExperts [w=nvfp4, a=nvfp4], all 40 routed-expert layers",
    "loopback_endpoint": "http://127.0.0.1:18083",
    "max_model_len": 16384,
    "max_num_seqs": 32,
    "gpu_memory_utilization": 0.6,
    "source_urls": [
      "https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4",
      "https://docs.vllm.ai/en/latest/models/supported_models/"
    ],
    "image_digest": "vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67",
    "backend_log_evidence": [
      "(EngineCore pid=175) INFO 12-23 08:31:53 [ngram_embedding.py:492] Initialized PLE embedding language_model.model.layers.1.ple.ple_embedding.ngram_embedding: quantization_config=ModelOptMixedPrecisionConfig, quantization_method=Qwen4ExpPLEFp8EmbeddingMethod, weight_dtype=torch.float8_e4m3fn, weight_device=cpu, pinned=True",
      "(EngineCore pid=175) INFO 12-23 08:32:19 [utils.py:418]   linear    |     1 | Qwen4ExpPLEFp8EmbeddingMethod        | language_model.model.layers.[1].ple.ple_embedding.ngram_embedding",
      "(EngineCore pid=175) INFO 12-23 08:32:19 [utils.py:418]   moe       |    40 | FlashInferExperts [w=nvfp4, a=nvfp4] | language_model.model.layers.[0-39].mlp.experts.routed_experts",
      "(EngineCore pid=175) INFO 12-23 08:32:19 [model_runner.py:462] Model loading took 22.33 GiB memory and 34.278427 seconds",
      "(EngineCore pid=175) INFO 12-23 08:33:07 [extensible_kv_cache.py:700] Memory after warmup: 53.22 GiB free, 0.04 GiB committed to the KV cache, 1.16 GiB kept for transient activations (0.85 GiB allocated at peak, 1.16 GiB of torch reservation growth); 934 KV cache blocks (19.99 GiB) fit within the requested 73.01 GiB. Torch may reserve up to 55.37 GiB."
    ],
    "model_loaded": true,
    "model_loading_memory_gib": 22.33,
    "model_loading_seconds": 34.278427,
    "ngram_cpu_offload": true
  },
  "provenance/engine_metadata.json": {
    "same_content_as": "checkpoints/engine.json",
    "canonical_sha256": "bf58e75e443f3d190faa462fb4af808385e40f8262d73e7cf45d9bbe82181d19"
  },
  "provenance/model_integrity.json": {
    "repository": "iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4",
    "revision": "bdd53243ed1491a4d93299df7e3c4d43bac3b0dc",
    "verified": true,
    "weight_files": 12,
    "verified_at_utc": "2026-12-23T08:31:23.273622+00:00",
    "manifest_sha256": "7d1f1b68bcf235c8066f7df938a5be53b65d1c130cdc9a9319d53853ebc9a4be",
    "files": {
      "entries": 37,
      "canonical_sha256": "a96cb3c702fdd980ff51b85abaaab8783e0964e56af81c23f9ff1a4a77c4477d",
      "full_manifest": "provenance/model_integrity.json"
    }
  }
}
```

### Pipeline timing evidence

```json
{
  "started_at": "2026-12-23T08:33:17.611802+00:00",
  "finished_at": "2026-12-23T14:56:11.939292+00:00",
  "measurement_end": "2026-12-23T14:56:11.939292+00:00",
  "wall_seconds": 22974.32749,
  "as_of_snapshot": false,
  "source_file": "provenance/process_timing.json",
  "definition": "Benchmark-process wall time includes validation, calibration, evaluation and other work inside the process. It excludes preparation completed before process start and later report refreshes."
}
```

### Reproducibility audit evidence

```json
{
  "compared_concurrency": [
    1,
    4
  ],
  "shared_question_count": 56,
  "all_raw_prompt_hashes_equal": true,
  "all_request_parameters_equal": true,
  "reported_prompt_counts_match_prevalidated_counts": true,
  "temperature": 0,
  "seed": 12345,
  "enable_thinking": false,
  "different_response_texts": 56,
  "different_parsed_answers": 15,
  "temperature_zero_preserved_by_chat_request": true,
  "zero_temperature_sampling": "greedy argmax; Gumbel noise branch only executes when temperature != 0",
  "batch_invariance_environment": "unset in API server PID1 and engine PID175; default false in envs.py",
  "causal_limit": "Source inspection verifies greedy sampling and shows batch-dependent numerical execution paths. It does not prove the precise cause of the observed response or answer differences; no controlled repeat or kernel ablation was performed.",
  "interpretation": "Record settings, artifacts and selected concurrency for reproducibility; do not claim bit-identical outputs across concurrency, scheduling, resumes, or repeated runs. Fixed seed and temperature zero alone are insufficient for batch invariance in this engine.",
  "source_files": [
    {
      "path": "provenance/batch_reproducibility.json",
      "sha256": "e02bb12a48fce09643f9544c3741f7d4b6422d3a397ad9cf74735c3e6dcddeb0"
    },
    {
      "path": "provenance/sampling_audit.json",
      "sha256": "0ca85bc69bf3832325adc661b6e00af38643e59a0311414a313c73c327fa1094"
    }
  ]
}
```

- [provenance/batch_reproducibility.json](../../provenance/batch_reproducibility.json) SHA-256: `e02bb12a48fce09643f9544c3741f7d4b6422d3a397ad9cf74735c3e6dcddeb0`

- [provenance/sampling_audit.json](../../provenance/sampling_audit.json) SHA-256: `0ca85bc69bf3832325adc661b6e00af38643e59a0311414a313c73c327fa1094`

### Reproducible configuration

```json
{
  "model": {
    "repository": "iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4",
    "revision": "bdd53243ed1491a4d93299df7e3c4d43bac3b0dc",
    "served_model_name": "OpenThai2.2-Qwen4-35b-a3b-NVFP4",
    "quantization": "published ModelOpt MIXED_PRECISION: NVFP4 routed experts, FP8 n-gram table, BF16 remaining tensors"
  },
  "dataset": {
    "repository": "TIGER-Lab/MMLU-Pro",
    "revision": "b189ec765aa7ed75c8acfea42df31fdae71f97be",
    "expected_test_questions": 12032,
    "expected_validation_questions": 70,
    "expected_categories": 14
  },
  "official": {
    "repository": "https://github.com/TIGER-AI-Lab/MMLU-Pro",
    "revision": "f418b116db00b065c2aea046518d8fcf74d39872"
  },
  "engine": {
    "endpoint": "http://127.0.0.1:18083",
    "image": "vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67",
    "max_model_len": 16384,
    "max_num_seqs": 32,
    "gpu_memory_utilization": 0.6,
    "kv_cache_dtype": "auto",
    "enable_prefix_caching": true
  },
  "evaluation": {
    "few_shot": 5,
    "temperature": 0,
    "max_tokens": 2048,
    "seed": 12345,
    "top_p": 1.0,
    "top_k": -1,
    "repetition_penalty": 1.0,
    "presence_penalty": 0.0,
    "frequency_penalty": 0.0,
    "stop": [
      "Question:"
    ],
    "prompt_mode": "official_five_shot_in_native_chat_thinking_disabled",
    "native_thinking": "Native Qwen4 chat protocol, one user message containing the unchanged official five-shot prompt, chat_template_kwargs.enable_thinking=False. Native reasoning is checked in smoke and every response.",
    "deviations": [
      "All five validation demonstrations are retained as requested; the official local script may reduce their count to fit its 4096-token context. Context here is 16384, with every prompt length validated before scoring.",
      "Native Qwen4 chat wrapper surrounds the unchanged official five-shot prompt to explicitly disable thinking. The official local script instead sends raw completions without a chat wrapper. All request kwargs and rendered token hashes are recorded.",
      "Persistent local HTTP chat requests replace the official in-process vLLM batching; greedy decoding, stop string, maximum output tokens and answer extraction are preserved.",
      "Strict accuracy counts unparseable outputs as incorrect. Official-style fallback reproduces both scoring passes per category; the original epsilon-denominator score is also reported separately."
    ]
  },
  "execution": {
    "concurrency_candidates": [
      1,
      4,
      8,
      12,
      16,
      32
    ],
    "calibration_per_category": 4,
    "quick_per_category": 10,
    "max_attempts": 3,
    "request_timeout_seconds": 900,
    "telemetry_interval_seconds": 2,
    "minimum_available_memory_gib": 16,
    "report_every_questions": 140
  }
}
```

### Validation evidence

```json
{
  "valid": true,
  "timestamp": "2026-12-23T08:33:35.475399+00:00",
  "fingerprint": "e296cfcd414d566658543713dc499a472a15673b7815d4e99c3b34b1e9bcc042",
  "test_count": 12032,
  "category_count": 14,
  "prompt_count": 12032,
  "min_prompt_tokens": 909,
  "max_prompt_tokens": 2921,
  "all_five_demonstrations_retained": true,
  "native_thinking": "Native Qwen4 chat protocol, one user message containing the unchanged official five-shot prompt, chat_template_kwargs.enable_thinking=False. Native reasoning is checked in smoke and every response.",
  "smoke_passed": true,
  "provenance_available": true,
  "rendered_prompt_tokens_sha256": "030f078f21c66e50f1c70738ac9a520b176f166e396e34edc53c981b98e4ae95",
  "prompt_lengths_sha256": "f22127a9927126b31c5410247da7c2b3fc9d1b76e4be2d7830962b1adb16b163",
  "source_manifest_verified": true,
  "prepared_sha256": "6536e1250d066402f6f695b8d506835a724bd8d8e178a0a89873565efd96efa7"
}
```

### Reproduction

Run from the project directory. Keep the saved configuration and pinned revisions unchanged.

```bash
./setup.sh
./start.sh
./status.sh
./resume.sh
./stop.sh
python3 generate_report.py --project .
```

Use start.sh only after checking the existing run state. resume.sh must preserve completed question IDs. stop.sh should stop only this benchmark's processes.

### Official references

- [MMLU-Pro original paper](https://arxiv.org/abs/2406.01574)

- [Published model](https://huggingface.co/iapp/OpenThai2.2-Qwen4-35b-a3b-NVFP4)

- [Official dataset](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro)

- [Official evaluation repository](https://github.com/TIGER-AI-Lab/MMLU-Pro)

- [Official local evaluator](https://github.com/TIGER-AI-Lab/MMLU-Pro/blob/main/evaluate_from_local.py)

- [vLLM documentation](https://docs.vllm.ai/)

- [DGX Spark documentation](https://docs.nvidia.com/dgx/dgx-spark/)

### Source files

- summary: [results/full/summary.json](../../results/full/summary.json)

- predictions: [results/full/predictions.jsonl](../../results/full/predictions.jsonl)
