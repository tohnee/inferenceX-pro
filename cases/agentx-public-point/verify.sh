#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
if [[ -n "${1:-}" && "${1:-}" != --full ]];then echo 'usage: bash verify.sh [--full]' >&2;exit 2;fi
python3 acquisition/verify_chain.py | diff -u evidence/chain.json -
echo '通过。GitHub 工件、配方、运行与数据库点身份一致。'
bash metrics/verify.sh
python3 dashboard/capture_api.py dashboard/api --offline | diff -u dashboard/api/selected.json -
python3 dashboard/detail_series.py dashboard/detail --offline >/dev/null
python3 publication/verify_receipt.py | diff -u publication/receipt.json -
echo '通过。公开主图、详情时序和生产回执与存档一致。'
if [[ "${1:-}" == --full ]];then
  bash acquisition/matrix.sh | diff -u evidence/matrix-row.json -
  echo '通过。历史配置矩阵中唯一配方指纹匹配。'
  bash publication/reproduce.sh
fi
