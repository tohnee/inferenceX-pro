#!/usr/bin/env bash
# Re-run CPU checks on the InferenceX commit studied in the report.
# Requires git, uv, Python 3.12, an initialized local srt-slurm submodule.
# First dependency installation may require network. UV_OFFLINE=1 uses the uv cache.
# Does not launch a Slurm job. Output directory is retained, including logs.
set -euo pipefail
src="$(cd "$(dirname "$0")/../../InferenceX" && pwd)"
pin=86b4838bee9107d22b839914aee3bf01a3b823d7
sub=inferencex-e2e/utils/srt-slurm
test -e "$src/$sub/.git"
run=$(mktemp -d "${TMPDIR:-/tmp}/infx-review.XXXXXX")
echo "Retaining the temporary checkout, environments, logs and test results in $run"
git clone -q --local --no-checkout "$src" "$run/InferenceX"
cd "$run/InferenceX"
git checkout -q --detach "$pin"
sp=$(git rev-parse "$pin:$sub")
git clone -q --no-checkout "$src/$sub" "$sub"
git -C "$sub" checkout -q --detach "$sp"
export HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1
UV_PROJECT_ENVIRONMENT="$run/env" uv sync --python 3.12 --project inferencex-e2e --locked --all-extras --group test --no-editable
uv venv --python 3.12 "$run/video"
uv pip install --python "$run/video/bin/python" 'av==16.1.0' 'numpy==2.3.5' 'pyyaml==6.0.3' 'pytest==9.2.0' 'pydantic==2.14.2'
export PATH="$run/env/bin:$PATH"
(
  cd inferencex-e2e
  python -m infx.matrix.generate full-sweep --config-files configs/nvidia-master.yaml configs/amd-master.yaml --scenario-type fixed-seq-len agentic-coding video-generation --no-evals > "$run/matrix.json"
)
status=0
python -m pytest -q -c inferencex-e2e/pyproject.toml inferencex-e2e/infx/tests/ collectivex/tests/ operatorx/tests/ ubenchX/ -n "${WORKERS:-2}" --dist worksteal --junitxml="$run/main.xml" 2>&1 | tee "$run/main.log" || status=1
python -m pytest -q -c power_model/pyproject.toml power_model/tests --junitxml="$run/power.xml" 2>&1 | tee "$run/power.log" || status=1
PYTHONPATH="$PWD/inferencex-e2e" "$run/video/bin/python" -m pytest -q -c video-generation/pyproject.toml video-generation/tests --junitxml="$run/video.xml" 2>&1 | tee "$run/video.log" || status=1
exit "$status"
