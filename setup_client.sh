#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
mkdir -p logs checkpoints results reports
python3 maintenance.py source-check
if ! [[ -x .venv/bin/python ]]; then
  uv venv --python /usr/bin/python3 .venv
fi
uv pip install --python .venv/bin/python 'pyarrow==23.0.1'
.venv/bin/python prepare.py
python3 -m unittest discover -s tests -v
uv pip freeze --python .venv/bin/python > checkpoints/client-requirements.lock
