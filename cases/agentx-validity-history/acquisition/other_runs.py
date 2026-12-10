"""Check reported external source URLs, or test an unknown positive run against the primary public repo."""

import json, datetime, concurrent.futures, sys
from pathlib import Path
import github

D = Path(__file__).resolve().parent
auth = github.headers()
rows = [
    x
    for x in github.rows(D.parent / "population/runs.jsonl")
    if x["source_repo"] != "SemiAnalysisAI/InferenceX" and x["github_run_id"] > 0
]


def inspect(row):
    repo = row["source_repo"] or "SemiAnalysisAI/InferenceX"
    path = f"https://api.github.com/repos/{repo}/actions/runs/{row['github_run_id']}/artifacts"
    r = github.client.get(path, headers=auth)
    assert r.status_code in (200, 404), r.status_code
    return {
        **row,
        "url": path,
        "observed_utc": github.utc(),
        "http": r.status_code,
        "total_count": r.json().get("total_count"),
    }


with concurrent.futures.ThreadPoolExecutor(4) as ex:
    data = list(ex.map(inspect, rows))
print(json.dumps(data, indent=2))
