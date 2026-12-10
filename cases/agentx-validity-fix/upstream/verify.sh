#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
python3 -B replay.py --out "$t"
for f in before after aggregates retry-aggregates; do cmp "$t/$f.json" "$f.json"; done
echo '8 份原件 × 3 种标记 × 2 个生产端版本，全部通过。'
