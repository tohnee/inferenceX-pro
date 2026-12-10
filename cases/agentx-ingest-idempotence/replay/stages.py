"""Run the frozen CI adapter in a disposable DB, observing every benchmark row write."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import threading
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "agentx-mixed-provenance"
spec = importlib.util.spec_from_file_location("ci_adapter", OLD / "current/replay.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)
OBSERVE = (OLD / "history/observe.sql").read_text().replace(",240)", ",16384)")
TRIGGER = OBSERVE[OBSERVE.index("CREATE TRIGGER"):]

CREATE_LOCK = threading.Lock()
CASES = {
    "repeat": ["B", "B", "B"],
    "missing-trace": ["B", "clear-trace", "B", "B"],
    "missing-log": ["B", "clear-log", "B", "B"],
    "missing-both": ["B", "clear-both", "B", "B"],
    "cross-source": ["B", "A-metrics", "A"],
    "upgrade-drift": ["previous", "previous", "B"],
}
CLEAR = {"clear-trace": "trace_replay_id = NULL", "clear-log": "server_log_id = NULL",
         "clear-both": "trace_replay_id = NULL, server_log_id = NULL"}


def snapshot(db):
    return ci.j(db, """SELECT json_build_object(
        'row', to_jsonb(br), 'config', to_jsonb(c), 'workflow', to_jsonb(w),
        'stamp', ixobs.stamp(br), 'xmin', br.xmin::text,
        'counts', json_build_object(
            'benchmark_results',(SELECT count(*) FROM benchmark_results),
            'traces',(SELECT count(*) FROM agentic_trace_replay),
            'server_logs',(SELECT count(*) FROM server_logs)))
        FROM benchmark_results br JOIN configs c ON c.id = br.config_id
        JOIN workflow_runs w ON w.id = br.workflow_run_id""")


def dump_stage(db, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    ci.query(db, "DROP TRIGGER ixobs_capture ON benchmark_results")
    try:
        subprocess.run(["pg_dump", "-Fc", "--no-owner", "--no-acl", "--exclude-schema=ixobs",
                        "-f", str(path), db], check=True)
    finally:
        ci.query(db, TRIGGER)


def trial(point, scenario, dumps):
    catalog = ci.catalog(point)
    spec = ci.CAT[point]["candidates"][-1]["aggregate"]
    inventory = ci.r.inventory[str(ci.CAT[point]["run"])]["artifacts"]
    path = ci.r.original(next(a for a in inventory if a["id"] == spec["id"]))
    with zipfile.ZipFile(path) as z:
        data = z.read(spec["member"])
    assert ci.sha(data) == spec["member_sha256"]
    result = dict(point=point, scenario=scenario, catalog=catalog, aggregate=json.loads(data),
                  aggregate_ref=spec, stages=[])
    db = "point_" + point
    with CREATE_LOCK:
        subprocess.run(["createdb", "-T", "seed", db], check=True)
    ci.query(db, OBSERVE)
    start = 0
    cache = {}
    for action in CASES[scenario]:
        if action in CLEAR:
            ci.query(db, "UPDATE benchmark_results SET " + CLEAR[action])
            result["intervention"] = snapshot(db)
            start = int(ci.query(db, "SELECT max(seq) FROM ixobs.events"))
            continue
        version, which = ("previous", "B") if action == "previous" else ("app", action)
        with tempfile.TemporaryDirectory(dir=ci.W) as folder:
            stage = ci.run(db, point, which, version, Path(folder))
            if which == "B":
                prepared = list((Path(folder) / "artifacts").rglob(spec["member"]))
                stage["prepared_aggregate_sha256"] = [ci.sha(member.read_bytes()) for member in prepared]
        stage.update(snapshot(db))
        stage["state"] = ci.classify(stage.pop("stamp"), db, catalog, cache)
        events = ci.j(db, f"SELECT coalesce(json_agg(x order by seq),'[]') FROM ixobs.events x WHERE seq>{start}")
        if events:
            start = events[-1]["seq"]
        stage["events"] = events
        result["stages"].append(stage)
        if dumps and scenario == "repeat":
            dump_stage(db, dumps / f"{point}-{len(result['stages'])}.dump")
    subprocess.run(["dropdb", db], check=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--race", action="store_true")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dumps", type=Path)
    parser.add_argument("--scenarios", choices=CASES, nargs="+", default=list(CASES))
    args = parser.parse_args()
    local = urlsplit(os.environ["LOCAL_URL"])
    assert local.hostname == "127.0.0.1" and local.port == int(os.environ["PGPORT"])
    assert ci.W == Path(os.environ["PGHOST"]) and ci.W.parent == Path("/tmp")
    assert (ci.W / "pg/postmaster.pid").exists()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.race:
        from race import race
        race(ci, args.out)
        return
    def execute(point):
        for scenario in args.scenarios:
            result = trial(point, scenario, args.dumps)
            ci.save(args.out / f"{point}-{scenario}.json", result)
            print(point, scenario, [len(s["events"]) for s in result["stages"]], flush=True)

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(execute, ci.IDS))


if __name__ == "__main__":
    main()
