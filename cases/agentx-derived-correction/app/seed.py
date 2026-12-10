"""Print SQL to seed frozen GLM and Kimi neighbors without the three replay slots."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
cases = HERE.parents[1]
sys.path.insert(0, str(cases / "agentx-history-correction/api"))
from competitors import CONFIG, load

population = cases / "agentx-validity-history/population"
ids = ("439242", "440062", "445010")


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
    return data, {
        k: workflows[k] for k in sorted({r["workflow_run_id"] for r in data.values()})
    }


def entries():
    rows, w = getrows()
    configs = {}
    bench = []
    for k, r in rows.items():
        key = tuple(r[name] for name in CONFIG)
        if key not in configs:
            configs[key] = {"id": len(configs) + 1, **dict(zip(CONFIG, key))}
        if str(k) not in ids:
            bench.append({**r, "config_id": configs[key]["id"]})
    assert len(bench) == 977
    return {
        "configs": list(configs.values()),
        "workflow_runs": list(w.values()),
        "benchmark_results": bench,
    }


def seed():
    tables = entries()
    print("BEGIN;")
    print("""DO $$ BEGIN
    IF current_database() <> 'derived_lab' OR inet_server_addr() IS NOT NULL AND inet_server_addr() NOT IN ('127.0.0.1'::inet,'::1'::inet)
       OR EXISTS (SELECT 1 FROM public.configs)
       OR EXISTS (SELECT 1 FROM public.workflow_runs)
       OR EXISTS (SELECT 1 FROM public.benchmark_results)
    THEN RAISE EXCEPTION 'needs an empty local sandbox'; END IF;
    END $$;""")
    for table, records in tables.items():
        raw = json.dumps(records, separators=(",", ":"))
        assert "$records$" not in raw
        print(
            f"INSERT INTO {table} SELECT * FROM jsonb_populate_recordset(NULL::{table}, $records${raw}$records$::jsonb);"
        )
        print(
            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'),max(id)) FROM {table};"
        )
    print("COMMIT;")


if __name__ == "__main__":
    if sys.argv[1:] == ["--sql"]:
        seed()
    else:
        print({k: len(v) for k, v in entries().items()})
