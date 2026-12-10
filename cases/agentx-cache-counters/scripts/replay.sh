#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
case_dir=$(cd "$here/.." && pwd)
root=$(cd "$case_dir/../.." && pwd)
out_dir=${1:-"$case_dir/evidence/lab"}
mkdir -p "$out_dir"
out_dir=$(cd "$out_dir" && pwd)
t=$(mktemp -d /tmp/ixcache.XXXXXXXX)
export PYTHONDONTWRITEBYTECODE=1
cached="$HOME/.cache/inferencex-replay/bun-1.4.4/bun"
if [[ -x "$cached" ]]; then export PATH="$(dirname "$cached"):$PATH"; fi
umask 077
cleanup(){
  if [[ -f "$t/pg/postmaster.pid" ]]; then pg_ctl -D "$t/pg" -m fast -w stop >/dev/null; fi
  rm -rf "$t"
}
trap cleanup EXIT
localcmd(){ env -i PATH="$PATH" HOME="$t" TZ=UTC LC_ALL=C "$@"; }
pin=8514965d7c1dcac54bc890a73543f50806058f4e
mkdir "$t/app" "$t/input"
git -C "$root/InferenceX-app" archive "$pin" | tar -xf - -C "$t/app"
(cd "$t/app"; env -i PATH="$PATH" HOME="$HOME" bun install --offline --frozen-lockfile --ignore-scripts >/dev/null)
python3 "$here/inputs.py" "$t/input" --out "$t/hashes.json"
cmp "$t/hashes.json" "$case_dir/evidence/hashes.json"
python3 "$here/missing_evidence.py" "$t/input"
python3 "$here/seed.py" >"$t/seed.sql"
cp "$here/upgrade.ts" "$t/app/packages/db/cache-upgrade.ts"
cp "$here/lab.ts" "$t/app/packages/db/cache-lab.ts"
cp "$here/capture.ts" "$t/app/packages/app/cache-case-capture.ts"
port=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
pass=$(python3 -c 'import secrets;print(secrets.token_hex(18))')
printf '%s\n' "$pass" >"$t/pw"
localcmd initdb -D "$t/pg" -U lab -E UTF8 --locale=C --auth-local=trust --auth-host=scram-sha-256 --pwfile="$t/pw" >/dev/null
localcmd pg_ctl -D "$t/pg" -l "$t/pg.log" -o "-F -h 127.0.0.1 -p $port -k $t" -w start >/dev/null
psq(){ localcmd psql -Xq -v ON_ERROR_STOP=1 -h "$t" -p "$port" -U lab "$@"; }
psq postgres -c "CREATE ROLE reader LOGIN PASSWORD '$pass';"
for mode in base fixed unknown; do
  db="cache_$mode"
  dest="$out_dir/$mode"
  mkdir -p "$dest"
  if [[ "$mode" == fixed ]]; then (cd "$t/app"; git apply --check "$case_dir/patches/InferenceX-app.patch"; git apply "$case_dir/patches/InferenceX-app.patch"); fi
  if [[ "$mode" == fixed ]]; then
    previous_write="postgresql://lab:$pass@127.0.0.1:$port/cache_base"
    previous_read="postgresql://reader:$pass@127.0.0.1:$port/cache_base"
    mkdir -p "$out_dir/upgrade"
    localcmd DATABASE_WRITE_URL="$previous_write" bun --no-install "$t/app/packages/db/src/migrate.ts" --yes --no-ssl >"$t/upgrade.log"
    localcmd DATABASE_WRITE_URL="$previous_write" DATABASE_SSL=false bun --no-install "$t/app/packages/db/cache-upgrade.ts" "$t" "$t/input" "$out_dir/upgrade" "$case_dir"
    (cd "$t/app/packages/app"; localcmd DATABASE_READONLY_URL="$previous_read" DATABASE_SSL=false bun --preload next/dist/server/node-environment-baseline --no-install cache-case-capture.ts base upgraded "$out_dir/upgrade")
  fi
  localcmd createdb -h "$t" -p "$port" -U lab "$db"
  write="postgresql://lab:$pass@127.0.0.1:$port/$db"
  read="postgresql://reader:$pass@127.0.0.1:$port/$db"
  localcmd DATABASE_WRITE_URL="$write" bun --no-install "$t/app/packages/db/src/migrate.ts" --yes --no-ssl >"$t/migration.log"
  psq "$db" -f "$t/seed.sql" >/dev/null
  psq "$db" -c "GRANT USAGE ON SCHEMA public TO reader; GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader;"
  echo "$mode: 29 published peers, four real bundles"
  localcmd DATABASE_WRITE_URL="$write" DATABASE_READONLY_URL="$read" DATABASE_SSL=false bun --no-install "$t/app/packages/db/cache-lab.ts" "$mode" "$t" "$t/input" "$dest" "$case_dir"
done
(cd "$t/app/packages/db"; localcmd bun test src/etl/trace-replay-ingest.test.ts src/etl/prompt-token-totals-warmup.test.ts src/etl/benchmark-ingest-upsert.test.ts src/lib/backfill-chart-series-row.test.ts src/lib/postgres-driver.test.ts >"$out_dir/tests.log" 2>&1)
(cd "$t/app"; localcmd bun run typecheck >"$out_dir/typecheck.log" 2>&1)
(cd "$t/app"; localcmd bun packages/skills/scripts/update-integrity.mjs --check >"$out_dir/api-integrity.log" 2>&1)
(cd "$t/app/packages/app"; localcmd bun test src/lib/api/api-route-catalog.test.ts src/app/api/v1/agentic-cache-keys.test.ts >"$out_dir/api-contract-tests.log" 2>&1)
python3 "$here/compare.py" "$out_dir"

