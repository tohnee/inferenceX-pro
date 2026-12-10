#!/usr/bin/env bash
set -euo pipefail
d="$(cd "$(dirname "$0")" && pwd)"
if [[ -z "${1:-}" ]];then
  t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
else
  t="$1";[[ ! -e "$t" ]] || { echo 'supply an unused directory' >&2;exit 1; }
  mkdir -p "$t"
fi
python3 -B "$d/replay.py" --out "$t/results" --orders native --workers 4
python3 -B "$d/replay.py" --out "$t/results" --points 439242 --orders replacement-first
python3 -B "$d/replay.py" --out "$t/controls" --focused --orders original-first,original-no-bulk,replacement-first
python3 -B "$d/check.py" "$t" --write
