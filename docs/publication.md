# About this public snapshot

[Overview](../README.md) · [Reproduction](reproduction.md) · [Reporting](reporting.md)

The public repository contains the completed 12,032-question run, the earlier
quick run, concurrency trials, source prompts, model responses, score summaries,
performance samples, and reader reports. No additional inference was performed
to prepare the publication.

Questions, responses, scoring counts, timing measurements, and performance
records retain their original bytes. The source guard still verifies the
eight benchmark and preparation files in
`checkpoints/source_code_hashes.json`. Execution source hashes remain distinct
from post-execution tooling and presentation updates.

Public metadata uses repository-relative source paths. The environment record
retains relevant hardware and software information, while omitting the local
hostname, unrelated running containers, cache history, process identifiers,
and storage paths. Raw operational logs, Docker inspection files, dependency
bundles, model caches, and live process-control files are omitted. The original
and public metadata digests are recorded in
[`provenance/publication.json`](../provenance/publication.json).

[`provenance/process_timing.json`](../provenance/process_timing.json) preserves
the original process start and finish timestamps without live process-control
identifiers. Reporting reads this archived timing when no current process
record exists. The measured process duration remains 6h 22m 54s.

[`provenance/engine_backend_excerpt.txt`](../provenance/engine_backend_excerpt.txt)
contains relevant lines from the original engine log. The original log digest
is retained for provenance; the unabridged local log is not part of this public
snapshot.

Markdown, PDF, and XLSX were regenerated from the public metadata. Their new
hashes describe this presentation, rather than the original execution-time
exports. Earlier maintenance hashes remain historical records; publication
digests identify the current public files. Display-only escaping of invalid
spreadsheet control characters is documented in
[`provenance/reader_display_audit.json`](../provenance/reader_display_audit.json).
The raw dataset remains unchanged.
