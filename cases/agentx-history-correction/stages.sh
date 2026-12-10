#!/usr/bin/env bash
# Run only inside lab.sh. The evidence captures each committed state on the same database.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
python3 -B -c 'from inspection.state import guard;guard()'
if [[ "${1:-}" != --seeded ]];then python3 -B seed/prepare.py;fi
run(){ python3 -B correction/run.py "$1" >"$OUTPUT/${2:-$1}.json"; }
capture(){
  python3 -B inspection/state.py capture "$1"
  if [[ "$1" == controls ]];then return;fi
  bash api/capture.sh "$WORK/app" "$OUTPUT/api" "$1"
  case "$1" in
    before|after|idempotent|rollback) python3 -B seed/trace.py "$1";;
  esac
}
run init
capture before
run dry-run
capture dry-run
run controls
capture controls
run apply
capture after
run apply apply-repeat
capture idempotent
run journal journal-after
python3 -B inspection/backup.py export
run rollback
capture rollback
run rollback rollback-repeat
capture rollback-idempotent
run journal
python3 -B inspection/state.py check "$OUTPUT" --write
python3 -B inspection/race.py
run journal journal-concurrency
python3 -B inspection/public.py record "$OUTPUT"
python3 -B api/check.py "$OUTPUT/api" --write

python3 -B inspection/index.py "$OUTPUT" --write
