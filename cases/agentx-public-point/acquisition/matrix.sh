#!/usr/bin/env bash
# Recreate the historical planning matrix in a temporary directory. Runs on CPU.
set -euo pipefail
case_dir="$(cd "$(dirname "$0")/.." && pwd)"
repo="$case_dir/../../InferenceX"
sha=1ab14727142865d5b1315fc278fdbed1f7d5dae6
sub=inferencex-e2e/utils/srt-slurm
work=$(mktemp -d)
trap 'python3 -c "import sys,shutil; shutil.rmtree(sys.argv[1])" "$work"' EXIT
git -C "$repo" archive "$sha" inferencex-e2e | tar -xf - -C "$work"
git -C "$repo/$sub" archive "$(git -C "$repo" rev-parse "$sha:$sub")" | tar -xf - -C "$work/$sub"
cd "$work/inferencex-e2e"
UV_PROJECT_ENVIRONMENT="$work/env" uv sync --python 3.12 --locked --all-extras --group test --no-install-project
"$work/env/bin/python" -m infx.matrix.generate full-sweep --config-files configs/nvidia-master.yaml --scenario-type agentic-coding --no-evals > "$work/matrix.json"
python3 - "$work/matrix.json" "$case_dir/evidence/point.json" <<'PY'
import json,sys
rows,point=[json.load(open(x)) for x in sys.argv[1:]]
hits=[r for r in rows if r.get('recipe-fingerprint')==point['recipe_fingerprint']]
assert len(hits)==1
print(json.dumps(hits[0],indent=2))
PY
