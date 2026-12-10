"""Seed one actual workflow plus the other 29 released benchmark rows."""
import gzip
import json
from inputs import CASE, MANIFEST

def sql():
    rows = json.load(gzip.open(CASE/"evidence/public-benchmarks.json.gz"))
    assert len(rows)==33 and {r["workflow_run_id"] for r in rows}=={"2728"}
    cols = ("hardware framework model precision spec_method disagg is_multinode prefill_tp prefill_ep "
            "prefill_dp_attention prefill_num_workers decode_tp decode_ep decode_dp_attention decode_num_workers "
            "num_prefill_gpu num_decode_gpu").split()
    configs, others = {}, []
    for r in rows:
        key = tuple(r[k] for k in cols)
        if key not in configs:
            configs[key] = {"id":len(configs)+1, **dict(zip(cols,key))}
        if r["id"] not in MANIFEST:
            others.append({**r,"config_id":configs[key]["id"]})
    flow = rows[0]
    run = dict(id=2728, github_run_id=38580932618, run_attempt=1, name="Run Sweep", status="completed",
               conclusion="success", date=flow["date"],created_at=flow["run_started_at"],
               run_started_at=flow["run_started_at"], html_url=flow["run_url"].split("/attempts")[0],append_only=False)
    print("BEGIN;")
    print("""DO $$ BEGIN IF current_database() NOT IN ('cache_base','cache_fixed','cache_unknown')
    OR EXISTS(SELECT 1 FROM benchmark_results) THEN RAISE EXCEPTION 'expected new local lab'; END IF; END $$;""")
    for tab, records in (("workflow_runs",[run]),("configs",list(configs.values())),("benchmark_results",others)):
        val=json.dumps(records,separators=(",",":"));assert "$rows$" not in val
        print("INSERT INTO " + tab + " SELECT * FROM jsonb_populate_recordset(null::" + tab + ", $rows$" + val + "$rows$::jsonb);" )
        print(f"SELECT setval(pg_get_serial_sequence('{tab}','id'),max(id)) FROM {tab};")
    print("COMMIT;")

if __name__=="__main__":
    sql()
