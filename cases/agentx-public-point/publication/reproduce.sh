#!/usr/bin/env bash
# Archive only pinned source trees into a disposable workspace. No GitHub/DB calls.
# Initial dependency installation may need the registries. Set OFFLINE=1 with a populated cache.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
ix=1ab14727142865d5b1315fc278fdbed1f7d5dae6
app=6537736218358ea9a08d83cf951d5e4d5896fbf2
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
mkdir "$t/w" "$t/app" "$t/infx" "$t/deps"
git -C "$root/InferenceX" archive "$ix" inferencex-e2e | tar -x -C "$t/infx"
git -C "$root/InferenceX-app" archive "$app" packages/db packages/constants | tar -x -C "$t/app"
cp "$here/package.json" "$here/bun.lock" "$t/deps/"
cd "$t/deps"
if [[ "${OFFLINE:-0}" == 1 ]]; then
  export UV_OFFLINE=1
  bun install --offline --frozen-lockfile --ignore-scripts
else
  bun install --frozen-lockfile --ignore-scripts --registry https://registry.npmjs.org
fi
mkdir -p node_modules/@semianalysisai
ln -s "$t/app/packages/constants" node_modules/@semianalysisai/inferencex-constants
ln -s "$t/deps/node_modules" "$t/app/node_modules"
cp "$here/probe.ts" "$t/app/packages/db/probe.ts"
uv venv --python 3.12 "$t/env"
uv pip install --python "$t/env/bin/python" -r "$here/requirements.txt"
python="$t/env/bin/python"
"$python" "$here/verify_receipt.py" > "$t/w/receipt.json"
cd "$t"
PYTHONPATH="$t/infx/inferencex-e2e" "$python" "$here/probe.py" "$here/../evidence/archives" "$t/w" > "$t/probe.log" 2>&1 || { tail -20 "$t/probe.log"; exit 1; }
bun --no-install "$t/app/packages/db/probe.ts" "$t/w/app-input.json" "$t/w/app.json"
for name in receipt producer app; do
  cmp "$here/$name.json" "$t/w/$name.json" || { diff -u "$here/$name.json" "$t/w/$name.json"; exit 1; }
done
echo 'Verified receipt, producer controls, local database and query results.'
