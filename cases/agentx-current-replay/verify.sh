#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
case "${1:-}" in ""|--full|--browser) ;; *) echo 'usage: bash verify.sh [--full|--browser]' >&2; exit 1;; esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 checksums.py
python3 versions.py >/dev/null
python3 pipeline/reuse_probe.py | diff -u pipeline/reuse.json -
python3 pipeline/check.py
python3 pipeline/provenance.py --out "$tmp"
cmp results.csv "$tmp/results.csv"
cmp pipeline/provenance.json "$tmp/pipeline/provenance.json"
python3 retry/verify.py | diff -u retry/matrix.json -
python3 frontier/check.py
if [[ "${1:-}" = --full ]];then
    bash upstream/verify.sh
    bash pipeline/run.sh --out "$tmp/replay"
    python3 pipeline/check.py "$tmp/replay"
    python3 pipeline/provenance.py --pipeline "$tmp/replay" --out "$tmp"
    cmp results.csv "$tmp/results.csv"
    cmp pipeline/provenance.json "$tmp/pipeline/provenance.json"
    python3 retry/replay.py --out "$tmp/retry"
    python3 retry/verify.py --results "$tmp/retry" | diff -u retry/matrix.json -
    bash frontier/run.sh "$tmp/frontier" "$tmp/replay"
    python3 frontier/check.py "$tmp/frontier" --browser
    cmp frontier/outcomes.json "$tmp/frontier/outcomes.json"
fi
if [[ -n "${1:-}" ]];then
    python3 frontier/check.py --browser
    python3 check_report.py
fi
echo '七点工件身份、三态、重试选择与前沿复核通过。'
