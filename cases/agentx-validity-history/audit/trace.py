"""Trace all matched coverage failures. Cached inputs, read-only GitHub/GCS. --online to fill cache."""

import re, json, gzip, sys, subprocess, datetime as dt, base64, hashlib, io, zipfile, urllib.parse, concurrent.futures as cf, threading
from pathlib import Path
import os

O = Path(os.environ.get("AUDIT_OUT", Path(__file__).resolve().parent))
D = Path(__file__).resolve().parent
ROOT = D.parent
CACHE = D / "inputs"
CACHE.mkdir(exist_ok=True)
ON = "--online" in sys.argv
REPO = "repos/SemiAnalysisAI/InferenceX"
APP = REPO + "-app"
G = "https://storage.googleapis.com"
bucket = "inferencemax-gha-backup"
if ON:
    import httpx

    client = httpx.Client(timeout=60)


def dumps(x):
    return (json.dumps(x, ensure_ascii=False, indent=2) + "\n").encode()


def subset(x, keys):
    return {k: x[k] for k in keys.split() if k in x}


runkeys = "id path run_attempt conclusion status event head_sha created_at updated_at html_url"


def gh(url):
    f = CACHE / ("gh-" + hashlib.sha256(url.encode()).hexdigest()[:18] + ".json.gz")
    if f.exists():
        v = json.loads(gzip.decompress(f.read_bytes()))
        assert v["path"] == url
        return v["data"]
    assert ON, url
    p = subprocess.run(["gh", "api", url], capture_output=True)
    if p.returncode:
        m = re.search(r"HTTP (404|410)", p.stderr.decode())
        if not m:
            raise RuntimeError(p.stderr)
        value = {"http": int(m[1])}
    elif url.endswith("/logs"):
        value = {
            "http": 200,
            "lines": [
                l
                for l in p.stdout.decode(errors="replace").splitlines()
                if re.search(
                    r"Selected ingest target:|Source run:|Merge run:|\[\d+\].*conc=", l
                )
            ],
        }
    else:
        value = json.loads(p.stdout)
    f.write_bytes(gzip.compress(dumps({"path": url, "data": value})))
    return value


def get(url, params=None):
    for _ in range(4):
        r = client.get(url, params=params)
        if r.status_code == 200:
            return r
    r.raise_for_status()


def logs(run):
    rid = run["id"]
    f = CACHE / (str(rid) + "-logs.json")
    if not f.exists():
        assert ON
        listing = get(
            G + "/storage/v1/b/" + bucket + "/o",
            dict(
                prefix=run["created_at"][:10] + "/",
                matchGlob="**/*_" + str(rid) + "/logs_attempt_*.zip",
                fields="items(name,generation,md5Hash,size),nextPageToken",
            ),
        ).json()
        assert not listing.get("nextPageToken")
        f.write_bytes(dumps(listing))
    for obj in json.loads(f.read_bytes()).get("items", []):
        name = obj["name"]
        url = (
            G
            + "/"
            + bucket
            + "/"
            + urllib.parse.quote(name)
            + "?generation="
            + obj["generation"]
        )
        path = CACHE / (str(rid) + "-" + name.split("/")[-1])
        if not path.exists():
            assert ON
            path.write_bytes(get(url).content)
        body = path.read_bytes()
        assert (
            len(body) == int(obj["size"])
            and base64.b64encode(hashlib.md5(body).digest()).decode() == obj["md5Hash"]
        )
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            for m in z.namelist():
                if "/" in m or not m.endswith(".txt"):
                    continue
                text = re.sub(r"\x1b\[[0-9;]*m", "", z.read(m).decode(errors="replace"))
                yield (
                    dict(
                        attempt=int(re.search(r"attempt_(\d+)", name)[1]),
                        archive=path.name,
                        url=url,
                        member=m,
                    ),
                    text,
                )


def excerpt(txt, pat):
    return [
        dict(n=i, text=l[:600])
        for i, l in enumerate(txt.splitlines(), 1)
        if re.search(pat, l)
    ]


def stamp(t):
    return dt.datetime.fromisoformat(t.replace("Z", "+00:00"))


def trace(pair):
    rid, rows = pair
    out = {
        "source": subset(gh(f"{REPO}/actions/runs/{rid}"), runkeys),
        "points": {},
        "production_dispatches": [],
    }
    prs = set()
    for obj, txt in logs(out["source"]):
        for row in rows:
            raw = row["artifact_id"]
            if not re.search(r"Artifact ID " + str(raw) + r"\b", txt):
                continue
            rev = re.search(
                r"Uses: .*?benchmark-tmpl.yml@refs/pull/(\d+)/merge \(([0-9a-f]{40})\)",
                txt,
            )
            if rev:
                prs.add(int(rev[1]))
            tm = re.search(
                "HEAD is now at "
                + rev[2][:7]
                + r"[0-9a-f]* Merge ([0-9a-f]{40}) into ([0-9a-f]{40})",
                txt,
            )
            harness = re.search(
                "Submodule path 'utils/aiperf': checked out '([0-9a-f]{40})'", txt
            )
            name = re.search(r"Complete job name: (.*)", txt)[1].strip()
            joblist = gh(
                f"{REPO}/actions/runs/{rid}/attempts/{obj['attempt']}/jobs?per_page=100"
            )["jobs"]
            job = [
                subset(j, "name id conclusion html_url")
                for j in joblist
                if j["name"].strip() == name
            ]
            assert len(job) == 1, (name, job)
            fields = excerpt(
                txt,
                r"Submodule path .*utils/aiperf.*checked out|HEAD is now at .* Merge |Uses: .*benchmark-tmpl|Profiling metric coverage below the required|ProfileMetricCoverageError|agentic trace replay exited|srun: error: .*Exited with exit code|\+ scancel |\+ ls gpucore|Validated aiperf request error rate|##\[error\]Process completed|Artifact (bmk_)?agentic_.*?Artifact ID |aiperf==.*from file:",
            )
            out["points"][row["id"]] = {
                **obj,
                "job": job[0],
                "harness": harness[1],
                "head": tm[1],
                "base": tm[2],
                "artifact_id": raw,
                "tested_sha": rev[2] if rev else None,
                "lines": fields,
            }
    if not prs:
        prs = {
            x["number"] for x in gh(f"{REPO}/commits/{out['source']['head_sha']}/pulls")
        }
    for pr in sorted(prs):
        info = subset(
            gh(f"{REPO}/pulls/{pr}"), "number merged_at merge_commit_sha html_url"
        )
        out["pr"] = info
        candidates = gh(
            f"{REPO}/actions/runs?head_sha={info['merge_commit_sha']}&event=push&per_page=100"
        )["workflow_runs"]
        for run in candidates:
            if not run["path"].endswith(("run-sweep.yml", "merge-ingest.yml")):
                continue
            for obj, txt in logs(run):
                match = re.search(
                    r'(?m)^(\d{4}-\S+).*?"source-run-id": "' + str(rid) + r'"', txt
                )
                if (
                    not match
                    or '"database-target": "production"' not in txt
                    or "agentic" not in obj["member"]
                ):
                    continue
                tr = {
                    **obj,
                    "merge": subset(run, runkeys),
                    "lines": excerpt(
                        txt,
                        r'"(database-target|source-run-id|source-run-attempt|merge-run-id)"|event-type:',
                    ),
                    "app_candidates": [],
                }
                when = stamp(match[1])
                window = "..".join(
                    (when + dt.timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")
                    for s in (-1, 60)
                )
                app = gh(
                    f"{APP}/actions/runs?created={window}&event=repository_dispatch&per_page=100"
                )
                assert len(app["workflow_runs"]) == app["total_count"]
                for a in app["workflow_runs"]:
                    if not a["path"].endswith("/ingest-agentic-results.yml"):
                        continue
                    a = subset(a, runkeys)
                    a["gcs_job_logs"] = sum(1 for _ in logs(a))
                    a["jobs"] = []
                    a["artifact_count"] = gh(f"{APP}/actions/runs/{a['id']}/artifacts")[
                        "total_count"
                    ]
                    for j in gh(f"{APP}/actions/runs/{a['id']}/jobs")["jobs"]:
                        a["jobs"].append(
                            {
                                **subset(j, "id name conclusion html_url"),
                                "log": gh(f"{APP}/actions/jobs/{j['id']}/logs"),
                            }
                        )
                    tr["app_candidates"].append(a)
                out["production_dispatches"].append(tr)
    print(
        rid,
        "points",
        list(out["points"]),
        "PR",
        prs,
        "dispatches",
        len(out["production_dispatches"]),
        flush=True,
    )
    return out


def main():
    groups = {}
    for l in gzip.open(ROOT / "matching/false.jsonl.gz"):
        r = json.loads(l)
        if "insufficient_profile_metric_coverage" in r["submission_invalid_reasons"]:
            groups.setdefault(r["github_run_id"], []).append(r)
    with cf.ThreadPoolExecutor(4) as pool:
        res = list(pool.map(trace, sorted(groups.items())))
    (O / "trace.json").write_bytes(dumps(res))


if __name__ == "__main__":
    main()
