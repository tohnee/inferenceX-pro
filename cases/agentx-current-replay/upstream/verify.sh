#!/usr/bin/env bash
# Fully offline by default. Set AGENTX_PYTHON to a Python with agentx-harness==1.0.14.
# Otherwise uv creates a disposable venv using its local cache.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
unset PYTHONPATH
if [[ -n "${AGENTX_PYTHON:-}" ]]; then
  py="$AGENTX_PYTHON"
else
  mode=(--offline)
  if [[ "${1:-}" == '--install' ]]; then mode=(); fi
  uv venv --offline --python 3.11 "$tmp/env"
  py="$tmp/env/bin/python"
  uv pip install ${mode[@]+"${mode[@]}"} --python "$py" -r package/requirements.txt package/*.whl >"$tmp/install.log" 2>&1 || { cat "$tmp/install.log"; exit 1; }
fi
"$py" -B harness.py --out "$tmp/harness.json"
"$py" -B harness.py --wheel --out "$tmp/wheel.json"
cmp "$tmp/harness.json" "$tmp/wheel.json"
"$py" -B replay.py --out "$tmp" >"$tmp/score.log" 2>&1 || { tail -40 "$tmp/score.log"; exit 1; }
"$py" -B gates.py --out "$tmp"
for f in aggregates results harness gates; do cmp "$tmp/$f.json" "$f.json"; done
echo '7 组日志、两个 Harness 来源、21 个输入和 42 次评分复查通过。'
