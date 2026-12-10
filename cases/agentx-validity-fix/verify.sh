#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
unset APP_FIX_SOURCE APP_PATCH BASE_ONLY ALLOW_PARTIAL
case "${1:-}" in ''|--full|--browser) ;; *) echo 'usage: bash verify.sh [--full|--browser]' >&2;exit 1;; esac
python3 checksums.py
python3 patches/verify.py
python3 regression/check.py
python3 frontier/check.py
python3 checks/reproduced.py
if [[ "${1:-}" == --full ]];then
  t=$(mktemp -d)
  trap 'rm -rf "$t"' EXIT
  python3 ../agentx-current-replay/checksums.py
  bash upstream/verify.sh
  bash checks/receipt.sh
  for v in before after; do
    bash regression/run.sh "$v" --out "$t/$v" --jobs "${JOBS:-2}"
    bash regression/run.sh "$v" --populated --out "$t/populated-$v.json"
  done
  bash frontier/run.sh "$t/frontier" "$t/after"
  python3 frontier/check.py "$t/frontier"
  python3 frontier/check_browser.py "$t/frontier"
  bash optional-gcs/run.sh "$t/gcs"
  python3 checks/reproduced.py "$t"
fi
if [[ -n "${1:-}" ]];then
  python3 frontier/check_browser.py
  python3 check_report.py
fi
echo '补丁、回执、重试与前沿验证通过。'
