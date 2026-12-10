"""Replay archived source/merge pairs through unmodified current DB CLIs.
Called by run.sh inside an isolated PostgreSQL and a clean environment.
"""

import argparse, json, hashlib, os, re, shutil, subprocess, zipfile, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

D = Path(__file__).resolve().parent
C = D.parent
OLD = C.parent / "agentx-validity-history"
W = Path(os.environ["WORK"])
DB = W / "app/packages/db"
APP = W / "app"
REPO = "SemiAnalysisAI/InferenceX"


def load(p):
    return json.loads(p.read_bytes())


def encode(v):
    return json.dumps(
        v, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def save(p, v):
    p.write_text(
        json.dumps(v, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
        + "\n"
    )


cases = load(OLD / "matching/siblings/manifest.json")
pop = {
    str(v["id"]): v
    for v in map(json.loads, (OLD / "population/points.jsonl").open())
    if str(v["id"]) in {c["id"] for c in cases}
}
inventory = {**load(D / "inventory.json"), **load(C / "retry/inventory.json")}
merge = {
    str(t["source"]["id"]): str(t["production_dispatches"][0]["merge"]["id"])
    for t in load(OLD / "audit/trace.json")
}
merge["38451594384"] = "38788276037"
processed = {}


def original(a):
    aid = a["id"]
    if aid in processed:
        return processed[aid]
    for d in [
        OLD / "matching/siblings",
        OLD / "publication/439242",
        OLD / "publication/445010",
        C / "upstream/archives",
        D / "archives",
        C / "retry/archives",
    ]:
        f = d / (str(aid) + ".zip")
        if f.exists():
            break
    assert f.exists(), (aid, a["name"])
    assert "sha256:" + sha(f.read_bytes()) == a["digest"], aid
    processed[aid] = f
    return f


def change(b, state):
    obj = json.loads(b)
    assert obj["metadata"]["submission_valid"] is False
    if state == "false":
        return b
    if state == "true":
        nb, n = re.subn(rb'("submission_valid"\s*:\s*)false', rb"\1true", b)
        obj["metadata"]["submission_valid"] = True
    else:
        nb, n = re.subn(rb'"submission_valid"\s*:\s*false,\s*', b"", b)
        del obj["metadata"]["submission_valid"]
    assert n == 1 and json.loads(nb) == obj
    return nb


def modify(src, dst, name, cb):
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w") as zo:
        count = 0
        for m in zi.infolist():
            b = zi.read(m)
            if m.filename == name:
                b = cb(b)
                count += 1
            zo.writestr(m, b, compresslevel=1)
        assert count == 1


flags = ("false", "true", "missing")


def prepare_inputs(c, state, mode, dir):
    run = str(c["source_run"])
    mr = merge[run]
    aid = c["raw"]["artifact_id"]
    bid = c["sibling"]["artifact_id"]
    sibling = "server_logs_" + c["raw"]["artifact_name"][len("agentic_") :]
    selected = [aid, bid]
    meta = {}
    for r in [run, mr]:
        obj = inventory[r]
        save(dir / (r + ".json"), obj["metadata"])
        arts = []
        for orig in obj["artifacts"]:
            a = orig.copy()
            if (
                r == run
                and mode != "selected"
                and a["id"] not in selected
                and a["name"] != sibling
            ):
                continue
            src = original(a)
            dst = dir / (str(a["id"]) + ".zip")
            if a["id"] == aid and state != "false":
                modify(src, dst, c["raw"]["member"], lambda b: change(b, state))
            elif a["id"] == bid and mode in (
                "regenerated",
                "outcome-failed",
                "zero-success",
            ):
                with zipfile.ZipFile(src) as z:
                    name = z.namelist()[0]

                def mod(b):
                    row = json.loads(b)
                    if mode == "regenerated":
                        row = load(C / "upstream/aggregates.json")[c["id"]][state]
                    elif mode == "outcome-failed":
                        row["benchmark_outcome"] = {"status": "failed"}
                    elif mode == "zero-success":
                        row["num_requests_successful"] = 0
                    return encode(row)

                modify(src, dst, name, mod)
            else:
                dst.symlink_to(src)
            if not dst.is_symlink():
                a.update(
                    size_in_bytes=dst.stat().st_size,
                    digest="sha256:" + sha(dst.read_bytes()),
                )
            arts.append(a)
            if a["id"] == bid:
                meta["aggregate_zip_id"] = bid
            if a["id"] == aid:
                with zipfile.ZipFile(dst) as z:
                    s = z.read(c["raw"]["member"])
                    meta["summary_sha256"] = sha(s)
                    val = json.loads(s)
                    v = val["metadata"].pop("submission_valid", "missing")
                    assert {True: "true", False: "false", "missing": "missing"}[
                        v
                    ] == state
                    meta["summary_except_flag_sha256"] = sha(encode(val))
        (dir / (r + ".list")).write_bytes(b"\n".join(map(encode, arts)) + b"\n")
    return meta


lock = threading.Lock()


def trial(inputs):
    i, c, state, mode = inputs
    point = c["id"]
    run = str(c["source_run"])
    mr = merge[run]
    target = pop[point]
    ind = "t" + str(i)
    dir = W / ind
    dir.mkdir()
    fixture = dir / "fixture"
    fixture.mkdir()
    meta = prepare_inputs(c, state, mode, fixture)
    output = dir / "artifacts"
    env = {
        **os.environ,
        "DATABASE_WRITE_URL": os.environ["LOCAL_URL"] + "/" + ind,
        "DATABASE_SSL": "false",
        "GITHUB_TOKEN": "offline-fixture",
        "FIXTURE": str(fixture),
        "SOURCE_RUN_ID": run,
        "MERGE_RUN_ID": mr,
        "INGEST_RUN_ID": mr,
        "INGEST_RUN_ATTEMPT": str(inventory[mr]["metadata"]["run_attempt"]),
        "INGEST_REPO": REPO,
        "ARTIFACTS_PATH": str(output),
        "INGEST_ARTIFACTS_PATH": str(output),
        "INGEST_REQUIRE_POWER": "true" if mode == "require-power" else "false",
        "INGEST_DATABASE_TARGET": "production",
        "INGEST_TRACE_WORKERS": "1",
        "GPU_SAMPLE_BLOBS": "1",
        "SERVER_LOG_BLOCKS": "1",
        "POWER_PUBLICATION_MANIFEST": "power.json",
        "DATABASE_WRITE_RECEIPT": "writes.json",
        "INGEST_REPORT_OUTPUT": "report.json",
    }
    with lock:
        subprocess.run(["createdb", "-T", "seed", ind], check=True)
    stages = {}
    result = dict(
        id=point, source=run, trigger=mr, state=state, mode=mode, stages=stages, **meta
    )

    def act(step, *args, allow=False):
        if step == "check-writes":
            cmd = [
                "bash",
                str(APP / ".github/scripts/check-database-writes.sh"),
                "writes.json",
            ]
        else:
            f = DB / "read.ts" if step == "read" else DB / "src" / (step + ".ts")
            cmd = [
                "bun",
                "--no-install",
                "--preload",
                str(D / "offline.ts"),
                str(f),
                *args,
            ]
        p = subprocess.run(
            cmd,
            cwd=dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=200,
        )
        text = (
            p.stdout.decode(errors="replace")
            .replace(str(W), "$WORK")
            .replace(os.environ["LOCAL_URL"], "$LOCAL_DB")
        )
        stages[step] = p.returncode
        if p.returncode:
            result[step + "_error"] = text.strip()[-500:]
            if not allow:
                raise RuntimeError(f"{point} {state} {mode} {step}: " + text[-1300:])
        return p.returncode == 0

    act("check-migrations")
    ok = act("prepare-ci-artifacts", allow=mode == "require-power")
    result["target_bmk_prepared"] = (output / c["sibling"]["artifact_name"]).is_dir()
    result["target_raw_prepared"] = (output / c["raw"]["artifact_name"]).is_dir()
    if ok:
        act("ingest-ci-run")
        act("apply-overrides", "--run-id", mr, "--allow-unregistered-run", "--yes")
        report = load(dir / "report.json")
        receipt = load(dir / "writes.json")
        result.update(
            write_errors=len(receipt["errors"]),
            write_warnings=len(receipt["warnings"]),
            ingest_status=report.get("status"),
        )
    act("read")
    snap = load(dir / "snapshot.json")
    if ok:
        act(
            "verify-power-publication",
            "power.json",
            "http://replay.local.invalid",
            allow=True,
        )
        act("verify-db")
        act("check-writes", allow=True)
        result["power_points"] = len(load(dir / "power.json")["points"])
    assert not (dir / "unexpected-fetch.txt").exists()
    keys = [
        "model",
        "hardware",
        "framework",
        "precision",
        "conc",
        "spec_method",
        "prefill_tp",
        "offload_mode",
    ]
    rows = sorted(snap["exact"], key=lambda x: int(x["id"]))
    hit = [r for r in rows if all(target[k] == r[k] for k in keys)]
    assert len(hit) <= 1, (point, keys, hit)
    row = hit[0] if hit else None
    result.update(
        rows=len(rows),
        stored=len(snap["stored"]),
        match=bool(row),
        visible_history=bool(row and str(row["id"]) in snap["history"]),
        visible_latest=bool(row and str(row["id"]) in snap["latest"]),
    )
    if row:
        metrics = row["metrics"]
        fields = [
            "median_ttft",
            "p75_ttft",
            "p90_ttft",
            "p95_ttft",
            "median_e2el",
            "p75_e2el",
            "p90_e2el",
            "p95_e2el",
            "tput_per_gpu",
            "total_requests_completed",
        ]
        result.update(
            local_id=row["id"],
            metrics_sha256=sha(encode(metrics)),
            flag_in_metrics="submission_valid" in metrics,
            compared={k: metrics.get(k) for k in fields},
            matches_historical_values=all(
                metrics.get(k) == target["metrics"].get(k) for k in fields
            ),
        )
    subprocess.run(["dropdb", ind], check=True)
    shutil.rmtree(dir)
    print(
        i,
        point,
        state,
        mode,
        "rows",
        len(rows),
        "target",
        row and row["metrics"].get("tput_per_gpu"),
        flush=True,
    )
    return result, row, rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--point")
    p.add_argument(
        "--mode",
        default="database,selected,regenerated,outcome-failed,zero-success,require-power",
    )
    p.add_argument("--state")
    opt = p.parse_args()
    jobs = []
    for mode in opt.mode.split(","):
        for c in sorted(
            cases, key=lambda x: (x["id"] not in ["439301", "440062"], x["id"])
        ):
            if opt.point and c["id"] not in opt.point.split(","):
                continue
            core = mode in ("database", "selected", "regenerated")
            if not core and c["id"] != "439301":
                continue
            for state in flags:
                if opt.state and opt.state != state:
                    continue
                jobs.append((len(jobs), c, state, mode))
    stats = []
    out = {}
    opt.out.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(1) as pool:
        for res, row, rows in pool.map(trial, jobs):
            stats.append(res)
            mode = res["mode"]
            point = res["id"]
            state = res["state"]
            out.setdefault(mode, {}).setdefault(point, {})[state] = row
            if mode == "selected":
                out.setdefault("selectedRuns", {}).setdefault(point, {})[state] = rows
            save(
                opt.out / "trials.json",
                sorted(stats, key=lambda x: (x["mode"], x["id"], x["state"])),
            )
            if state == "missing":
                save(opt.out / (mode + ".json"), out[mode])
                if mode == "selected":
                    save(opt.out / "selectedRuns.json", out["selectedRuns"])
    save(
        opt.out / "trials.json",
        sorted(stats, key=lambda x: (x["mode"], x["id"], x["state"])),
    )
    for k, v in out.items():
        save(opt.out / (k + ".json"), v)


if __name__ == "__main__":
    main()
