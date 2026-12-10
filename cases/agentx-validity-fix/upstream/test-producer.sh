#!/usr/bin/env bash
# Existing worktree, UV cache + Python 3.12 required. Optional --full runs both upstream CI suites.
set -euo pipefail
cd "$(dirname "$0")"
src="${INFERENCEX_FIX_REPO:-$PWD/../worktrees/InferenceX}"
test="$(mktemp -d)"
trap 'rm -rf "$test"' EXIT
base=86b4838bee9107d22b839914aee3bf01a3b823d7
head=0251afebf1efd906478c4b74f8dd906d71fcf334
[[ "$(git -C "$src" rev-parse HEAD)" = "$head" ]]
git -C "$src" diff --binary "$base..$head" | cmp - ../patches/InferenceX.patch
export UV_PROJECT_ENVIRONMENT="$test/env" PYTHONDONTWRITEBYTECODE=1
uv sync --project "$src/inferencex-e2e" --offline --locked --all-extras --group test --no-editable >/dev/null
export PATH="$test/env/bin:$PATH"
mkdir "$test/baseline"
git -C "$src" archive "$base" inferencex-e2e/infx | tar -x -C "$test/baseline"
dir=infx/tests/results/agentic
f="$dir/test_process_agentic_result.py"
cp "$src/inferencex-e2e/$f" "$test/baseline/inferencex-e2e/$f"
cmd=(python -m pytest -q -p no:cacheprovider "$f" -k carries_harness_verdict --tb=short)
if (cd "$test/baseline/inferencex-e2e"; PYTHONPATH="$PWD" "${cmd[@]}" >"$test/red"); then echo '基线没有重现预期失败' >&2;exit 1; fi
grep "10 failed" "$test/red"
grep -q "AssertionError: assert 'absent' is False" "$test/red"
(cd "$src/inferencex-e2e"; "${cmd[@]}")
cd "$src"
python -m pytest -q -p no:cacheprovider -c inferencex-e2e/pyproject.toml "inferencex-e2e/$dir"
if [[ "${1:-}" == --full ]]; then
  r1=0;r2=0
  python -m pytest -q -p no:cacheprovider -c inferencex-e2e/pyproject.toml inferencex-e2e/infx/tests/ collectivex/tests/ operatorx/tests/ ubenchX/ -n 4 --dist worksteal || r1=$?
  python -m pytest -q -p no:cacheprovider -c power_model/pyproject.toml power_model/tests -n 4 || r2=$?
  [[ $r1 == 0 && $r2 == 0 ]]
fi
