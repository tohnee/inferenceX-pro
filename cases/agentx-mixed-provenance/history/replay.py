"""Run historical CI programs, unmodified, with archived input and a local SQL observer."""

import argparse, gzip, importlib.util, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from deps import HERE, APP, PINS, bunpath, ver, check
import observer as o

BASE = o.BASE


def module(path, name):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


os.environ["WORK"] = "/tmp"
r = module(BASE / "pipeline/replay.py", "pipeline")
u = module(BASE / "retry/replay.py", "runtime")
run = u.run


def load(path):
    return json.loads(path.read_bytes())


def save(path, result):
    path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )


def setup(d, point, online):
    check(point)
    bun = bunpath(point)
    shutil.copytree(HERE / "lock" / point, d)
    src = subprocess.check_output(
        [
            "git",
            "-C",
            str(APP),
            "archive",
            PINS[point],
            "packages/db",
            "packages/constants",
        ]
    )
    subprocess.run(["tar", "-xf", "-", "-C", str(d)], input=src, check=True)
    run(
        [
            bun,
            "install",
            "--frozen-lockfile",
            "--ignore-scripts",
            *(
                ["--registry", "https://registry.npmjs.org"]
                if online
                else ["--offline"]
            ),
        ],
        d,
    )
    parent = d / "node_modules/@semianalysisai"
    parent.mkdir(exist_ok=True)
    (parent / "inferencex-constants").symlink_to(d / "packages/constants")


def fixture(point, folder, focused=False):
    source = str(o.PROVENANCE[point]["run"])
    merge = r.merge[source]
    meta = {}
    for rid in (source, merge):
        info = r.inventory[rid]
        arts = info["artifacts"]
        if focused and rid == source:
            ids = {
                c[k]
                for c in o.catalog(point)
                for k in ("raw_id", "bmk_id", "server_logs_id")
            }
            arts = [a for a in arts if a["id"] in ids or a["name"] == "results_bmk"]
        save(folder / (rid + ".json"), info["metadata"])
        (folder / (rid + ".list")).write_bytes(b"\n".join(map(r.encode, arts)) + b"\n")
        for a in arts:
            path = r.original(a)
            (folder / (str(a["id"]) + ".zip")).symlink_to(path)
        meta[rid] = {str(a["id"]): a["digest"] for a in arts}
    return source, merge, meta


def experiment(t, p, app, order, workers, out, focused=False):
    cap = 32 * 1024 * 1024
    work = t / ("trial-" + p + "-" + order)
    work.mkdir()
    database = "history" + p + "_" + order.replace("-", "_")
    artdir = work / "artifacts"
    fix = work / "fixture"
    fix.mkdir()
    os.chmod(fix, 0o700)
    src, mr, meta = fixture(p, fix, focused)
    port = int((t / "port").read_text())
    pw = (t / "pass").read_text()
    bun = bunpath(p)
    path = str(t / "bin") + ":" + str(bun.parent) + ":" + os.environ["PATH"]
    db = app / "packages/db/src"
    env = {
        "PATH": path,
        "HOME": str(t),
        "TZ": "UTC",
        "LC_ALL": "C",
        "TMPDIR": str(t) + "/",
        "PGHOST": str(t),
        "PGPORT": str(port),
        "PGUSER": "runner",
        "PGDATABASE": database,
        "DATABASE_WRITE_URL": f"postgresql://runner:{pw}@127.0.0.1:{port}/{database}",
        "DATABASE_SSL": "false",
        "SOURCE_RUN_ID": src,
        "MERGE_RUN_ID": mr,
        "INGEST_RUN_ID": mr,
        "INGEST_REPO": r.REPO,
        "GITHUB_TOKEN": "offline-fixture",
        "INGEST_RUN_ATTEMPT": str(r.inventory[mr]["metadata"]["run_attempt"]),
        "ARTIFACTS_PATH": str(artdir),
        "INGEST_ARTIFACTS_PATH": str(artdir),
        "INGEST_REQUIRE_POWER": "false",
        "INGEST_DATABASE_TARGET": "production",
        "INGEST_TRACE_WORKERS": str(workers),
        "FIXTURE": str(fix),
        "UNMAPPED_ENTITIES_OUTPUT": "unmapped.json",
        "DATABASE_WRITE_RECEIPT": "writes.json",
        "POWER_PUBLICATION_MANIFEST": "power.json",
        "INGEST_REPORT_OUTPUT": "report.json",
    }
    if p == "445010":
        env["SERVER_LOG_MAX_FILE_BYTES"] = str(cap)
    run(["createdb", database], t, env)

    def sql(stmt):
        return subprocess.check_output(
            ["psql", "-XqAt", "-v", "ON_ERROR_STOP=1"], env=env, input=stmt.encode()
        ).strip()

    assert Path(sql("show data_directory").decode()).resolve() == (t / "db").resolve()

    def act(step, *args):
        return run(
            [
                bun,
                "--no-install",
                "--preload",
                HERE / "offline.ts",
                db / (step + ".ts"),
                *args,
            ],
            work,
            env,
        )

    prepared = act("prepare-ci-artifacts")
    act("migrate", "--yes", "--no-ssl")
    sql(
        (HERE / "observe.sql").read_text()
        + f"\nUPDATE ixobs.settings SET conc={o.PROVENANCE[p]['slot']['conc']};"
    )
    if order != "native":
        roles = {k["role"]: k["bmk_name"] for k in o.catalog(p)}
        keys = ["original", "replacement"]
        if order == "replacement-first":
            keys.reverse()
        env["IX_ORDER"] = json.dumps([roles[x] for x in keys])
        if order == "original-no-bulk":
            shutil.move(artdir / "results_bmk", work / "withheld")
    ingest = act("ingest-ci-run", "--no-ssl")
    # Configured source never sends notifications, writes an external DB, or talks to GitHub.
    assert not (work / "unexpected-fetch.txt").exists()
    result = o.extract(sql, p)
    paths = re.findall(r"^\s*\[\d+/\d+\] ((?:bmk_|results_).*?\.json) ", ingest, re.M)
    selected = sorted(x.name for x in artdir.iterdir() if x.is_dir())
    if focused:
        result["focused"] = True
    result.update(
        order=order,
        source_run=src,
        merge_run=mr,
        app_sha=PINS[p],
        bun=ver(p),
        workers=workers,
        pg_version=sql("show server_version").decode(),
        server_log_max_file_bytes=cap if p == "445010" else None,
        inputs=meta,
        prepared=selected,
        file_order=paths,
        stored_rows=int(sql("select count(*) from benchmark_results")),
        receipt=load(work / "writes.json")
        if (work / "writes.json").is_file()
        else None,
    )
    if order != "native":
        actual = [
            Path(s).parts[0]
            for s in paths
            if Path(s).parts[0] in json.loads(env["IX_ORDER"])
        ]
        assert actual == json.loads(env["IX_ORDER"]), actual
    out.mkdir(parents=True, exist_ok=True)
    save(out / (p + "-" + order + ".json"), result)
    log = (prepared + "\n" + ingest).replace(str(t), "$WORK").replace(pw, "[removed]")
    (out / (p + "-" + order + ".log.gz")).write_bytes(
        gzip.compress(log.encode(), mtime=0)
    )
    print(
        p,
        order,
        "=>",
        [result["final"][x + "_source"] for x in ["metrics", "profile", "log"]],
        "first_mixed=",
        result["first_mixed"] and result["first_mixed"]["seq"],
        flush=True,
    )
    run(["dropdb", database], t, env)
    shutil.rmtree(work)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--points", default=",".join(PINS))
    parser.add_argument("--orders", default="native,original-first,replacement-first")
    parser.add_argument("--focused", action="store_true")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--online-deps", action="store_true")
    a = parser.parse_args()
    assert __debug__
    # Strip inherited PG and service variables before starting ephemeral postgres.
    path, home = os.environ["PATH"], os.environ["HOME"]
    os.environ.clear()
    os.environ.update(PATH=path, HOME=home, LC_ALL="C", TZ="UTC")
    with tempfile.TemporaryDirectory(prefix="ixmix-", dir="/tmp") as tmp:
        t = Path(tmp)
        (t / "bin").mkdir()
        shutil.copy2(BASE / "pipeline/gh", t / "bin/gh")
        (t / "bin/gh").chmod(0o700)
        try:
            u.pgsetup(t)
            for p in a.points.split(","):
                app = t / p
                setup(app, p, a.online_deps)
                for order in a.orders.split(","):
                    assert order in (
                        "native",
                        "replacement-first",
                        "original-first",
                        "original-no-bulk",
                    )
                    if (order == "original-no-bulk" and p != "445010") or (
                        order == "replacement-first" and p == "445010"
                    ):
                        continue
                    experiment(t, p, app, order, a.workers, a.out.resolve(), a.focused)
        finally:
            if (t / "db/postmaster.pid").exists():
                run(["pg_ctl", "-D", "db", "-m", "fast", "-w", "stop"], t)


if __name__ == "__main__":
    main()
