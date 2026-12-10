#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
app="${1:?provide the lab readapp directory}"
[[ "$app" =~ ^/tmp/ixhistderive\.[a-zA-Z0-9]+/readapp$ && ! -e "$app" ]] || { echo 'expected a new readapp directory';exit 1; }
mkdir -p "$app"
root="$(cd "$here/../../.." && pwd)"
pin=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
git -C "$root/InferenceX-app" archive "$pin" | tar -x -C "$app"
(cd "$app";env -i PATH="$PATH" HOME="$HOME" bun install --offline --frozen-lockfile --ignore-scripts >/dev/null)
