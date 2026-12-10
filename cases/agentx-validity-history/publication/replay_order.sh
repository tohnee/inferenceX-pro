#!/usr/bin/env bash
# Local SQL experiment, no production connection. OFFLINE=1 reuses local registry cache.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../../../InferenceX-app" && pwd)"
pin=b13806f86e03eeb7d5aa436463505c1b60e14c83
driver=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
cp "$here/package.json" "$here/bun.lock" .
if [[ "${OFFLINE:-0}" = 1 ]];then bun install --offline --frozen-lockfile --ignore-scripts
else bun install --frozen-lockfile --ignore-scripts --registry https://registry.npmjs.org;fi
git -C "$repo" archive "$pin" packages/db packages/constants | tar -x
mkdir -p node_modules/@semianalysisai
ln -s "$tmp/packages/constants" node_modules/@semianalysisai/inferencex-constants
# Use the old migrations & old business logic, plus only a test transport adapter.
helper=packages/db/src/lib/test-pglite.ts
git -C "$repo" show "$driver:$helper" | sed -n '/export async function pgliteDriverSql/,$p' >>"$helper"
cat >>"$helper" <<'TS'
import os from 'node:os';
import path from 'node:path';
import postgres from 'postgres';
import { PGLiteSocketServer } from '@electric-sql/pglite-socket';
TS
cp "$here/order.ts" packages/db/order.ts
unzip -p "$here/445010/11881350124.zip" agg_bmk.json > data.json
bun --no-install packages/db/order.ts data.json order.json
cmp "$here/445010/order.json" order.json
cat order.json
