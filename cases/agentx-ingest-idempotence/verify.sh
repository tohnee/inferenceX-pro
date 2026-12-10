#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unset PYTHONOPTIMIZE APP_FIX_SOURCE
export PYTHONDONTWRITEBYTECODE=1
cache="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cache/bun" ]];then export PATH="$cache:$PATH";fi
case "${1:-}" in
  ''|--browser|--full) ;;
  *) echo 'usage: bash verify.sh [--browser|--full]' >&2;exit 2;;
esac
python3 -B checksums.py
for prior in ../agentx-validity-fix ../agentx-mixed-provenance .;do
  python3 -B "$prior/patches/verify.py"
done
python3 -B oracle/recompute.py --check
python3 -B oracle/check.py
python3 -B replay/check.py
python3 -B app/check.py
if [[ "${1:-}" == --full ]];then
  python3 -B ../agentx-current-replay/checksums.py
  python3 -B ../agentx-mixed-provenance/checksums.py
  tmp=$(mktemp -d /tmp/ix-idempotence.XXXXXXXX)
  trap 'rm -rf "$tmp"' EXIT
  for version in before after;do
    bash replay/run.sh "$version" --out "$tmp/replay/$version" --jobs "${JOBS:-3}" --dumps "$tmp/dumps/$version"
    bash replay/run.sh "$version" --out "$tmp/replay/$version" --race
  done
  python3 -B replay/check.py --compare "$tmp/replay"
  python3 -B oracle/check.py "$tmp/replay"
  bash app/run.sh "$tmp/dumps" "$tmp/api"
  python3 -B app/check.py "$tmp/api"
  bash fix/test.sh
fi
if [[ -n "${1:-}" ]];then
  python3 -B check_report.py
fi
echo '同源三次重放、原始复算、API 与前沿证据核验通过。'
