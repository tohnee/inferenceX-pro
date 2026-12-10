#!/usr/bin/env bash
# Call once after each committed step against the same running database.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="${1:?readapp directory}";out="${2:?output directory}";stage="${3:?stage}"
read="${DATABASE_READONLY_URL:-${READ_URL:-}}"
[[ "$app" == "$WORK/readapp" && "$WORK" =~ ^/tmp/ixderived\.[a-zA-Z0-9]+$ ]] || { echo 'requires private lab';exit 1; }
case "$read" in *@"127.0.0.1:$PGPORT/derived_lab") ;; *) echo 'requires local derived_lab';exit 1;; esac
mkdir -p "$out";out="$(cd "$out" && pwd)"
cd "$app/packages/app"
name="derived-reader-$$.ts"
trap 'rm -f "$name"' EXIT
cp "$here/capture.ts" "$name"
env -i HOME="$WORK" PATH="$PATH" TZ=UTC DATABASE_SSL=false DATABASE_READONLY_URL="$read" bun --preload next/dist/server/node-environment-baseline --no-install "$name" "$stage" "$out"
