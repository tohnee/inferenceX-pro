#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unset PYTHONOPTIMIZE APP_FIX_SOURCE
export PYTHONDONTWRITEBYTECODE=1
cache="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cache/bun" ]];then export PATH="$cache:$PATH";fi
case "${1:-}" in ''|--browser|--full) ;; *) echo 'usage: bash verify.sh [--browser|--full]' >&2;exit 2;; esac
python3 -B checksums.py
python3 -B ../agentx-validity-fix/patches/verify.py
python3 -B patches/verify.py
python3 -B production/check.py
python3 -B production/fingerprint.py
python3 -B history/check.py
python3 -B history/explore.py --check
python3 -B current/check.py
if [[ "${1:-}" == --full ]];then
  python3 -B ../agentx-current-replay/checksums.py
  python3 -B production/fingerprint.py --full
  bash history/verify.sh
  bash current/verify.sh
  bash fix/test.sh
fi
if [[ -n "${1:-}" ]];then
  python3 -B history/check_browser.py
  python3 -B check_report.py
fi
echo '生产来源、历史 SQL 事件和修复回归核对通过。'
