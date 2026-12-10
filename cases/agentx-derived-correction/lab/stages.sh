#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B -c 'from lab.state import guard;guard()'
sql() { psql -XqAt -v ON_ERROR_STOP=1 "$@"; }
observe() {
  python3 -B lab/state.py capture "$1"
  bash app/capture.sh "$WORK/readapp" "$OUTPUT/app" "$1"
}
phase() { sql -c "update ixwatch.phase set name='$1'"; }
repair() { python3 -B correction/run.py "$@"; }
prepare() {
  python3 -B app/seed.py --sql | sql > /dev/null
  sql -f lab/watch.sql
  repair init > "$OUTPUT/init.json"
  python3 -B lab/ingest.py pristine
  observe pristine
  phase before
  python3 -B lab/ingest.py before
  observe before
}
finish() {
  phase dry-run
  python3 -B identity/db.py > "$OUTPUT/identity.json"
  repair dry-run >/dev/null
  python3 -B lab/plan.py "$OUTPUT/plan.json" > "$OUTPUT/dry-run.csv"
  observe dry-run
  createdb -T derived_lab derived_controls
  phase after
  repair apply > "$OUTPUT/apply.json"
  observe after
  phase repeat
  repair apply > "$OUTPUT/repeat.json"
  observe repeat
  phase reingest
  python3 -B lab/ingest.py reingest
  observe reingest
  phase rollback
  repair rollback > "$OUTPUT/rollback.json"
  observe rollback
  phase rollback-repeat
  repair rollback > "$OUTPUT/rollback-repeat.json"
  observe rollback-repeat
  repair journal > "$OUTPUT/journal.json"
  sql -c 'select json_agg(e order by seq) from ixwatch.events e' | python3 -m json.tool > "$OUTPUT/events.json"
  python3 -B lab/state.py check "$OUTPUT" --write
  python3 -B lab/check.py "$OUTPUT" --write
}
controls() {
  PGDATABASE=derived_controls python3 -B correction/run.py controls > "$OUTPUT/controls.json"
}
case "${1:-all}" in
  prepare) prepare ;;
  finish) finish ;;
  controls) controls ;;
  all) prepare; finish; controls ;;
  *) exit 2 ;;
esac
