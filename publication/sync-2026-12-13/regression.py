"""Offline AgentX integration test. Start a disposable PostgreSQL cluster with TCP disabled."""

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = ROOT / "cases"
CHECK = runpy.run_path(str(HERE.parent / "check-agentx.py"))


def read(path):
    return json.loads(path.read_bytes())


def verified_zip(path, digest):
    CHECK["verify"](path, digest)
    return zipfile.ZipFile(path)


def extract(archive, name, target, sha=None):
    target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(name) as source, target.open("xb") as out:
        shutil.copyfileobj(source, out)
    if sha:
        CHECK["verify"](target, sha)


def prepare(temp, original):
    cases = {}

    def copy_invalid(mode, folder, run, point):
        assert mode == "invalid"
        shutil.copytree(folder, temp / str(point))
        cases[str(point)] = dict(run=run, kind="invalid")

    CHECK["check_invalid"].__globals__["run_app"] = copy_invalid
    CHECK["check_invalid"]()
    pinned = CASES / "agentx-history-correction/seed/expected.json"
    base = original / "agentx-history-correction"
    for b in read(pinned):
        if b["role"] != "replacement":
            continue
        p = str(b["point_id"])
        assert cases[p]["run"] == b["source_run_id"]
        assert b["submission_valid"] and b["profile_zip_sha256"] == b["raw_zip_sha256"]
        root = temp / p
        raw = root / b["raw_artifact_name"]
        with verified_zip(base / b["raw_zip_path"], b["raw_zip_sha256"]) as archive:
            for key in ["raw", "profile"]:
                name = b[key + "_member"]
                extract(archive, name, raw / name, b[key + "_member_sha256"])
            for ext in ["json", "csv"]:
                name = "aiperf_artifacts/server_metrics_export." + ext
                extract(archive, name, raw / name)
        with verified_zip(base / b["bmk_zip_path"], b["bmk_zip_sha256"]) as archive:
            dest = root / b["bmk_artifact_name"] / b["bmk_member"]
            extract(archive, b["bmk_member"], dest, b["bmk_member_sha256"])
        with verified_zip(
            base / b["server_logs_zip_path"], b["server_logs_zip_sha256"]
        ) as archive:
            name = "results/benchmark.log" if p == "445010" else "results/server.log"
            log = root / b["server_logs_artifact_name"] / name
            extract(archive, name, log, b["server_log_primary_sha256"])
        cases[p].update(
            kind="retry",
            winner=b["bmk_artifact_name"],
            raw=raw.name,
            log=str(log.relative_to(root)),
            requests=b["profile_requests"],
            fields={},
            profileSha=b["profile_member_sha256"],
        )
    with (CASES / "agentx-ingest-idempotence/oracle/drift.csv").open() as stream:
        for row in csv.DictReader(stream):
            cases[row["point"]]["fields"][row["field"]] = float(row["expected"])
    assert sum(len(c.get("fields", {})) for c in cases.values()) == 37
    cache = read(CASES / "agentx-cache-counters/evidence/hashes.json")
    for p, spec in cache.items():
        root = temp / p
        raw = root / ("agentic_" + p) / "aiperf_artifacts"
        winner = "bmk_agentic_" + p
        for kind in ["raw", "aggregate"]:
            doc = spec[kind]
            path = original / "agentx-cache-counters/inputs" / f"{p}-{kind}.zip"
            with verified_zip(path, doc["zip_sha256"]) as archive:
                for key, member in doc["files"].items():
                    dest = raw / key if kind == "raw" else root / winner / key
                    extract(archive, member["member"], dest, member["sha256"])
        hits, prompt, deducted = CHECK["COUNTS"][p]
        cases[p] = dict(
            kind="cache",
            run=38580932618,
            winner=winner,
            raw=raw.parent.name,
            log=str((raw / "benchmark.log").relative_to(root)),
            profileSha=spec["raw"]["files"]["profile_export.jsonl"]["sha256"],
            hits=hits,
            prompt=prompt,
            deducted=deducted,
            fields={"server_gpu_cache_hit_rate": hits / prompt},
        )
    assert len(cases) == 11
    (temp / "cases.json").write_text(json.dumps(cases, sort_keys=True))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--cases",
        type=Path,
        default=CASES,
        help="cases directory in extracted full release",
    )
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not __debug__:
        raise RuntimeError("run without -O")
    with tempfile.TemporaryDirectory(prefix="ixpg-", dir="/tmp") as tmp:
        root = Path(tmp).resolve()
        prepare(root, args.cases.resolve())
        env = {"PATH": os.environ["PATH"], "HOME": str(root), "LANG": "C", "TZ": "UTC"}

        def run(*command):
            subprocess.run(command, env=env, check=True, cwd=root)

        run(
            "initdb",
            "-D",
            "pg",
            "-U",
            "replay",
            "-E",
            "UTF8",
            "--locale=C",
            "--auth-local=trust",
            "--auth-host=reject",
        )
        run(
            "pg_ctl",
            "-D",
            "pg",
            "-l",
            "postgres.log",
            "-o",
            f"-F -h '' -k {root} -p 55439",
            "-w",
            "start",
        )
        try:
            run("bun", "--no-install", HERE / "postgres.ts", root)
            output = (root / "results.json").read_bytes()
            args.out.write_bytes(output)
            print("verified", hashlib.sha256(output).hexdigest())
        finally:
            run("pg_ctl", "-D", "pg", "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    main()
