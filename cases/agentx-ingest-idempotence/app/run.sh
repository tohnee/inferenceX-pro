#!/usr/bin/env bash
# Recreate the exact committed database of each round before loading neighbors.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
dumps="$(cd "${1:?supply a dump root}" && pwd)"
mkdir -p "${2:?supply an output dir}"
out="$(cd "$2" && pwd)"
version="${3:-all}"
case "$version" in before|after|all) ;; *) exit 2;; esac
cached="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cached/bun" ]];then export PATH="$cached:$PATH";fi
[[ "$(bun --version)" == 1.4.4 ]] || { echo 'Bun 1.4.4 required' >&2;exit 1; }
pin=3aa13aded9b8636c8c1ef3594f8a75303415ee7f
t=$(mktemp -d /tmp/ixidemapi.XXXXXXXX)
local_cmd() { env -i LC_ALL=C HOME="$t/home" PATH="$PATH" "$@"; }
cleanup() {
 if [[ -f "$t/pg/postmaster.pid" ]];then local_cmd pg_ctl -D "$t/pg" -m fast -w stop >/dev/null || return; fi
 rm -rf "$t"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir "$t/app" "$t/home"
git -C "$root/InferenceX-app" archive "$pin" | tar -x -C "$t/app"
(cd "$t/app"; env -i HOME="$HOME" PATH="$PATH" bun install --offline --frozen-lockfile --ignore-scripts >"$t/install.log")
cp "$here/capture.ts" "$t/app/packages/app/capture.ts"
pw=$(python3 -c 'import secrets;print(secrets.token_hex(20))')
port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
printf '%s\n' "$pw" >"$t/pw"
local_cmd initdb -D "$t/pg" -U replay -E UTF8 --locale=C --auth-local=trust --auth-host=scram-sha-256 --pwfile="$t/pw" >"$t/init.log"
local_cmd pg_ctl -D "$t/pg" -l "$t/pg.log" -o "-F -h 127.0.0.1 -p $port -k $t -c timezone=UTC" -w start >/dev/null
local_cmd psql -h "$t" -p "$port" -U replay -d postgres -Xq -v ON_ERROR_STOP=1 <<SQL
create role lab_reader login password '$pw';
alter role lab_reader set default_transaction_read_only = on;
SQL
env -i PATH="$PATH" HOME="$t/home" TMPDIR="$t/" WORK="$t" TZ=UTC PGHOST="$t" PGPORT="$port" PGUSER=replay \
  READ_URL="postgresql://lab_reader:$pw@127.0.0.1:$port" python3 -B "$here/restore.py" "$dumps" "$out" "$version"
