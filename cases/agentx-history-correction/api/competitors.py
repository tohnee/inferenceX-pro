"""Recover 549 frozen GLM points plus all 26 points from two related runs; --sql seeds competitors only."""

import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "agentx-current-replay/frontier/public"
TARGETS = {"439242", "439301", "439555", "439560", "439567", "440062", "445010"}
CONFIG = [
    "hardware",
    "framework",
    "model",
    "precision",
    "spec_method",
    "disagg",
    "is_multinode",
    "prefill_tp",
    "prefill_ep",
    "prefill_dp_attention",
    "prefill_num_workers",
    "decode_tp",
    "decode_ep",
    "decode_dp_attention",
    "decode_num_workers",
    "num_prefill_gpu",
    "num_decode_gpu",
]


def metadata():
    return json.loads((BASE / "http.json").read_text())


def read(path):
    h = metadata()["responses"][path]["sha256"]
    data = gzip.decompress((BASE / (h + ".json.gz")).read_bytes())
    assert hashlib.sha256(data).hexdigest() == h
    return json.loads(data)


def load():
    m = metadata()
    rows = {r["id"]: r for r in read(m["history"])}
    for url in m["responses"]:
        if url.startswith("/api/v1/benchmarks?"):
            for r in read(url):
                if r["benchmark_type"] == "agentic_traces":
                    assert r["id"] in rows
                    rows[r["id"]] = r
    assert len(rows) == 549 and len({r["workflow_run_id"] for r in rows.values()}) == 75
    extra = BASE.parents[2] / "agentx-validity-history/population/points.jsonl"
    with extra.open() as f:
        for r in map(json.loads, f):
            if r["workflow_run_id"] in ("2295", "2649"):
                assert r["id"] not in rows
                rows[r["id"]] = r
    opts = json.loads((BASE / "anonymous-runs.json").read_text())
    w = {}
    for r in rows.values():
        k = r["workflow_run_id"]
        m = re.fullmatch(r"(.*?/runs/(\d+))/attempts/(\d+)", r["run_url"] or "")
        data = (
            {"html_url": m[1], "github_run_id": m[2], "run_attempt": m[3]}
            if m
            else opts[k]
        )
        w[k] = {
            **data,
            "id": k,
            "date": r["date"],
            "name": "correction-lab",
            "conclusion": "published",
            "created_at": r["run_started_at"] or r["date"],
            "run_started_at": r["run_started_at"],
            "append_only": False,
        }
    assert (len(rows), len(w)) == (575, 77)
    return list(rows.values()), list(w.values())


def seed():
    rows, runs = load()
    cfg = {}
    bench = []
    for r in rows:
        k = tuple(r[t] for t in CONFIG)
        if k not in cfg:
            cfg[k] = {"id": len(cfg) + 1, **dict(zip(CONFIG, k))}
        if r["id"] not in TARGETS:
            bench.append(dict(config_id=cfg[k]["id"], **r))
    assert len(bench) == 568
    print("""BEGIN;
DO $$ BEGIN
  IF current_database()<>'history_lab' OR to_regclass('lab.guard') IS NULL
     OR EXISTS(SELECT 1 FROM public.workflow_runs) OR EXISTS(SELECT 1 FROM public.configs)
  THEN RAISE EXCEPTION 'requires empty local history lab'; END IF;
END $$;""")
    for name, table in [
        ("configs", list(cfg.values())),
        ("workflow_runs", runs),
        ("benchmark_results", bench),
    ]:
        raw = json.dumps(table, separators=(",", ":"))
        assert "$data$" not in raw
        print(
            f"INSERT INTO {name} SELECT * FROM jsonb_populate_recordset(NULL::{name},$data${raw}$data$::jsonb);"
        )
        print(
            f"SELECT setval(pg_get_serial_sequence('{name}', 'id'),max(id)) FROM {name};"
        )
    print("COMMIT;")


if __name__ == "__main__":
    if sys.argv[1:] == ["--sql"]:
        seed()
    else:
        rows, runs = load()
        print(json.dumps({"rows": rows, "workflows": runs}))
