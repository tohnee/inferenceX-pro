#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
unset APP_FIX_SOURCE
for v in previous fixed;do
  bash run.sh "$v" --out "$tmp/$v" --jobs "${JOBS:-1}"
  bash run.sh "$v" --out "$tmp/$v" --race
done
python3 -B check.py --compare "$tmp"
