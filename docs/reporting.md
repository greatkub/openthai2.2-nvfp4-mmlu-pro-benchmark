# Regenerating the reports

The saved Markdown, PDF and Excel files can be read without installing any
reporting tools. Download the `.xlsx` file before opening it in a spreadsheet
application. Its seven tabs include the complete stored question, choices and
model response; start with **Summary**, then **Read me**.

Report refreshes read saved results and metadata. They do not send model
requests, rerun the benchmark or change its recorded scores.

## Markdown and PDF with a local Python environment

Use a virtual environment for Python packages, rather than modifying the
system Python installation. From the repository root:

```sh
python3 -m venv .venv-report
.venv-report/bin/python -m pip install reportlab
.venv-report/bin/python generate_report.py --project . --phase quick --skip-xlsx
.venv-report/bin/python generate_report.py --project . --phase full --skip-xlsx
```

PDF generation also needs the Garuda Thai TrueType fonts at
`/usr/share/fonts/truetype/tlwg/Garuda.ttf` and `Garuda-Bold.ttf` (the bold font
falls back to regular if absent). Install Garuda using your operating system's
font package manager before running these commands. A missing font is reported
as a PDF error; the Markdown and JSON snapshot are still written.

`--skip-xlsx` bypasses Node entirely, exits successfully when Markdown/PDF
generation succeeds, and leaves existing workbooks unchanged. Each successful
refresh updates the main report plus its `reports/quick/` or `reports/full/`
snapshot. Run full last to leave the main view on the complete test split.
`reports/report_data.json` is a generated intermediate file and is excluded
from the public repository.

The configuration is JSON-compatible YAML, so parsing it needs only Python's
standard library. Non-JSON YAML requires PyYAML. PDF requires ReportLab.
`REPORT_PYTHON` can select a Python executable containing ReportLab when the
initial executable does not have it.

## Optional Excel regeneration in an authorized Codex runtime

The workbook builder imports `@oai/artifact-tool`. The runtime used for this
report contains a private package; its dependency bundle is not redistributed
by this repository. Excel regeneration therefore requires an authorized
Codex environment that already supplies that package. The prebuilt workbooks
are provided for readers who do not have that runtime.

In such an environment, expose its existing module installation to the
builder and run the same commands without `--skip-xlsx`:

```sh
python3 generate_report.py --project . --phase quick
python3 generate_report.py --project . --phase full
```

`REPORT_NODE` selects the Node executable. It does not install or grant access
to `@oai/artifact-tool`, and selecting an ordinary Node binary is insufficient
when that module is unavailable. Local `node_modules` and runtime bundles are
ignored and must not be committed.

## Public metadata and measurement integrity

The public metadata copy omits local host identity and unrelated workload
inventory. Provenance source paths are repository-relative. The report labels
the curated environment evidence and retains the original inspection digest;
the redaction record is [provenance/publication.json](../provenance/publication.json).
Completed process timestamps are read from
`provenance/process_timing.json` when the live `checkpoints/process.json` is
absent. This preserves the recorded benchmark-process duration without
publishing a live process ID or local checkout path.

Questions, model outputs, question IDs, recorded scores and performance
measurements remain unchanged. Display escaping of XML-illegal control
characters applies only to derived Excel text; raw questions and model inputs
remain intact. Exact scores and units remain available on the **Run** tab and
in the saved result files.
