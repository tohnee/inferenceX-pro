#!/usr/bin/env bash
# Recompute both points and compare their complete reports with saved JSON.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -f "$tmp/results.json" "$tmp/contrast-results.json"; rmdir "$tmp"' EXIT
python3 metrics/recompute.py > "$tmp/results.json"
python3 metrics/recompute.py --raw evidence/archives/15776674279.zip --aggregate evidence/archives/15775578673.zip \
  --point evidence/contrast-point.json --point-id 448827 --skip-server > "$tmp/contrast-results.json"
for n in results contrast-results;do
  diff -u "metrics/$n.json" "$tmp/$n.json"
done
echo '通过。两个测点的指标复算与保存结果一致。'
