#!/usr/bin/env bash
# Run in isolated PG cluster and temporary App source tree.
# Usage: bash frontier/run.sh [output-directory] [pipeline-results-directory]
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
out="${1:-$here}"
mkdir -p "$out"; out="$(cd "$out" && pwd)"
pipeline="$(cd "${2:-$here/../regression/after}" && pwd)"
for target in database selectedRuns regenerated; do
  if [[ ! -f "$pipeline/$target.json" && "${ALLOW_PARTIAL:-0}" != 1 ]]; then
    echo "Missing pipeline output $pipeline/$target.json" >&2; exit 1
  fi
done
version=1.4.4
cache="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-$version/bun"
bunbin="${BUN_FOR_FRONTIER:-$(command -v bun || true)}"
if [[ "$("$bunbin" --version 2>/dev/null || true)" != "$version" && -x "$cache" ]]; then bunbin="$cache"; fi
if [[ "$("$bunbin" --version 2>/dev/null || true)" != "$version" ]]; then
  echo "Set BUN_FOR_FRONTIER to an absolute path to Bun $version, as pinned in the App." >&2; exit 1
fi
pin=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
t="$(mktemp -d /tmp/ixfront.XXXXXXXX)"
cleanup() {
  if [[ -f "$t/pg/postmaster.pid" ]]; then pg_ctl -D "$t/pg" -m fast -w stop >/dev/null; fi
  rm -rf "$t"
}
trap cleanup EXIT
mkdir "$t/app"
git -C "$root/InferenceX-app" archive "$pin" | tar -x -C "$t/app"
cd "$t/app"
# The retrieval and chart paths are unchanged. If available, run them on the patched source tree too.
patch_file="${APP_PATCH:-$here/../patches/InferenceX-app.patch}"
if [[ "${BASE_ONLY:-0}" != 1 ]]; then git apply "$patch_file"; fi
if [[ "${OFFLINE:-1}" == 1 ]]; then
  "$bunbin" install --offline --frozen-lockfile --ignore-scripts >/dev/null
else
  "$bunbin" install --frozen-lockfile --ignore-scripts >/dev/null
fi
cp "$here/replay.ts" packages/app/frontier-replay.ts
# localhost, ephemeral password, and a new cluster. Never accepts an external DB URL.
pw=$(python3 -c 'import secrets;print(secrets.token_hex(18))')
port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
printf '%s\n' "$pw" > "$t/pw"
initdb -D "$t/pg" -U replay -E UTF8 --locale=C --auth-local=trust --auth-host=scram-sha-256 --pwfile="$t/pw" >/dev/null
pg_ctl -D "$t/pg" -l "$t/pg.log" -o "-F -h 127.0.0.1 -p $port -k $t" -w start >/dev/null
createdb -h "$t" -p "$port" -U replay frontier_replay
url="postgresql://replay:$pw@127.0.0.1:$port/frontier_replay"
env -i HOME="$t" PATH="$PATH" TZ=UTC DATABASE_WRITE_URL="$url" "$bunbin" --no-install packages/db/src/migrate.ts --yes --no-ssl > "$t/migration.log"
cd packages/app
env -i PATH="$PATH" HOME="$t" TZ=UTC ALLOW_PARTIAL="${ALLOW_PARTIAL:-0}" DATABASE_READONLY_URL="$url" "$bunbin" --no-install frontier-replay.ts "${PUBLIC_FRONTIER_SNAPSHOT:-$here/../../agentx-current-replay/frontier/public}" "$pipeline" "$out"
python3 -B "$here/reader.py" "$out"
