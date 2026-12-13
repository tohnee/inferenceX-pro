#!/usr/bin/env bash
# Run from the full release. This script never calls a deployed database or ingestion job.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
unset DATABASE_URL POSTGRES_URL DATABASE_URL_UNPOOLED PGHOST PGSERVICE PGDATABASE PGUSER PGPASSWORD
work=$(mktemp -d /tmp/ix-check-XXXXXXXX)
trap 'rm -rf "$work"' EXIT
py=${INFX_PYTHON:-python3}
test -f cases/agentx-cache-counters/inputs/445708-raw.zip || {
  echo "Extract the full release with the pinned artifacts first." >&2
  exit 2
}
python3 publication/verify.py
(cd cases/agentx-validity-history/matching && python3 -m unittest test_match.py)
python3 cases/agentx-derived-history/scan/test_counters.py
bash cases/agentx-validity-history/verify.sh
bash cases/agentx-derived-history/verify.sh --light
python3 cases/agentx-ingest-idempotence/oracle/recompute.py --check
"$py" publication/check-agentx.py
"$py" "$here/regression.py" --out "$work/results.json"
python3 - "$here/results.json" "$work/results.json" <<'PY'
import json,sys
def read(file):
    with open(file) as stream:
        obj=json.load(stream)
    print("PostgreSQL",obj.pop("postgres"))
    return obj
if read(sys.argv[1])!=read(sys.argv[2]):
    raise SystemExit("Regression output differs. Run regression.py separately to compare.")
print("All local database and projection checks passed")
PY
python3 "$here/browser.py"
if [[ "${1:-}" == --suites ]]; then
  test -d InferenceX/.git || {
    echo "Production-side tests read the official HEAD. Run publication/restore-git.py first." >&2
    exit 2
  }
  (cd InferenceX/inferencex-e2e && "$py" -m pytest -q infx/tests/results infx/tests/bench -m 'not slow and not integration')
  (cd InferenceX-app/packages/db && bun ../../node_modules/typescript/bin/tsc --noEmit && bun run test:unit)
  (cd InferenceX-app/packages/app && bun ../../node_modules/typescript/bin/tsc --noEmit --incremental false && bun run test:unit)
  (cd InferenceX-app/packages/skills && node --test test/*.test.mjs)
  (cd agentx-harness && env -u NO_COLOR TERM=xterm-256color PYTHONPATH="$PWD/src" HF_ENDPOINT=http://127.0.0.1:1 \
     "${HARNESS_PYTHON:-python3}" -B -c 'import sys,pytest;sys.path.append("tests");sys.exit(pytest.main(sys.argv[1:]))' -q --tb=short tests/unit)
fi
