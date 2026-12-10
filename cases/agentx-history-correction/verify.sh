#!/usr/bin/env bash
# All database writes in --full are scoped by lab.sh to its fresh local cluster.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
case "${1:-}" in ''|--browser|--full) ;; *) echo 'usage: bash verify.sh [--browser|--full]' >&2;exit 2;; esac
python3 -B checksums.py
python3 -B ../agentx-validity-fix/patches/verify.py
python3 -B inspection/test_state.py
python3 -B inspection/index.py evidence
python3 -B inspection/backup.py check evidence
python3 -B seed/verify.py
python3 -B seed/trace.py --check evidence
python3 -B api/check.py evidence/api
if [[ "${1:-}" == --full ]];then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  python3 -B ../agentx-current-replay/checksums.py
  bash lab.sh --out "$tmp/results"
  python3 -B inspection/index.py evidence --compare "$tmp/results"
  python3 -B inspection/backup.py check "$tmp/results"
  python3 -B seed/trace.py --check "$tmp/results"
  python3 -B api/check.py "$tmp/results/api"
  python3 -B api/check_browser.py "$tmp/results/api"
fi
if [[ -n "${1:-}" ]];then
  python3 -B api/check_browser.py evidence/api
  python3 -B check_report.py
fi
echo '历史纠正、回滚和幂等性复核通过。'
