#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
# Successful answers, including incorrect/invalid/truncated answers, are immutable.
# Only unfinished or bounded-retry infrastructure failures are eligible.
# start.sh also requeues unfinished calibration summaries under run.lock.
# A completed run is verified locally and only its reports are refreshed.
exec ./start.sh
