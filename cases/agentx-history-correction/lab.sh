#!/usr/bin/env bash
# Create one private, disposable cluster. Child commands never inherit a DB connection.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
cached="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cached/bun" ]];then export PATH="$cached:$PATH";fi
[[ "$(bun --version)" == 1.4.4 ]] || { echo 'Bun 1.4.4 required' >&2;exit 1; }
case "${1:-}" in
 --shell) mode=shell;;
 --out) mode=run; dst="${2:?supply a fresh output path}"; [[ ! -e "$dst" ]] || { echo 'Output path must be new' >&2;exit 1; }; mkdir -p "$(dirname "$dst")"; dst="$(cd "$(dirname "$dst")" && pwd)/$(basename "$dst")";;
 *) echo 'usage: bash lab.sh --out NEW_DIRECTORY | --shell' >&2;exit 2;;
esac
pin=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
t=$(mktemp -d /tmp/ixhist.XXXXXXXX)
local_cmd() { env -i LC_ALL=C HOME="$t/home" PATH="$PATH" "$@"; }
cleanup() {
 if [[ -f "$t/pg/postmaster.pid" ]];then local_cmd pg_ctl -D "$t/pg" -m fast -w stop >/dev/null || return; fi
 rm -rf "$t"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir "$t/app" "$t/base" "$t/home" "$t/output" "$t/bin"
python3 -B "$here/../agentx-validity-fix/patches/verify.py"
git -C "$root/InferenceX-app" archive "$pin" | tar -x -C "$t/app"
git -C "$root/InferenceX-app" archive "$pin" packages/db packages/constants | tar -x -C "$t/base"
(cd "$t/app"; git apply "$here/../agentx-validity-fix/patches/InferenceX-app.patch"
 env -i HOME="$HOME" PATH="$PATH" bun install --offline --frozen-lockfile --ignore-scripts >"$t/install.log")
for dir in . packages/db packages/constants; do
 if [[ -d "$t/app/$dir/node_modules" ]];then ln -s "$t/app/$dir/node_modules" "$t/base/$dir/node_modules";fi
done
cp "$here/../agentx-current-replay/pipeline/gh" "$t/bin/gh"
chmod +x "$t/bin/gh"
pw=$(python3 -c 'import secrets;print(secrets.token_hex(20))')
port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
token=$(python3 -c 'import secrets;print(secrets.token_hex(24))')
printf '%s\n' "$pw" >"$t/pw"; printf '%s' "$token" >"$t/run-token"
local_cmd initdb -D "$t/pg" -U replay -E UTF8 --locale=C --auth-local=trust --auth-host=scram-sha-256 --pwfile="$t/pw" >"$t/init.log"
local_cmd pg_ctl -D "$t/pg" -l "$t/pg.log" -o "-h 127.0.0.1 -p $port -k $t -c timezone=UTC" -w start >/dev/null
local_cmd createdb -h "$t" -p "$port" -U replay history_lab
url="postgresql://replay:$pw@127.0.0.1:$port"
endpoint="$url/history_lab"
lab() { env -i PATH="$t/bin:$PATH" HOME="$t/home" TMPDIR="$t/" TZ=UTC PYTHONDONTWRITEBYTECODE=1 \
  CASE_DIR="$here" OUTPUT="$t/output" WORK="$t" PGHOST="$t" PGPORT="$port" PGUSER=replay PGDATABASE=history_lab \
  LOCAL_URL="$url" DATABASE_WRITE_URL="$endpoint" DATABASE_READONLY_URL="postgresql://lab_reader:$pw@127.0.0.1:$port/history_lab" DATABASE_SSL=false "$@"; }
cd "$here"
lab bun --no-install "$t/app/packages/db/src/migrate.ts" --yes --no-ssl >"$t/migrate.log"
lab psql -Xq -v ON_ERROR_STOP=1 <<< "create schema lab; create table lab.guard(token text not null); insert into lab.guard values ('$token');"
lab psql -Xq -v ON_ERROR_STOP=1 <<SQL
create role lab_reader login password '$pw';
alter role lab_reader set default_transaction_read_only = on;
grant usage on schema public to lab_reader;
grant select on all tables in schema public to lab_reader;
SQL
if [[ $mode == shell ]];then
 echo "Ready in $t. Exit shell to dispose of database."
 lab bash --noprofile --norc
else
 lab bash stages.sh
 mkdir "$dst"
 cp -R "$t/output/." "$dst/"
 echo "Evidence in $dst"
fi
