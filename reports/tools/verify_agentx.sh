#!/usr/bin/env bash
# 复跑同一批单元测试和发行包冒烟测试。依赖安装阶段需要网络或 uv 缓存。
set -euo pipefail
tools=$(cd "$(dirname "$0")" && pwd)
cd "${1:-$tools/../../agentx-harness}"
work=$(mktemp -d)
echo "结果与环境保存在 $work"
git rev-parse HEAD
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 HF_DATASETS_OFFLINE=1
export MPLCONFIGDIR="$work/mpl" HYPOTHESIS_STORAGE_DIRECTORY="$work/hypothesis"
uv venv --python 3.11 "$work/unit"
python="$work/unit/bin/python"
uv pip install --python "$python" -c "$tools/agentx-environment.txt" -r pyproject.toml --extra test tomlkit hatchling python-multipart
uv pip install --python "$python" --no-build-isolation --no-deps .
mkdir "$work/mocks"
for pkg in aiperf_mock_server aiperf_mock_amdsmi; do
    ln -s "$PWD/tests/$pkg" "$work/mocks/$pkg"
done
selected=()
while IFS= read -r path; do selected+=("$path"); done < "$tools/agentx-tests.txt"
status=0
PYTHONPATH="$PWD/src:$work/mocks:$PWD" "$python" -m pytest -o addopts= -p no:cacheprovider -q -rsx "${selected[@]}" | tee "$work/tests.log" || status=$?
tag=$(git describe --tags --exact-match --match 'agentx-v*')
version=${tag#agentx-v}
"$python" - "$work/build" "$tag" <<'PY'
from pathlib import Path
import sys
from tools.build_agentx_release import prepare_source, release_version
prepare_source(Path.cwd(), Path(sys.argv[1]), release_version(sys.argv[2]))
PY
uv build --no-build-isolation --offline --python "$python" --out-dir "$work/dist" "$work/build"
uv venv --python 3.11 "$work/release"
uv pip install --python "$work/release/bin/python" -c "$tools/agentx-release-environment.txt" "$work/dist/"*.whl
unset PYTHONDONTWRITEBYTECODE
"$work/release/bin/python" -m compileall -q "$work/release/lib/python3.11/site-packages/aiperf"
cat > "$work/agentx" <<WRAPPER
#!/usr/bin/env bash
export AIPERF_SERVICE_REGISTRATION_TIMEOUT=120
exec "$work/release/bin/agentx" "\$@"
WRAPPER
chmod +x "$work/agentx"
"$work/release/bin/python" tools/smoke_agentx_package.py --executable "$work/agentx" --expected-version "$version" --output-dir "$work/smoke"
exit "$status"
