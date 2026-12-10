"""Read the two public ingest workflows' dispatch titles, inspect explicit AgentX job inputs."""

import argparse
import concurrent.futures
import io
import re
import zipfile
from collections import Counter
from pathlib import Path

from collect import APP, SINCE, SOURCE_IDS, UNTIL, get, gh, save, slim


def scan(path):
    m = {}
    for workflow in (306320337, 248194720):
        arr = []
        for page in range(1, 11):
            data = get(
                f"actions/workflows/{workflow}/runs?created={SINCE}..{UNTIL}&event=repository_dispatch&per_page=100&page={page}"
            )
            arr.extend(slim(r) for r in data["workflow_runs"])
            if len(arr) == data["total_count"]:
                break
        assert len(arr) == data["total_count"]
        print(workflow, len(arr), Counter(a["display_title"] for a in arr), flush=True)
        m[str(workflow)] = arr
    save(path / "dispatches.json.gz", m)
    relevant = [
        r
        for rows in m.values()
        for r in rows
        if "agentic" in r["display_title"].lower()
    ]

    def fetch(r):
        run = r["id"]
        status, raw = gh(APP + f"actions/runs/{run}/logs")
        source = set()
        target = set()
        found = set()
        if status == 200:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for name in z.namelist():
                    if "/" in name or not name.endswith(".txt"):
                        continue
                    b = z.read(name).decode("utf8", "replace")
                    source.update(re.findall(r"SOURCE_RUN_ID: (\d+)\s", b))
                    target.update(
                        re.findall(
                            r"(?:Selected ingest target:|INGEST_DATABASE_TARGET:|REQUESTED_DATABASE_TARGET:) (production|staging)\s",
                            b,
                        )
                    )
                    found.update(src for src in SOURCE_IDS if src in b)
        return dict(
            id=run,
            status=status,
            inputs=sorted(source),
            targets=sorted(target),
            match=sorted(found),
        )

    # Oldest and newest are in separate workflows. Interleave by date, keep the oldest available as well as HTTP failures.
    outcome = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for row in ex.map(fetch, sorted(relevant, key=lambda r: r["created_at"])):
            outcome.append(row)
            if len(outcome) % 25 == 0 or row["match"]:
                save(path / "dispatch-inputs.json.gz", outcome)
                print(len(outcome), "of", len(relevant), row["match"], flush=True)
    save(path / "dispatch-inputs.json.gz", outcome)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    scan(p.parse_args().out)
