#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source runtime.sh
python3 -B recompute.py "$@"
