#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source runtime.sh
python3 -B checksums.py
python3 -B ../agentx-validity-history/population/census.py population --offline
python3 -B - <<'PY'
import sys
sys.path.insert(0,'receipts')
import parse
assert parse.parse()==parse.lines(parse.S/'jobs.jsonl.gz')
PY
t=$(mktemp -d /tmp/ixhistderive.XXXXXXXX)
trap 'rm -rf "$t"' EXIT
python3 -B scan/audit.py "$t/results" --snapshot-v1
for f in results/*;do cmp "$f" "$t/results/${f#results/}";done
python3 -B check.py
if [[ "${1:-}" != --light ]]; then
  bash frontier/prepare.sh "$t/readapp"
  python3 -B scan/mapping.py "$t" "$t/maps" 2>"$t/mapper.log" || { tail "$t/mapper.log";exit 1; }
  cmp receipts/revisions.json "$t/maps/revisions.json"
  cmp <(gzip -dc sources/mapper.jsonl.gz) <(gzip -dc "$t/maps/mapper.jsonl.gz")
  bash witness/run.sh "$t/transaction.json" "$t/readapp" >"$t/replay.log" 2>&1 || { tail "$t/replay.log"; exit 1; }
  cmp witness/transaction.json "$t/transaction.json"
  python3 -B frontier/project.py "$t" "$t/results" "$t/frontier"
  for f in "$t/frontier"/*;do cmp "$f" "frontier/${f##*/}";done
  echo "Historical transaction replay and all panel projections reproduced."
fi
