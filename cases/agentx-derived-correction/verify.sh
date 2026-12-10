#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
cache="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cache/bun" ]];then export PATH="$cache:$PATH";fi
case "${1:-}" in
  ''|--browser|--full) ;;
  *) echo 'usage: bash verify.sh [--browser|--full]' >&2;exit 2;;
esac
check() {
  python3 -B lab/state.py check "$1"
  python3 -B lab/check.py "$1"
  python3 -B correction/check.py "$1"
  python3 -B app/check.py "$1/app"
}
python3 -B checksums.py
python3 -B ../agentx-ingest-idempotence/checksums.py
for prior in ../agentx-validity-fix ../agentx-mixed-provenance ../agentx-ingest-idempotence;do
  python3 -B "$prior/patches/verify.py"
done
python3 -B identity/recompute.py
python3 -B correction/test_scope.py
check evidence
if [[ "${1:-}" == --full ]];then
  python3 -B ../agentx-current-replay/checksums.py
  python3 -B ../agentx-history-correction/checksums.py
  tmp=$(mktemp -d /tmp/ixderived-verify.XXXXXXXX)
  trap 'rm -rf "$tmp"' EXIT
  bash lab/run.sh "$tmp"
  check "$tmp"
  cmp evidence/dry-run.csv "$tmp/dry-run.csv"
fi
if [[ -n "${1:-}" ]];then python3 -B check_report.py;fi
echo '来源身份、37 项纠正、回滚与同群图表核验通过。'
