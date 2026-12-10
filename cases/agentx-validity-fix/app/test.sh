#!/usr/bin/env bash
# Run the shipped diff, including a pre-fix regression check, in a temporary directory.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
repo=${APP_REPO:-"$here/../../../InferenceX-app"}
patch="$here/../patches/InferenceX-app.patch"
bun=$(command -v "${BUN:-bun}")
if [[ $("$bun" --version) != 1.4.4 ]]; then
  echo 'Use BUN=/absolute/path/to/bun with Bun 1.4.4, as pinned by the source workspace.' >&2
  exit 2
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/base" "$tmp/fix" "$tmp/bin"
ln -s "$bun" "$tmp/bin/bun"
export PATH="$tmp/bin:$PATH"
# The real workspace fixtures, package locks and policies accompany the DB sources.
git -C "$repo" archive "$base" | tar -xf - -C "$tmp/fix"
git -C "$repo" archive "$base" packages/db packages/constants tsconfig.base.json | tar -xf - -C "$tmp/base"
cd "$tmp/fix"
git apply --check "$patch"
git apply "$patch"
opts=(--offline)
if [[ ${ONLINE_INSTALL:-0} == 1 ]]; then
  opts=(--registry=https://registry.npmjs.org)
fi
bun install --filter '@semianalysisai/inferencex-db' --frozen-lockfile --ignore-scripts "${opts[@]}" >"$tmp/install.log" 2>&1 || { cat "$tmp/install.log"; exit 1; }
db=$tmp/fix/packages/db
before=$tmp/base/packages/db
ln -s "$db/node_modules" "$before/node_modules"
# The root typecheck supplies the DOM libraries. The standalone DB config omits them.
for part in base fix; do
  (cd "$tmp/$part/packages/db"; bun node_modules/typescript/bin/tsc --noEmit) >"$tmp/$part.tsc" 2>&1 || true
done
cmp "$tmp/base.tsc" "$tmp/fix.tsc"
echo 'Standalone DB tsc diagnostics, identical before and after'
cat "$tmp/fix.tsc"
(cd "$db";bun node_modules/typescript/bin/tsc --noEmit --lib esnext,dom,dom.iterable)
echo 'DB tsc with workspace libraries passed'
tests=(./src/etl/retry-copies.test.ts ./src/lib/ci-artifact-preparation.test.ts ./src/lib/github-artifacts.test.ts)
for file in "${tests[@]}"; do cp "$db/$file" "$before/$file";done
if (cd "$before";bun test "${tests[@]}") >"$tmp/red" 2>&1; then
  echo 'Expected new assertions to fail on baseline' >&2
  exit 1
fi
# Verify that the red run exercised the behavior, with no missing module / runtime error.
grep -q '(fail) AgentX submission selection > rejects an explicit false' "$tmp/red"
grep -q '(fail) AgentX submission selection > uses same-suffix legacy' "$tmp/red"
if grep -Eq 'ERR_MODULE_NOT_FOUND|SyntaxError|ReferenceError' "$tmp/red"; then cat "$tmp/red"; exit 1; fi
echo 'Base code plus new behavioral tests'
tail -4 "$tmp/red"
(cd "$db"; bun run test:unit) >"$tmp/green" 2>&1 || { tail -45 "$tmp/green"; exit 1; }
echo 'Patched DB project suite'
tail -4 "$tmp/green"
