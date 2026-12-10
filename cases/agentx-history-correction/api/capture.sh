#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
app="$1"; out="$2"; stage="$3"
[[ "$app" == "$WORK/app" && -f "$WORK/run-token" && -f "$WORK/pg/postmaster.pid" ]] || { echo "use the isolated history lab" >&2;exit 1; }
case "$DATABASE_READONLY_URL" in *@"127.0.0.1:$PGPORT/history_lab") ;; *) echo 'wrong database URL' >&2;exit 1;; esac
mkdir -p "$out";out=$(cd "$out" && pwd)
cd "$app/packages/app"; runner="history-read-$$.ts"
trap 'rm -f "$runner"' EXIT
cp "$here/capture.ts" "$runner"
env -i HOME="$WORK/home" PATH="$PATH" TZ=UTC DATABASE_SSL=false DATABASE_READONLY_URL="$DATABASE_READONLY_URL" bun --preload next/dist/server/node-environment-baseline --no-install "$runner" "$here/../../agentx-current-replay/frontier/public" "$out" "$stage"
