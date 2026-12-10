"""Restore committed SQL dumps in a private cluster, read twice per stage."""

import concurrent.futures
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
cases = HERE.parents[1]
sys.path.insert(0, str(cases / "agentx-history-correction/api"))
from competitors import CONFIG, load

population = cases / "agentx-validity-history/population"
ids = ("439242", "440062", "445010")
work = Path(os.environ["WORK"])
assert re.fullmatch(r"/tmp/ixidemapi\.[A-Za-z0-9]+", str(work))
assert os.environ["PGHOST"] == str(work) and (work / "pg/postmaster.pid").is_file()
dumps, out = map(Path, sys.argv[1:3])
versions = ("before", "after") if sys.argv[3] == "all" else (sys.argv[3],)


def getrows():
    original, runs = load()
    data = {a["id"]: a for a in original if a["model"] in ("glm5.2", "glm5.3")}
    workflows = {str(a["id"]): a for a in runs}
    backing = {
        str(a["workflow_run_id"]): a
        for a in map(json.loads, (population / "runs.jsonl").open())
    }
    for r in map(json.loads, (population / "points.jsonl").open()):
        if r["model"] != "kimik3":
            continue
        data[str(r["id"])] = r
        k = r["workflow_run_id"]
        b = backing[k]
        workflows[k] = dict(
            id=k,
            github_run_id=b["github_run_id"],
            run_attempt=b["run_attempt"],
            html_url=(r["run_url"] or "").split("/attempts/")[0] or None,
            date=r["date"],
            name="reader-lab",
            conclusion="published",
            created_at=r["run_started_at"] or r["date"],
            run_started_at=r["run_started_at"],
            append_only=False,
        )
    assert len(data) == 980
    return data, workflows


rows, workflows = getrows()


def sql(db, s):
    return subprocess.check_output(
        ["psql", "-d", db, "-XqAt", "-v", "ON_ERROR_STOP=1"], input=s.encode()
    ).strip()


def seed(db, point):
    r = rows[point]
    model = "kimik3" if point == "445010" else "glm"
    [active] = json.loads(sql(db, "select json_agg(b) from benchmark_results b"))
    wf = active["workflow_run_id"]
    cfg = active["config_id"]
    runid = workflows[r["workflow_run_id"]]["github_run_id"]
    w = json.loads(sql(db, f"select to_jsonb(w) from workflow_runs w where id={wf}"))
    assert str(w["github_run_id"]) == str(runid), (point, wf, w["github_run_id"], runid)
    c = json.loads(sql(db, f"select to_jsonb(c) from configs c where id={cfg}"))

    def key(x):
        return tuple(x[k] for k in CONFIG)

    assert key(c) == key(r), (point, c, key(r))
    assert active["conc"] == r["conc"] and active["date"] == r["date"], (
        point,
        active["date"],
        r["date"],
    )
    configs = {}
    br = []
    wr = {}
    for k, v in rows.items():
        if not v["model"].startswith(model) or k == point:
            continue
        co = key(v)
        wo = v["workflow_run_id"]
        if co == key(r):
            ident = cfg
        else:
            ident = configs.setdefault(
                co, dict(id=len(configs) + 10000, **dict(zip(CONFIG, co)))
            )["id"]
        if wo == r["workflow_run_id"]:
            wo = wf
        else:
            wr[wo] = workflows[wo]
        br.append({**v, "config_id": ident, "workflow_run_id": wo})
    script = "begin;\n"
    for name, chunk in [
        ("configs", list(configs.values())),
        ("workflow_runs", list(wr.values())),
        ("benchmark_results", br),
    ]:
        raw = json.dumps(chunk)
        assert "$data$" not in raw
        script += f"INSERT INTO {name} SELECT * FROM jsonb_populate_recordset(NULL::{name},$data${raw}$data$::jsonb);\n"
    sql(db, script + "commit;")
    assert (
        json.loads(
            sql(
                db,
                "select to_jsonb(b) from benchmark_results b where id="
                + str(active["id"]),
            )
        )
        == active
    )


def stage(args):
    version, point, n = args
    db = "round_" + version + "_" + point + "_" + str(n)
    dump = dumps / version / (point + "-" + str(n) + ".dump")
    assert dump.is_file(), dump
    subprocess.run(["createdb", db], check=True)
    try:
        subprocess.run(
            [
                "pg_restore",
                "--no-owner",
                "--no-acl",
                "--exit-on-error",
                "-d",
                db,
                str(dump),
            ],
            check=True,
        )
        sql(
            db,
            "grant usage on schema public to lab_reader; grant select on all tables in schema public to lab_reader",
        )
        assert sql(db, "select count(*) from benchmark_results") == b"1"
        localid = sql(db, "select id from benchmark_results").decode()
        for scope in ["direct", "cohort"]:
            if scope == "cohort":
                seed(db, point)
            r = rows[point]
            p = dict(
                point=point,
                id=localid,
                version=version,
                n=n,
                scope=scope,
                date=r["date"],
                hardware=r["hardware"],
                precision=r["precision"],
                model=r["model"],
                run=workflows[r["workflow_run_id"]]["github_run_id"],
            )
            env = {k: os.environ[k] for k in ["PATH", "HOME", "TZ"]}
            env.update(
                DATABASE_SSL="false",
                DATABASE_READONLY_URL=os.environ["READ_URL"] + "/" + db,
            )
            subprocess.run(
                [
                    "bun",
                    "--preload",
                    "next/dist/server/node-environment-baseline",
                    "--no-install",
                    "capture.ts",
                    json.dumps(p),
                    str(out),
                ],
                cwd=work / "app/packages/app",
                check=True,
                env=env,
            )
    finally:
        subprocess.run(["dropdb", "--force", db], check=True)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        list(
            ex.map(stage, [(v, p, n) for v in versions for p in ids for n in (1, 2, 3)])
        )
