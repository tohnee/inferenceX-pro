#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
result=${1:-$here/transaction.json}
deps=${2:-}
source "$here/../runtime.sh"
umask 077
t=$(mktemp -d /tmp/ixhistderive.XXXXXXXX)
function cleanup {
  if [[ -e "$t/pg/postmaster.pid" ]]; then pg_ctl -D "$t/pg" -m fast -w stop >/dev/null; fi
  rm -rf "$t"
}
trap cleanup EXIT
mkdir "$t/historical" "$t/input"
commit=3ea11c8a407b093a84cd82f403322e7e9cd87812
git -C "$root/InferenceX-app" archive "$commit" packages/db packages/constants |tar -xf - -C "$t/historical"
if [[ -z "$deps" ]]; then bash "$here/../frontier/prepare.sh" "$t/readapp"; deps="$t/readapp"; fi
db="$t/historical/packages/db"
mkdir "$t/deps"; cp "$root"/cases/agentx-mixed-provenance/history/lock/445010/{package.json,bun.lock} "$t/deps/"; (cd "$t/deps"; bun install --offline --frozen-lockfile --ignore-scripts >/dev/null); ln -s "$t/deps/node_modules" "$t/historical/node_modules"
mkdir -p "$db/node_modules/@semianalysisai"
ln -s "$t/historical/packages/constants" "$db/node_modules/@semianalysisai/inferencex-constants"
cp "$here/transaction.ts" "$db/witness.ts"
cp "$here"/inputs/*json "$here"/inputs/*csv "$t/input/"
for f in "$here"/inputs/*.gz; do gzip -dc "$f" >"$t/input/$(basename "$f" .gz)"; done
localcmd(){ env -i PATH="$PATH" HOME="$t" TZ=UTC LC_ALL=C "$@"; }
port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
pw=$(python3 -c 'import secrets;print(secrets.token_hex(18))')
printf '%s\n' "$pw" > "$t/pw"
localcmd initdb -D "$t/pg" -U replay -E UTF8 --locale=C --auth-local=trust --auth-host=scram-sha-256 --pwfile="$t/pw" >/dev/null
localcmd pg_ctl -D "$t/pg" -l "$t/pg.log" -o "-F -h 127.0.0.1 -p $port -k $t" -w start >/dev/null || { cat "$t/pg.log"; exit 1; }
localcmd createdb -h "$t" -p "$port" -U replay history_witness
url="postgresql://replay:$pw@127.0.0.1:$port/history_witness"
localcmd DATABASE_WRITE_URL="$url" bun --no-install "$db/src/migrate.ts" --yes --no-ssl >"$t/migrate.log"
localcmd DATABASE_WRITE_URL="$url" bun --no-install "$db/witness.ts" "$t" "$result"
