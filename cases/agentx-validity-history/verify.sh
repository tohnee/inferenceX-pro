#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
if [[ -n "${1:-}" && "${1:-}" != --full ]];then echo 'usage: bash verify.sh [--full]' >&2;exit 2;fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export AUDIT_OUT="$tmp"
python3 checksums.py
python3 population/census.py population --offline
python3 acquisition/check.py | diff -u acquisition/check.json -
bash matching/verify.sh
python3 supplemental/verify.py | diff -u supplemental/summary.json -
python3 audit/trace.py
cmp audit/trace.json "$tmp/trace.json"
python3 audit/recompute.py
cmp audit/recomputed.json "$tmp/recomputed.json"
python3 publication/verify_cases.py | diff -u publication/verified.json -
python3 visibility/capture.py visibility/api --offline
if [[ "${1:-}" == --full ]];then
    python3 audit/code.py
    cmp audit/code.json "$tmp/code.json"
    cmp audit/links.md "$tmp/links.md"
    OFFLINE=1 bash publication/replay_order.sh
    python3 matching/check_ledger.py
    python3 check_report.py
fi
echo '历史点、原始标记、覆盖率、生产派发与历史图表均通过复查。'
