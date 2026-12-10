#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unset APP_FIX_SOURCE APP_PATCH BASE_ONLY ALLOW_PARTIAL
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
for v in before after; do
  bash run.sh "$v" --out "$t/$v" --jobs "${JOBS:-2}"
done
python3 -B check.py --before "$t/before" --after "$t/after"
