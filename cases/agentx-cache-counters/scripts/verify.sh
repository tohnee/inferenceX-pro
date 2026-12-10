#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
case_dir=$(cd "$here/.." && pwd)
out=${1:?Usage: verify.sh NEW_OUTPUT_DIR [--db]}
mkdir -p "$out"
out=$(cd "$out" && pwd)
if [[ "$out" == "$case_dir/evidence" || "$out" == "$case_dir/inputs" ]]; then
  echo "Choose a separate output directory for independent results." >&2
  exit 2
fi
if [[ $# -gt 2 || ( $# -eq 2 && "$2" != "--db" ) ]]; then
  echo "Usage: verify.sh NEW_OUTPUT_DIR [--db]" >&2
  exit 2
fi
export PYTHONDONTWRITEBYTECODE=1
cached="$HOME/.cache/inferencex-replay/bun-1.4.4/bun"
if [[ -x "$cached" ]]; then export PATH="$(dirname "$cached"):$PATH"; fi
python3 "$here/inputs.py" "$out/input" --out "$out/hashes.json"
python3 "$here/recompute.py" "$out/input" --out "$out/recomputed.json"
python3 "$here/server_log.py" "$out/input" "$out/worker.json" --ledger "$out/recomputed.json"
bun "$here/wire-hash.ts" "$out/input" "$out/wire-md5.json"
bash "$here/historical.sh" "$out/input" "$out/historical-native.json" "$out/recomputed.json"
python3 "$here/receipts.py" "$case_dir/inputs/production" "$out/wire-md5.json" "$out/receipts.json"
for name in hashes recomputed worker wire-md5 historical-native receipts; do
  cmp "$case_dir/evidence/$name.json" "$out/$name.json"
done
python3 - "$case_dir/evidence/receipts.json" "$out/wire-md5.json" <<'PY'
import json, sys
receipts, hashes = (json.load(open(path)) for path in sys.argv[1:])
for point, fields in hashes.items():
    row = receipts["points"][point]["postflight"]["row"]
    assert all(row[name] == value for name, value in fields.items()), point
print("Matched 8 archived production attachment hashes and all four independent reconstructions.")
PY
if [[ ${2:-} == --db ]]; then
  bash "$here/replay.sh" "$out/lab"
fi

