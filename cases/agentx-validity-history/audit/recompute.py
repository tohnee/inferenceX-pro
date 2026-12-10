"""Recompute terminal signal coverage from unmodified profile_export.jsonl members."""

import gzip, json, datetime, hashlib, sys, math
from pathlib import Path
import os

O = Path(os.environ.get("AUDIT_OUT", Path(__file__).resolve().parent))
from concurrent.futures import ThreadPoolExecutor

D = Path(__file__).resolve().parent
ROOT = D.parent
inputs = D / "requests"
inputs.mkdir(exist_ok=True)
online = "--online" in sys.argv
if online:
    sys.path.insert(0, str(ROOT / "backup"))
    from downloader import central, get_member

    inventory = {
        r["artifact_id"]: r
        for r in map(json.loads, gzip.open(ROOT / "backup/artifacts.jsonl.gz"))
    }


def compute(case):
    point = case["id"]
    a = case["raw"]
    meta = a["metadata"]
    if not meta.get("metric_duration_coverage"):
        return
    s = json.loads((ROOT / "matching/siblings" / a["file"]).read_bytes())
    expected = meta["metric_duration_coverage"][0]
    name = a["member"].replace("profile_export_aiperf.json", "profile_export.jsonl")
    dest = inputs / (str(point) + ".jsonl.gz")
    if not dest.exists():
        assert online
        art = inventory[a["artifact_id"]]
        m, o = next((m, o) for m, o in central(art) if m.filename == name)
        dest.write_bytes(gzip.compress(get_member(art, m, o), mtime=0))
    b = gzip.decompress(dest.read_bytes())
    tt = []
    itl = []
    count = 0
    for line in b.splitlines():
        r = json.loads(line)
        m = r["metadata"]
        vals = r["metrics"]
        if m["benchmark_phase"] != "profiling":
            continue
        count += 1
        if "time_to_first_token" in vals:
            t = vals["time_to_first_token"]
            assert t["unit"] == "ms"
            tt.append(m["request_start_ns"] + round(t["value"] * 1e6))
        if "inter_token_latency" in vals:
            itl.append(m["request_end_ns"])
    start = datetime.datetime.fromisoformat(s["start_time"]).replace(
        tzinfo=datetime.timezone.utc
    )
    origin = int(start.timestamp()) * 10**9 + start.microsecond * 1000
    duration = expected["expected_duration_seconds"] * 1e9
    ans = dict(
        id=point,
        artifact_id=a["artifact_id"],
        member=name,
        sha256=hashlib.sha256(b).hexdigest(),
        profiling_requests=count,
        phase_start_ns_from_microseconds=origin,
    )
    for key, x in [("ttft_ratio", tt), ("inter_token_latency_ratio", itl)]:
        actual = max(0, min(1, (max(x) - origin) / duration))
        delta = abs(actual - expected[key])
        assert delta < 1e-9, (point, key, actual, expected[key])
        ans[key] = dict(
            count=len(x),
            last_ns=max(x),
            computed=actual,
            recorded=expected[key],
            absolute_diff=delta,
            pass_threshold=actual >= expected["required_ratio"],
        )
    assert not all(
        ans[k]["pass_threshold"] for k in ("ttft_ratio", "inter_token_latency_ratio")
    )
    return ans


with ThreadPoolExecutor(5) as pool:
    out = list(
        filter(
            None,
            pool.map(
                compute,
                json.loads((ROOT / "matching/siblings/manifest.json").read_bytes()),
            ),
        )
    )
assert len(out) == 6
(O / "recomputed.json").write_text(json.dumps(out, indent=2) + "\n")
print("recomputed", len(out), "coverage failures")
