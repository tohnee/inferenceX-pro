"""Run original CI artifact-preparation & ingestion CLIs with isolated PostgreSQL.
No HTTP requests in case execution. GitHub transport is replayed from a frozen inventory.
"""

import argparse
import copy
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2] / "InferenceX-app"
PINS = {
    "before": "ef4bdb4bba7b0466656c66e29e537f6024706912",
    "after": "fbc880f90133b647428f3883b2ad388b87ada455",
    "latest": "3aa13aded9b8636c8c1ef3594f8a75303415ee7f",
}
SOURCE = "38451594384"
MERGE = "38788276037"
R0 = 11868038479
R1 = 11874120780
B0 = 11868197219
B1 = 11874035970
COLLECTED = [11870215839, 11873568188, 11881350124]
F = "aiperf_artifacts/profile_export_aiperf.json"
IDS = (R0, R1, B0, B1)


def load(p):
    return json.loads(p.read_text())


def save(p, x):
    p.write_text(json.dumps(x, indent=2, ensure_ascii=False) + "\n")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(cmd, d, env=None, log=None):
    r = subprocess.run(
        [str(c) for c in cmd],
        cwd=d,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if log:
        log.write_text(r.stdout)
    if r.returncode:
        tail = r.stdout[-1200:]
        if env and "DATABASE_WRITE_URL" in env:
            tail = tail.replace(env["DATABASE_WRITE_URL"], "[local-db]")
        raise ValueError(f"{cmd[0]} {r.returncode} " + tail)
    return r.stdout


def pgsetup(t):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    pw = t / "pass"
    pw.write_text(secrets.token_hex(20))
    pw.chmod(0o600)
    (t / "port").write_text(str(port))
    run(
        [
            "initdb",
            "--auth-host=scram-sha-256",
            "--auth-local=trust",
            "--username",
            "runner",
            f"--pwfile={pw}",
            "-D",
            "db",
            "--locale=C",
            "--encoding=UTF8",
        ],
        t,
    )
    run(
        [
            "pg_ctl",
            "-w",
            "start",
            "-D",
            "db",
            "-l",
            "postgres.log",
            "-o",
            f"-k {t} -h 127.0.0.1 -p {port} -c shared_buffers=32MB -c fsync=off",
        ],
        t,
    )


def setup(t, v, offline=True):
    d = t / v
    if d.exists():
        return
    shutil.copytree(HERE / "lock" / v, d)
    p = subprocess.Popen(
        [
            "git",
            "-C",
            str(APP),
            "archive",
            PINS[v],
            "packages/db",
            "packages/constants",
        ],
        stdout=subprocess.PIPE,
    )
    subprocess.run(["tar", "-x", "-C", str(d)], stdin=p.stdout, check=True)
    assert p.wait() == 0
    run(
        [
            "bun",
            "install",
            "--frozen-lockfile",
            "--ignore-scripts",
            *(
                ["--offline"]
                if offline
                else ["--registry", "https://registry.npmjs.org"]
            ),
        ],
        d,
    )
    parent = d / "node_modules/@semianalysisai"
    parent.mkdir(exist_ok=True)
    (parent / "inferencex-constants").symlink_to(d / "packages/constants")


def verify():
    inv = load(HERE / "inventory.json")
    for item in inv[SOURCE]["artifacts"] + inv[MERGE]["artifacts"]:
        path = HERE / "archives" / f"{item['id']}.zip"
        assert (
            path.stat().st_size == item["size_in_bytes"]
            and sha(path) == item["digest"].split(":")[1]
        )
    return inv


def make_input(inv, scenario, wd):
    folder = wd / "archive"
    folder.mkdir()
    meta = copy.deepcopy(inv)
    lookup = {x["id"]: x for x in meta[SOURCE]["artifacts"] + meta[MERGE]["artifacts"]}
    if scenario == "invert_times":
        l, r = lookup[B0], lookup[B1]
        l["created_at"], r["created_at"] = r["created_at"], l["created_at"]
    for id, a in lookup.items():
        src = HERE / "archives" / f"{id}.zip"
        target = folder / src.name
        if (scenario == "invert_flags" and id in (R0, R1)) or (
            scenario == "missing_flag" and id == R1
        ):
            with zipfile.ZipFile(src) as z, zipfile.ZipFile(target, "w") as out:
                for f in z.infolist():
                    data = z.read(f)
                    if f.filename == F:
                        s = json.loads(data)
                        m = s["metadata"]
                        if scenario == "missing_flag":
                            m.pop("submission_valid")
                        else:
                            m["submission_valid"] = not m["submission_valid"]
                        data = json.dumps(s).encode()
                    out.writestr(f, data)
            a["size_in_bytes"] = target.stat().st_size
            a["digest"] = "sha256:" + sha(target)
        else:
            target.symlink_to(src)
    for id, a in lookup.items():
        assert "sha256:" + sha(folder / f"{id}.zip") == a["digest"]
    save(wd / "inventory.json", meta)
    return lookup


def run_one(t, v, scenario, inv, outputs):
    key = v + "_" + scenario
    wd = t / ("run_" + key)
    if wd.exists():
        shutil.rmtree(wd)
    wd.mkdir()
    lookup = make_input(inv, scenario, wd)
    port = (t / "port").read_text().strip()
    pw = (t / "pass").read_text().strip()
    conn = ["-h", str(t), "-p", port, "-U", "runner"]
    run(["dropdb", *conn, "--if-exists", key], wd)
    run(["createdb", *conn, key], wd)
    adapter = wd / "bin"
    adapter.mkdir()
    shutil.copy2(HERE / "gh.py", adapter / "gh")
    (adapter / "gh").chmod(0o755)
    env = {
        "SERVER_LOG_MAX_FILE_BYTES": os.environ.get(
            "SERVER_LOG_MAX_FILE_BYTES", "65536"
        ),
        "PATH": str(adapter) + ":" + os.environ["PATH"],
        "HOME": str(wd),
        "TMPDIR": str(wd),
        "LANG": "C",
        "TZ": "UTC",
        "CI": "1",
        "GITHUB_TOKEN": "local-fixture-only",
        "REPLAY_ARCHIVES": str(wd / "archive"),
        "REPLAY_INVENTORY": str(wd / "inventory.json"),
        "REPLAY_UNKNOWN": str(wd / "unknown"),
        "DATABASE_WRITE_URL": f"postgres://runner:{pw}@127.0.0.1:{port}/{key}",
        "DATABASE_SSL": "false",
        "INGEST_RUN_ID": MERGE,
        "INGEST_RUN_ATTEMPT": "1",
        "SOURCE_RUN_ID": SOURCE,
        "MERGE_RUN_ID": MERGE,
        "INGEST_REPO": "SemiAnalysisAI/InferenceX",
        "INGEST_TRACE_WORKERS": "1",
        "INGEST_REQUIRE_POWER": "false",
        "ARTIFACTS_PATH": str(wd / "files"),
        "INGEST_ARTIFACTS_PATH": str(wd / "files"),
        "POWER_PUBLICATION_MANIFEST": str(wd / "power.json"),
        "INGEST_REPORT_OUTPUT": str(wd / "report.json"),
        "GITHUB_OUTPUT": str(wd / "ghoutput"),
        "DATABASE_WRITE_RECEIPT": str(wd / "receipt.json"),
    }
    d = t / v / "packages/db"
    shutil.copy(HERE / "query.ts", d / "query.ts")
    bun = ["bun", "--no-install", "--preload", str(HERE / "fixture-fetch.ts")]
    run([*bun, "src/migrate.ts", "--yes"], d, env, wd / "migrate.log")
    prep = run([*bun, "src/prepare-ci-artifacts.ts"], d, env, wd / "prepare.log")
    seen = {}
    for id in IDS:
        fdir = wd / "files" / lookup[id]["name"]
        seen[str(id)] = dict(kept=fdir.is_dir(), created_at=lookup[id]["created_at"])
        if id in (R0, R1):
            with zipfile.ZipFile(wd / "archive" / f"{id}.zip") as z:
                s = json.loads(z.read(F))
            seen[str(id)]["submission_valid"] = s["metadata"].get("submission_valid")
    ingest = run([*bun, "src/ingest-ci-run.ts"], d, env, wd / "ingest.log")
    run([*bun, "query.ts", str(wd / "query.json")], d, env, wd / "query.log")
    if (wd / "unknown").exists():
        raise ValueError("unknown HTTP " + (wd / "unknown").read_text()[:250])
    for n in ("report.json", "power.json", "receipt.json"):
        f = wd / n
        if f.exists():
            shutil.copy(f, outputs / (key + "." + n))
    q = load(wd / "query.json")
    assert len(q["stored"]) == len(q["visible"]) == len(q["dated"]) == 1, q
    row = q["stored"][0]
    result = dict(
        version=v,
        commit=PINS[v],
        scenario=scenario,
        retained=seen,
        all_count=q["all_count"],
        database_id=row["id"],
        run_id=row["github_run_id"],
        run_attempt=row["run_attempt"],
        recipe_fingerprint=row["recipe_fingerprint"],
        visible=len(q["visible"]),
        dated=len(q["dated"]),
        metrics={
            k: row["metrics"].get(k)
            for k in [
                "median_ttft",
                "median_e2el",
                "tput_per_gpu",
                "output_tput_per_gpu",
                "submission_valid",
            ]
        },
    )
    expected = "failed" if v == "before" or scenario == "invert_times" else "retry"
    assert (row["metrics"]["tput_per_gpu"] == 0) == (expected == "failed"), result
    assert row["metrics"]["median_ttft"] == (
        0.86684 if expected == "failed" else 1.05938
    )
    save(outputs / (key + ".json"), result)
    save(outputs / (key + ".query.json"), q)
    lines = [
        s
        for s in (prep + "\n" + ingest).splitlines()
        if re.search(
            "^(Source run:|Merge run:|Selected )|superseded retry|already held by per-job|Benchmark results:|Trace replay:|\[\d+/\d+\].*(conc24|results_bmk)|unmapped|write fail",
            s,
            re.I,
        )
    ]
    (outputs / (key + ".txt")).write_text(
        ("\n".join(lines) + "\n").replace(str(wd), "[temporary]")
    )
    print(key, result["metrics"], flush=True)
    run(["dropdb", *conn, key], wd)
    shutil.rmtree(wd)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--online-install", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--versions", nargs="+", choices=PINS, default=list(PINS))
    p.add_argument(
        "--scenarios",
        nargs="+",
        choices=["archive", "invert_flags", "missing_flag", "invert_times"],
        default=["archive", "invert_flags", "missing_flag", "invert_times"],
    )
    a = p.parse_args()
    inv = verify()
    out = a.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix="ix-pg.", dir="/tmp") as dir:
        t = Path(dir).resolve()
        for v in a.versions:
            setup(t, v, not a.online_install)
        pgsetup(t)
        try:
            for v in a.versions:
                for s in a.scenarios:
                    run_one(t, v, s, inv, out)
        finally:
            run(["pg_ctl", "-w", "-m", "immediate", "stop", "-D", "db"], t)


if __name__ == "__main__":
    main()
