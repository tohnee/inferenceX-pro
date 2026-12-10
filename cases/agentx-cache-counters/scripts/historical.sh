#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
input=${1:?pass the directory created by inputs.py}
out=${2:?pass an output JSON file}
ledger=${3:-"$here/../evidence/recomputed.json"}
w=$(mktemp -d /tmp/ixcachehist.XXXXXXXX)
trap 'rm -rf "$w"' EXIT
cached="$HOME/.cache/inferencex-replay/bun-1.4.4/bun"
if [[ -x "$cached" ]]; then export PATH="$(dirname "$cached"):$PATH"; fi
commit=3ea11c8a407b093a84cd82f403322e7e9cd87812
git -C "$root/InferenceX-app" archive "$commit" packages/db packages/constants | tar -xf - -C "$w"
mkdir "$w/runtime"
cp "$root"/cases/agentx-mixed-provenance/history/lock/445010/{package.json,bun.lock} "$w/runtime/"
(cd "$w/runtime"; bun install --offline --frozen-lockfile --ignore-scripts >/dev/null)
ln -s "$w/runtime/node_modules" "$w/node_modules"
mkdir -p "$w/packages/db/node_modules/@semianalysisai"
ln -s "$w/packages/constants" "$w/packages/db/node_modules/@semianalysisai/inferencex-constants"
cp "$here/historical.ts" "$w/packages/db/case-historical.ts"
env -i PATH="$PATH" HOME="$w" TZ=UTC bun --no-install "$w/packages/db/case-historical.ts" "$input" "$ledger" "$out"
