#!/usr/bin/env bash
# 在隔离副本验证该报告对应的源码。需要 Git、Bun 1.4.4、Node 26.13.1 与 npm registry 网络或本地依赖缓存。
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
repo=${1:-"$here/../../InferenceX-app"}
commit=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
dir=$(mktemp -d "${TMPDIR:-/tmp}/app-verification.XXXXXX")
trap 'rm -rf "$dir"' EXIT
git -C "$repo" archive "$commit" | tar -x -C "$dir"
cd "$dir"
export CI=1
bun --version
node --version
bun install --frozen-lockfile --ignore-scripts --registry https://registry.npmjs.org
bun run typecheck
for package in constants mcp skills; do
  bun run --cwd "packages/$package" test:unit
done
for package in app db; do
  bun run --cwd "packages/$package" test:unit --timeout=30000
done
cd "$dir/packages/app"
bun run "$here/app_metric_probe.ts" "$dir"
