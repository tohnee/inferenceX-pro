#!/usr/bin/env bash
# Reconstruct the baseline and its incremental repair without writing to either repo.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=${APP_REPO:-"$here/../../../InferenceX-app"}
first="$here/../../agentx-validity-fix/patches/InferenceX-app.patch"
second="$here/../../agentx-mixed-provenance/patches/InferenceX-app.patch"
patch="$here/../patches/InferenceX-app.patch"
base=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
cached="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cached/bun" ]];then export PATH="$cached:$PATH";fi
[[ $(bun --version) == 1.4.4 ]] || { echo 'Requires Bun 1.4.4' >&2;exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/fix" "$tmp/base/packages"
git -C "$repo" archive "$base" | tar -xf - -C "$tmp/fix"
cd "$tmp/fix"
git apply --check "$first";git apply "$first"
git apply --check "$second";git apply "$second"
cp -R packages/db packages/constants "$tmp/base/packages/"
git apply --check "$patch";git apply "$patch"
opts=(--offline)
if [[ ${ONLINE_INSTALL:-0} == 1 ]]; then
  opts=(--registry=https://registry.npmjs.org)
fi
bun install --filter '@semianalysisai/inferencex-db' --frozen-lockfile --ignore-scripts "${opts[@]}" >"$tmp/install.log" 2>&1 || { cat "$tmp/install.log";exit 1; }
db=$tmp/fix/packages/db
old=$tmp/base/packages/db
ln -s "$db/node_modules" "$old/node_modules"
sql=src/etl/benchmark-ingest-upsert.test.ts
cp "$db/$sql" "$old/$sql"
if (cd "$old";bun test "./$sql") >"$tmp/red" 2>&1;then
  echo 'Expected same-source updates to fail the new assertions before repair' >&2;exit 1
fi
if [[ -n ${TEST_OUTPUT:-} ]];then mkdir -p "$TEST_OUTPUT"; cp "$tmp/red" "$TEST_OUTPUT/red.log";fi
grep -q ' 4 fail' "$tmp/red"
grep -q '(fail) same-source AgentX re-ingest > keeps all trace-derived keys' "$tmp/red"
grep -q '(fail) same-source AgentX re-ingest > refreshes independent aggregate fields' "$tmp/red"
grep -q '(fail) same-source AgentX re-ingest > finishes a same-source interrupted log attachment' "$tmp/red"
grep -q '(fail) same-source AgentX re-ingest > keeps previously derived metrics' "$tmp/red"
echo 'Prior source-fingerprint patch and new SQL assertions'
tail -4 "$tmp/red"
cd "$db"
bun node_modules/typescript/bin/tsc --noEmit --lib esnext,dom,dom.iterable
echo 'DB typecheck with workspace libraries passed'
if ! bun run test:unit >"$tmp/green" 2>&1;then tail -45 "$tmp/green";exit 1;fi
echo 'Incremental patch, all native DB tests'
tail -4 "$tmp/green"
