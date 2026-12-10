"""Materialize the ten archived measurements through official ETL in an isolated history_lab."""

import gzip
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

CASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CASE.parent / "agentx-current-replay/pipeline"))
import replay as r

CANDIDATES = [
    (439242, "replacement", 9012457399, 9012455535, 9012458235),
    (440062, "replacement", 9211896755, 9211895828, 9211897170),
    (445010, "replacement", 11874120780, 11874035970, 11873796531),
    (439242, "original", 8983565236, 8983562945, 8983566297),
    (439301, "original", 9014449911, 9014448604, 9014450173),
    (439555, "original", 9142069279, 9142068017, 9142069803),
    (439560, "original", 9139381918, 9139381002, 9139382405),
    (439567, "original", 9139393996, 9139393084, 9139394439),
    (440062, "original", 9210205845, 9210205002, 9210206250),
    (445010, "original", 11868038479, 11868197219, 11867973552),
]
SUMMARY = "aiperf_artifacts/profile_export_aiperf.json"
PROFILE = "aiperf_artifacts/profile_export.jsonl"
MANIFEST = {int(x["id"]): x for x in r.cases}
OLD = CASE.parent / "agentx-validity-fix/regression"
GOLD = {
    "original": r.load(OLD / "before/database.json"),
    "replacement": r.load(OLD / "after/selected.json"),
}


def sql(stmt):
    data = stmt if isinstance(stmt, bytes) else stmt.encode()
    return subprocess.check_output(
        ["psql", "-XqAt", "-v", "ON_ERROR_STOP=1"], input=data
    ).strip()


def check_lab():
    # Fail closed even if launched with python -O.
    w = r.W
    url = urlsplit(os.environ["DATABASE_WRITE_URL"])
    if not (
        __debug__
        and w.is_absolute()
        and w.parent == Path("/tmp")
        and os.environ["PGHOST"] == str(w)
        and os.environ["PGDATABASE"] == "history_lab"
        and os.environ["PGUSER"] == "replay"
        and url.hostname == "127.0.0.1"
        and url.port == int(os.environ["PGPORT"])
        and url.path == "/history_lab"
        and url.username == "replay"
        and not url.query
        and not url.fragment
        and (w / "pg/postmaster.pid").is_file()
        and (w / "run-token").is_file()
        and Path(os.environ["OUTPUT"]).resolve().is_relative_to(w.resolve())
    ):
        raise RuntimeError("requires an isolated local history lab")
    for key in ["PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"]:
        if os.getenv(key):
            raise RuntimeError("unexpected connection override")
    assert sql("select current_database()") == b"history_lab"
    assert sql("select token from lab.guard") == (w / "run-token").read_bytes().strip()
    assert Path(sql("show data_directory").decode()).resolve() == (w / "pg").resolve()
    assert int(sql("show port")) == url.port
    assert sql("show listen_addresses") == b"127.0.0.1"


def as_json(val):
    s = r.encode(val).decode()
    assert "$body$" not in s
    return "$body$" + s + "$body$::jsonb"


def inventory(c, role, ids, d):
    run = str(c["source_run"])
    merge = r.merge[run]
    chosen = {}
    for rid in (run, merge):
        meta = r.inventory[rid]
        r.save(d / (rid + ".json"), meta["metadata"])
        listing = []
        for a in meta["artifacts"]:
            if rid == run and a["id"] not in ids:
                continue
            path = r.original(a)
            (d / str(str(a["id"]) + ".zip")).symlink_to(path)
            listing.append(a)
            if rid == run:
                chosen[a["id"]] = a
        (d / (rid + ".list")).write_bytes(
            b"\n".join(r.encode(x) for x in listing) + b"\n"
        )
    assert len(chosen) == 3
    raw, bmk, logs = (chosen[x] for x in ids)
    assert raw["name"].startswith("agentic_") and bmk["name"] == "bmk_" + raw["name"]
    assert logs["name"] == "server_logs_" + raw["name"][8:]
    binding = dict(
        point_id=int(c["id"]),
        role=role,
        source_run_id=int(run),
        merge_run_id=int(merge),
    )
    for key, obj in [("raw", raw), ("bmk", bmk), ("server_logs", logs)]:
        binding.update(
            {
                key + "_artifact_id": obj["id"],
                key + "_artifact_name": obj["name"],
                key + "_zip_sha256": obj["digest"].removeprefix("sha256:"),
                key + "_zip_path": os.path.relpath(r.original(obj), CASE),
            }
        )
    with zipfile.ZipFile(r.original(raw)) as z:
        summary = z.read(SUMMARY)
        profile = z.read(PROFILE)
    with zipfile.ZipFile(r.original(bmk)) as z:
        [member] = z.namelist()
        val = z.read(member)
    metadata = json.loads(summary)["metadata"]
    flag = metadata["submission_valid"]
    assert flag is (role == "replacement")
    binding.update(
        raw_member=SUMMARY,
        raw_member_sha256=r.sha(summary),
        bmk_member=member,
        bmk_member_sha256=r.sha(val),
        profile_member=PROFILE,
        profile_member_sha256=r.sha(profile),
        profile_requests=len(profile.splitlines()),
        submission_valid=flag,
        submission_invalid_reasons=metadata.get("submission_invalid_reasons", []),
    )
    if role == "original":
        for key, m in [("raw", "raw"), ("bmk", "sibling")]:
            assert binding[key + "_member_sha256"] == c[m]["member_sha256"]
    return binding, profile


def get_blob(tid, col):
    if col == "profile_export_jsonl_gz":
        col = "coalesce(profile_export_jsonl_gz,(select string_agg(data,''::bytea order by part) from agentic_trace_profile_chunks where trace_replay_id=atr.id))"
    return bytes.fromhex(
        sql(
            f"select encode({col},'hex') from agentic_trace_replay atr where id={int(tid)}"
        ).decode()
    )


def ingest(c, role, ids, d):
    p = int(c["id"])
    newid = p if role == "original" else p + 9000000
    run = str(c["source_run"])
    merge = r.merge[run]
    fixture = d / "fixture"
    fixture.mkdir()
    binding, profile = inventory(c, role, ids, fixture)
    artifacts = d / "artifacts"
    app = r.W / ("base" if role == "original" else "app")
    env = {
        **os.environ,
        "GITHUB_TOKEN": "offline-fixture",
        "FIXTURE": str(fixture),
        "SOURCE_RUN_ID": run,
        "MERGE_RUN_ID": merge,
        "INGEST_RUN_ID": merge,
        "INGEST_REPO": r.REPO,
        "INGEST_RUN_ATTEMPT": str(r.inventory[merge]["metadata"]["run_attempt"]),
        "ARTIFACTS_PATH": str(artifacts),
        "INGEST_ARTIFACTS_PATH": str(artifacts),
        "INGEST_REQUIRE_POWER": "false",
        "INGEST_TRACE_WORKERS": "1",
        "INGEST_DATABASE_TARGET": "production",
        "DATABASE_WRITE_RECEIPT": "writes.json",
        "GPU_SAMPLE_BLOBS": "1",
        "SERVER_LOG_BLOCKS": "1",
    }
    assert sql(f"select count(*) from benchmark_results where id={newid}") == b"0"
    sql(
        f"select setval(pg_get_serial_sequence('benchmark_results','id'),{newid},false)"
    )
    for step in ("prepare-ci-artifacts", "ingest-ci-run"):
        proc = subprocess.run(
            [
                "bun",
                "--no-install",
                "--preload",
                str(r.D / "offline.ts"),
                str(app / "packages/db/src" / f"{step}.ts"),
            ],
            env=env,
            cwd=d,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=180,
        )
        if proc.returncode:
            raise RuntimeError(
                proc.stdout[-1800:].replace(os.environ["LOCAL_URL"], "$LOCAL_DB")
            )
    rec = r.load(d / "writes.json")
    assert rec["errors"] == [] and not (d / "unexpected-fetch.txt").exists()
    if role == "replacement":
        [dec] = rec["agenticSubmissions"]
        assert (
            dec["submission_valid"] is True
            and dec["decision"] == "written"
            and dec["sha256"] == binding["bmk_member_sha256"]
        )
    row = json.loads(
        sql(f"select to_jsonb(br) from benchmark_results br where id={newid}")
    )
    assert row["workflow_run_id"] == int(r.pop[str(p)]["workflow_run_id"])
    old = GOLD[role][str(p)]["false"]
    for k in (
        "conc",
        "benchmark_type",
        "isl",
        "osl",
        "offload_mode",
        "recipe_fingerprint",
        "image",
        "metrics",
    ):
        assert old[k] == row[k], (p, role, k)
    tid = row["trace_replay_id"]
    assert (
        tid is not None
        and gzip.decompress(get_blob(tid, "profile_export_jsonl_gz")) == profile
    )
    timeline = get_blob(tid, "request_timeline_gz")
    n = len(json.loads(gzip.decompress(timeline))["requests"])
    assert (
        int(sql(f"select request_count from agentic_trace_replay where id={tid}")) == n
    )
    assert (
        r.sha(timeline)
        == sql(
            f"select encode(request_timeline_sha256,'hex') from agentic_trace_replay where id={tid}"
        ).decode()
    )
    gpu = f"coalesce((select jsonb_agg(to_jsonb(g) order by series_id) from benchmark_result_gpu_metrics g where benchmark_result_id={newid}),'[]'::jsonb)"
    binding.update(
        local_id=newid,
        workflow_run_id=row["workflow_run_id"],
        config_id=row["config_id"],
        trace_replay_id=tid,
        server_log_id=row["server_log_id"],
        timeline_requests=n,
        timeline_sha256=r.sha(timeline),
        metrics_sha256=r.sha(r.encode(row["metrics"])),
        total_requests_completed=row["metrics"]["total_requests_completed"],
        tput_per_gpu=row["metrics"]["tput_per_gpu"],
        gpu_links=json.loads(sql(f"select {gpu}")),
    )
    sql(f"""begin; insert into lab.candidates(point_id,role,row_data,binding,gpu_links)
        select {p},'{role}',to_jsonb(br),{as_json(binding)},{gpu} from benchmark_results br where id={newid};
        {f"delete from benchmark_results where id={newid};" if role == "replacement" else ""}
        commit;""")
    return binding, rec


def main():
    check_lab()
    assert sql("select count(*) from benchmark_results") == b"0"
    data = subprocess.check_output(
        [sys.executable, "-B", str(CASE / "api/competitors.py"), "--sql"]
    )
    sql(data)
    sql("""create table lab.candidates(point_id bigint not null, role text not null check(role in ('original','replacement')),
               row_data jsonb not null, binding jsonb not null,gpu_links jsonb not null default '[]',
               primary key(point_id,role));""")
    bindings = []
    receipts = []
    for p, role, *ids in CANDIDATES:
        with tempfile.TemporaryDirectory(dir=r.W) as d:
            b, rec = ingest(MANIFEST[p], role, ids, Path(d))
            bindings.append(b)
            receipts.append({"point_id": p, "role": role, "receipt": rec})
            print(
                p,
                role,
                b["local_id"],
                b["trace_replay_id"],
                b["profile_requests"],
                flush=True,
            )
    sql(
        "select setval(pg_get_serial_sequence('benchmark_results','id'),(select max((row_data->>'id')::bigint) from lab.candidates))"
    )
    assert sql("select count(*) from benchmark_results") == b"575"
    assert (
        sql("""select count(*) from lab.candidates c join benchmark_results br on br.id=(c.row_data->>'id')::bigint
                  where c.role='original' and c.row_data=to_jsonb(br)""")
        == b"7"
    )
    from hydrate import hydrate

    bindings = hydrate(bindings)
    assert bindings == r.load(CASE / "seed/expected.json"), "candidate binding drift"
    out = Path(os.environ["OUTPUT"])
    r.save(out / "seed-bindings.json", bindings)
    r.save(out / "seed-receipts.json", receipts)


if __name__ == "__main__":
    sys.modules["prepare"] = sys.modules[__name__]
    main()
