#!/usr/bin/env bash
# Recollect into a fresh directory. Live APIs may change.
set -euo pipefail
cd "$(dirname "$0")"
out=$(mktemp -d)
echo "Output directory: $out"
export PYTHONDONTWRITEBYTECODE=1
for d in acquisition backup matching population;do mkdir -p "$out/$d";cp "$d"/*.py "$out/$d/";done
cp population/models.txt "$out/population/"
cd "$out"
python3 population/census.py population
python3 backup/list_gcs.py --end "${END_DATE:-2026-12-05}"
python3 backup/catalog.py backup/catalog
python3 backup/downloader.py
python3 acquisition/github.py catalog
python3 acquisition/plan_missing.py > acquisition/needed.txt
touch acquisition/summaries.jsonl.gz
python3 acquisition/github.py fetch --ids acquisition/needed.txt
python3 acquisition/other_runs.py > acquisition/other-runs.json
python3 acquisition/check.py > acquisition/check.json
python3 matching/counterexamples.py --download
python3 matching/match.py
echo "Results: $out/matching/counts.json"
