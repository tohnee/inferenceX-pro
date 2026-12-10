#!/usr/bin/env bash
set -euo pipefail
start="$PWD"
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
old="$root/cases/agentx-current-replay/pipeline"
version="${1:?first argument must be before or after}"
shift
case "$version" in before|after);; *) exit 2;; esac
pin=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
cached="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cached/bun" ]]; then export PATH="$cached:$PATH";fi
[[ "$(bun --version)" = 1.4.4 ]] || { echo "Bun 1.4.4 is required" >&2; exit 1; }
t=$(mktemp -d /tmp/ixdb.XXXXXXXX)
function cleanup {
  if [[ -f "$t/pg/postmaster.pid" ]];then pg_ctl -D "$t/pg" -m fast -w stop >/dev/null;fi
  rm -rf "$t"
}
trap cleanup EXIT
mkdir "$t/app" "$t/deps" "$t/bin"
git -C "$root/InferenceX-app" archive "$pin" packages/db packages/constants .github/scripts/check-database-writes.sh |tar -x -C "$t/app"
if [[ "$version" == after ]]; then
  if [[ -n "${APP_FIX_SOURCE:-}" ]]; then
    cp -R "$APP_FIX_SOURCE/packages/db/src/." "$t/app/packages/db/src/"
  else
    (cd "$t/app"; git apply --include='packages/db/**' --include='packages/constants/**' --include='.github/scripts/check-database-writes.sh' "$here/../patches/InferenceX-app.patch")
  fi
fi
cp "$old/package.json" "$old/bun.lock" "$t/deps/"
cp "$old/read.ts" "$t/app/packages/db/"
cp "$old/gh" "$t/bin/gh";chmod +x "$t/bin/gh"
cd "$t/deps"
if [[ "${OFFLINE:-1}" == 1 ]];then bun install --offline --frozen-lockfile --ignore-scripts >/dev/null
else bun install --frozen-lockfile --ignore-scripts --registry https://registry.npmjs.org >/dev/null;fi
mkdir -p node_modules/@semianalysisai
ln -s "$t/app/packages/constants" node_modules/@semianalysisai/inferencex-constants
ln -s "$t/deps/node_modules" "$t/app/node_modules"
cd "$t"
port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
pw=$(python3 -c 'import secrets;print(secrets.token_hex(18))')
printf '%s\n' "$pw" > pw
initdb -D "$t/pg" -U replay -E UTF8 --locale=C --auth-local=trust --auth-host=scram-sha-256 --pwfile=pw >/dev/null
pg_ctl -D "$t/pg" -l "$t/pg.log" -o "-F -c timezone=Asia/Shanghai -h 127.0.0.1 -p $port -k $t" -w start >/dev/null
createdb -h "$t" -p "$port" -U replay seed
url="postgresql://replay:$pw@127.0.0.1:$port"
env -i PATH="$PATH" HOME="$t" DATABASE_WRITE_URL="$url/seed" bun --no-install "$t/app/packages/db/src/migrate.ts" --yes --no-ssl >migrate.log
cd "$start"
entry="$here/runner.py"
if [[ "${1:-}" = "--populated" ]]; then entry="$here/../checks/populated.py"; shift; fi
env -i PATH="$t/bin:$PATH" HOME="$t" TMPDIR="$t" TZ=UTC WORK="$t" LOCAL_URL="$url" PGHOST="$t" PGUSER=replay PGPORT="$port" VERSION="$version" python3 -B "$entry" "$@"
