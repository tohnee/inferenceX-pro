"""Run the historical GCS restore CLI against seven original legacy pairs and their retries."""

import hashlib, json, pathlib, os, subprocess, shutil, sys

P = pathlib.Path
HERE = P(__file__).resolve().parent
OLD = HERE.parents[1] / "agentx-current-replay"
APP = P(sys.argv[1])
BIN = sys.argv[2]
OUT = P(sys.argv[3])
gcs = APP / "gcs"
from urllib.parse import urlsplit

assert (
    APP.is_absolute()
    and APP.parent.name.startswith("ixgcs-test.")
    and APP.parent.resolve() == P(os.environ["PGHOST"]).resolve()
)
assert (APP.parent / "pg/postmaster.pid").exists() and not gcs.exists()
uri = urlsplit(os.environ["DB_URL"])
assert uri.hostname == "127.0.0.1" and uri.port == int(os.environ["PGPORT"])
load = lambda f: json.loads(f.read_bytes())
cases = load(OLD / "pipeline/provenance.json")
inventory = {
    **load(OLD / "pipeline/inventory.json"),
    **load(OLD / "retry/inventory.json"),
}
fixture = APP / "frozen_runs"
fixture.mkdir()
url = os.environ["DB_URL"]
record = {}


def observe(name, retries=False):
    if gcs.exists():
        shutil.rmtree(gcs)
    arts_by_dir = {}
    for pt, case in cases.items():
        rid = str(case["run"])
        meta = inventory[rid]["metadata"]
        path = gcs / meta["created_at"][:10] / ("Run_Sweep_" + rid) / "artifacts"
        path.mkdir(parents=True, exist_ok=True)
        (fixture / (rid + ".json")).write_text(json.dumps(meta))
        for pair in case["candidates"]:
            if not retries and pair["raw"]["id"] != case["original_raw_id"]:
                continue
            for a in (pair["raw"], pair["aggregate"]):
                src = OLD / a["path"]
                assert hashlib.sha256(src.read_bytes()).hexdigest() == a["sha256"]
                (path / (a["name"] + "_" + str(a["id"]) + ".zip")).symlink_to(src)
                arts_by_dir.setdefault(path, []).append(
                    next(m for m in inventory[rid]["artifacts"] if m["id"] == a["id"])
                )
    for d, lst in arts_by_dir.items():
        (d / "artifacts_metadata.json").write_text(json.dumps(lst))
    subprocess.run(["createdb", "-T", "frontier_replay", name], check=True)
    ep = {
        **os.environ,
        "GITHUB_TOKEN": "offline",
        "DATABASE_WRITE_URL": url + "/" + name,
        "FIXTURE": str(fixture),
    }
    cmd = [
        BIN,
        "--no-install",
        "--preload",
        str(OLD / "pipeline/offline.ts"),
        "packages/db/src/ingest-gcs-backup.ts",
        "--yes",
        "--no-ssl",
    ]
    r = subprocess.run(
        cmd, env=ep, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=APP
    )
    if r.returncode:
        raise RuntimeError(r.stdout.decode()[-1000:])
    assert not (APP / "unexpected-fetch.txt").exists()
    # Stable metrics identify the actual measured row for each slot.
    events = [
        json.loads(s[s.find('{"event"') :])
        for s in r.stdout.decode().splitlines()
        if '{"event":"agentx_submission"' in s
    ]
    q = "SELECT json_build_object('run', w.github_run_id,'completed',b.metrics->'total_requests_completed','tput',b.metrics->'tput_per_gpu') FROM benchmark_results b JOIN workflow_runs w ON w.id=b.workflow_run_id ORDER BY w.github_run_id,b.id"
    rows = list(
        map(
            json.loads,
            subprocess.check_output(["psql", "-d", name, "-AtXc", q]).splitlines(),
        )
    )
    hits = {}
    for row in rows:
        matches = [
            (pt, p)
            for pt, case in cases.items()
            if case["run"] == row["run"]
            for p in case["candidates"]
            if p["completed"] == row["completed"] and p["tput_per_gpu"] == row["tput"]
        ]
        assert len(matches) == 1, (matches, row)
        pt, p = matches[0]
        hits[pt] = {
            "raw": p["raw"]["id"],
            "aggregate": p["aggregate"]["id"],
            "marker": p["submission_valid"],
            "completed": p["completed"],
            "tput": p["tput_per_gpu"],
        }
    record[name] = dict(rows=hits, events=sorted(events, key=lambda x: x["file"]))
    print(name, len(rows), flush=True)


observe("main_only")
assert len(record["main_only"]["rows"]) == 7 and all(
    p["marker"] is False for p in record["main_only"]["rows"].values()
)
subprocess.run(["git", "apply", str(HERE / "restore.patch")], cwd=APP, check=True)
observe("optional")
assert len(record["optional"]["rows"]) == 0
assert len(record["optional"]["events"]) == 7
observe("optional_retries", True)
assert set(record["optional_retries"]["rows"]) == {"439242", "440062", "445010"}
assert all(v["marker"] is True for v in record["optional_retries"]["rows"].values())
OUT.mkdir(exist_ok=True, parents=True)
(OUT / "outcomes.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
