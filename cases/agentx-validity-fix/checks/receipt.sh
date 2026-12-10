#!/usr/bin/env bash
# Rerun the same integration test against base and patched app code in a disposable directory.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
old="$root/cases/agentx-current-replay/pipeline"
pin=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
patch="${APP_PATCH:-$here/../patches/InferenceX-app.patch}"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cache/bun" ]]; then export PATH="$cache:$PATH";fi
[[ "$(bun --version)" == 1.4.4 ]]
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
out="${1:-$tmp}"
mkdir -p "$out"; out="$(cd "$out" && pwd)"
mkdir "$tmp/app" "$tmp/deps" "$tmp/home"
cd "$tmp/deps"
cp "$old/package.json" "$old/bun.lock" .
bun install --offline --frozen-lockfile --ignore-scripts >/dev/null
mkdir -p node_modules/@semianalysisai
ln -s "$tmp/app/packages/constants" node_modules/@semianalysisai/inferencex-constants
ln -s "$tmp/deps/node_modules" "$tmp/app/node_modules"
cd "$tmp/app"
git -C "$root/InferenceX-app" archive "$pin" packages/db packages/constants | tar -xf -
testfile=packages/db/src/ingest-ci-run-pglite.test.ts
git apply --include="$testfile" "$patch"
test_receipt() {
  env -i HOME="$tmp/home" PATH="$PATH" TMPDIR="$tmp/" bun test "./$testfile"
}
if test_receipt >"$tmp/red" 2>&1;then echo 'Expected receipt test to fail on the base code' >&2; exit 1;fi
grep -q 'agenticSubmissions' "$tmp/red"
grep -q 'writes one config' "$tmp/red"
git apply --exclude="$testfile" --include='packages/db/**' "$patch"
test_receipt >"$tmp/green" 2>&1 || { cat "$tmp/green"; exit 1; }
for v in red green;do
  sed "s|$tmp|\$TEMP|g" "$tmp/$v" >"$out/receipt-$v.log"
  grep -E '^ [0-9]+ (pass|fail)' "$tmp/$v"
done

