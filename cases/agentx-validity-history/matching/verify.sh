#!/usr/bin/env bash
# Offline, Python 3.10+ standard library. Regenerate all derived files and compare.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 -B counterexamples.py --out "$tmp/manifest.json"
diff -u siblings/manifest.json "$tmp/manifest.json"
python3 -B match.py --out "$tmp"
for f in counts.json inventory-counts.json points.csv false-artifacts.jsonl; do cmp "$f" "$tmp/$f"; done
for f in points.jsonl.gz false.jsonl.gz unavailable.jsonl.gz; do
  cmp <(gzip -dc "$f") <(gzip -dc "$tmp/$f")
done
python3 -B ledger.py --out "$tmp/ledger.html"
cmp ../ledger.html "$tmp/ledger.html"
python3 -B -m unittest discover -p 'test_*.py'
echo '原始摘要、兄弟工件、逐点清单与统计复查通过。'
