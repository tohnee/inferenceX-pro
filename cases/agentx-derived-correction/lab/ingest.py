"""Run each genuine valid retry through all three offline CI steps."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit

CASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ci",CASE.parent/"agentx-mixed-provenance/current/replay.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)
db = os.environ["PGDATABASE"]
local = urlsplit(os.environ["LOCAL_URL"])
assert local.hostname=="127.0.0.1" and local.port==int(os.environ["PGPORT"])
assert ci.W==Path(os.environ["PGHOST"]) and str(ci.W).startswith("/tmp/ixderived.")
assert db=="derived_lab" and ci.query(db,"show data_directory").decode()==str(ci.W/"pg")
stage = sys.argv[1]
assert stage in ("pristine","before","reingest")
old = CASE.parent / "agentx-ingest-idempotence/replay/before"
out = Path(os.environ["OUTPUT"])/"ingest"
out.mkdir(exist_ok=True)
for point in ci.IDS:
    if stage=="pristine":
        ci.query(db,f"SELECT setval(pg_get_serial_sequence('benchmark_results','id'),{int(point)},false)")
    before = ci.load(old/f"{point}-repeat.json")
    with tempfile.TemporaryDirectory(dir=ci.W) as folder:
        result = ci.run(db,point,"B","app" if stage=="reingest" else "previous",Path(folder))
    assert not any(result["exit_codes"].values()),result
    receipt,=result["receipt"]["agenticSubmissions"]
    assert receipt["decision"]=="written" and receipt["submission_valid"] is True
    ref=before["stages"][1 if stage=="before" else 0]["row"]
    current=ci.j(db,f"select to_jsonb(t) from benchmark_results t where id={int(point)}")
    assert current["metrics"]==ref["metrics"],point
    assert receipt["agentx_source_sha256"]==ref["agentx_source_sha256"]==current["agentx_source_sha256"]
    result["row"]=current
    ci.save(out/f"{stage}-{point}.json",result)
    print(stage,point,len(current["metrics"]),flush=True)
if stage=="pristine":
    ci.query(db,"SELECT setval(pg_get_serial_sequence('benchmark_results','id'),(SELECT max(id) from benchmark_results))")
