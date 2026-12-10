"""Read-only public GitHub metadata and job evidence. No workflow dispatches."""

import argparse
import concurrent.futures
import datetime
import gzip
import hashlib
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
APP = "repos/SemiAnalysisAI/InferenceX-app/"
SINCE = "2026-08-08"
UNTIL = "2026-12-06"
TARGETS = ["439242", "440062", "445010"]
SOURCE_IDS = ["31141585420", "31765309673", "38451594384"]
MERGE_IDS = ["31232842323", "32208849279", "38788276037"]
APP_IDS = ["31232878647", "32208902847", "38788334369"]
JOBS = ["93040000897", "95937462264", "116606047684"]
WORKFLOWS = {
    "agentic": 306320337,
    "ingest": 248194720,
    "backfill-logs": 380007742,
    "recompute": 348517519,
    "sync-run": 400113565,
    "promote": 412865144,
}
FIELDS = "id run_attempt created_at updated_at event path head_sha head_branch name display_title status conclusion html_url".split()


def utc():
    return datetime.datetime.now(datetime.UTC).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def slim(r):
    return {k: r[k] for k in FIELDS if k in r}


def gh(path):
    # Use public GET endpoints exclusively; prevent reaching a different host via environment.
    arg = ["gh", "api", "--hostname", "github.com", "--method", "GET", path]
    r = subprocess.run(arg, capture_output=True, timeout=65)
    if r.returncode:
        status = re.search(rb"HTTP (\d{3})", r.stderr)
        return int(status[1]) if status else 0, b""
    return 200, r.stdout


def get(path):
    status, data = gh(APP + path)
    if status != 200:
        raise ValueError(f"{path} status {status}")
    return json.loads(data)


def save(path, obj):
    buf = json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False).encode() + b"\n"
    path.write_bytes(gzip.compress(buf, mtime=0) if path.suffix == ".gz" else buf)


def pool(fn, tasks, n=4):
    with concurrent.futures.ThreadPoolExecutor(max_workers=n) as ex:
        return list(ex.map(fn, tasks))


def runs(pair):
    key, workflow = pair
    path = f"actions/workflows/{workflow}/runs?created={SINCE}..{UNTIL}&per_page=100&exclude_pull_requests=true"
    if key in ("agentic", "ingest"):
        path += "&event=workflow_dispatch"
    result = []
    for page in range(1, 11):
        status, data = gh(APP + path + f"&page={page}")
        if status != 200:
            return key, dict(path=APP + path, status=status)
        obj = json.loads(data)
        total = obj["total_count"]
        result.extend(slim(r) for r in obj["workflow_runs"])
        if len(result) >= total:
            break
    assert len(result) == total and len(set(r["id"] for r in result)) == total, (
        key,
        len(result),
        total,
    )
    return key, dict(path=APP + path, status=status, total=total, runs=result)


def first_ingest(p):
    id, src, merge, run, job = p
    r = get(f"actions/runs/{run}")
    j = get(f"actions/jobs/{job}")
    status, raw = gh(APP + f"actions/jobs/{job}/logs")
    runstatus, _ = gh(APP + f"actions/runs/{run}/logs")
    artifacts = get(f"actions/runs/{run}/artifacts")
    return id, dict(
        source_run_id=src,
        merge_run_id=merge,
        run=slim(r),
        job={
            **slim(j),
            "started_at": j["started_at"],
            "completed_at": j["completed_at"],
            "steps": j.get("steps"),
        },
        job_log_http=status,
        run_log_http=runstatus,
        job_log_sha256=sha(raw) if raw else None,
        artifact_count=artifacts["total_count"],
        artifacts=[
            {
                k: a.get(k)
                for k in ("id", "name", "digest", "expired", "created_at", "expires_at")
            }
            for a in artifacts["artifacts"]
        ],
    )


def census(d):
    d.mkdir(parents=True, exist_ok=True)
    print("First production ingests", flush=True)
    apps = dict(pool(first_ingest, zip(TARGETS, SOURCE_IDS, MERGE_IDS, APP_IDS, JOBS)))
    save(d / "initial.json", dict(fetched_utc=utc(), apps=apps))
    print("Later workflows", flush=True)
    lists = dict(pool(runs, WORKFLOWS.items()))
    save(
        d / "census.json.gz",
        dict(fetched_utc=utc(), since=SINCE, until=UNTIL, workflows=lists),
    )
    for key, g in lists.items():
        print(key, g.get("total"), g["status"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    census(p.parse_args().out)
