#!/usr/bin/env bash
# HTTP GET only. Replay the frozen set of IDs, with fresh records written to a separate directory.
set -euo pipefail
cd "$(dirname "$0")"
source runtime.sh
original="$PWD"
t=$(mktemp -d /tmp/ixhistderive.XXXXXXXX)
echo "Working directory $t"
root=$(cd ../.. && pwd)
d="$t/project/cases/agentx-derived-history"
mkdir -p "$d"
ln -s "$root/InferenceX-app" "$t/project/InferenceX-app"
for tag in agentx-validity-history agentx-ingest-idempotence;do ln -s "$root/cases/$tag" "$t/project/cases/$tag";done
python3 -B sources/selection.py "$@" > "$t/selection.json"
cp -R population "$d/"
for k in sources receipts scan frontier;do mkdir -p "$d/$k";for f in "$k/"*.py "$k/"*.ts "$k/"*.sh;do [[ ! -e "$f" ]] || cp "$f" "$d/$k/";done;done
cp sources/new-run.json.gz "$d/sources/"
# The fixed census is used for the archive audit. A separate current census is provided for comparison.
python3 -B ../agentx-validity-history/population/census.py "$t/current-population"
cd "$d"
bash frontier/prepare.sh "$t/readapp"
python3 -B sources/members.py "$t/index.gz"
python3 -B sources/compact.py "$t/index.gz" sources/index.jsonl.gz
python3 -B sources/summaries.py
python3 -B sources/exact.py sources/exact.jsonl.gz
python3 -B sources/heads.py "$t/profiles" sources/heads.jsonl.gz
gzip -dc sources/heads.jsonl.gz | gzip -n > "$t/heads.gz";mv "$t/heads.gz" sources/heads.jsonl.gz
python3 -B sources/timeline.py "$t/timelines"
cp "$t/timelines/status.jsonl.gz" sources/timeline-status.jsonl.gz
python3 -B sources/stream.py "$t"
python3 -B sources/pack.py "$t" bind2
python3 -B sources/logs.py public sources/log-public.jsonl.gz
python3 -B sources/logs.py source sources/log-source.jsonl.gz
python3 -B sources/logmore.py
python3 -B sources/logcheck.py "$t"
python3 -B sources/crosslogs.py
python3 -B sources/unavailable.py
python3 -B receipts/collect.py receipts
python3 -B receipts/parse.py
python3 -B receipts/errors.py
python3 -B receipts/rollups.py
python3 -B receipts/integrity.py "$t"
python3 -B receipts/legacy.py "$t" --online
python3 -B sources/batch.py "$t" "$t/selection.json"
python3 -B sources/pack.py "$t"
python3 -B scan/mapping.py "$t"
python3 -B scan/audit.py
python3 -B frontier/capture.py
python3 -B frontier/project.py "$t"
echo "Read-only capture finished. See $d/results and $d/frontier"
