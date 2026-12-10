"""Audit every request in the actual active #445010 trace before/after correction."""

import gzip, json, os, sys, zipfile
from pathlib import Path
from timeline import build

if sys.argv[1:2] == ["--check"]:
    os.environ.setdefault("WORK", "/tmp")
import prepare as q

BINDINGS = q.r.load(q.CASE / "seed/expected.json")
STAGES = {
    "before": "original",
    "rollback": "original",
    "after": "replacement",
    "idempotent": "replacement",
}


def record(b, observed=None):
    role = b["role"]
    path = q.CASE / b["profile_zip_path"]
    assert q.r.sha(path.read_bytes()) == b["profile_zip_sha256"]
    with zipfile.ZipFile(path) as z:
        profile = z.read(b["profile_member"])
    assert q.r.sha(profile) == b["profile_member_sha256"]
    raw = list(map(json.loads, profile.splitlines()))
    timeline, order = build(profile)
    assert len(timeline["requests"]) == len(raw) == b["timeline_requests"]
    if observed is not None:
        db_profile, compressed = observed
        assert db_profile == profile
        assert json.loads(gzip.decompress(compressed)) == timeline
        assert q.r.sha(compressed) == b["timeline_sha256"]
    counts = {
        "warmup_success": 0,
        "warmup_error": 0,
        "profiling_success": 0,
        "profiling_error": 0,
    }
    rows = []
    req_ids = set()
    for j, (req, i) in enumerate(zip(timeline["requests"], order, strict=True)):
        rec = raw[i - 1]
        m = rec["metadata"]
        error = bool(rec.get("error"))
        k = m["benchmark_phase"] + ("_error" if error else "_success")
        counts[k] += 1
        assert (req["ttftMs"] is not None) == (not error)
        assert not req["cancelled"]
        assert m["x_request_id"] not in req_ids
        req_ids.add(m["x_request_id"])
        rows.append(
            dict(
                profile_line=i,
                timeline_index=j,
                request_id=m["x_request_id"],
                error=error,
                successful_profiling=not error and req["phase"] == "profiling",
                request=req,
            )
        )
    assert list(counts.values()) == (
        [53, 212, 1, 23] if role == "original" else [53, 212, 2543, 8]
    )
    assert counts["profiling_success"] == b["total_requests_completed"]
    payload = b"\n".join(map(q.r.encode, rows)) + b"\n"
    result = dict(
        role=role,
        id=b["local_id"],
        original_id=445010,
        trace_replay_id=b["trace_replay_id"],
        raw_artifact_id=b["raw_artifact_id"],
        submission_valid=b["submission_valid"],
        submission_invalid_reasons=b["submission_invalid_reasons"],
        tput_per_gpu=b["tput_per_gpu"],
        profile_member_sha256=b["profile_member_sha256"],
        requests=len(rows),
        unique_request_ids=len(req_ids),
        per_request_cancelled=0,
        counts=counts,
        completed=b["total_requests_completed"],
        timeline_sha256=b["timeline_sha256"],
        timeline_canonical_sha256=q.r.sha(q.r.encode(timeline)),
        timeline_version=timeline["version"],
        timeline_span_seconds=timeline["durationS"],
        ledger_sha256=q.r.sha(payload),
        ledger=f"trace-requests-{role}.jsonl.gz",
    )
    return result, payload


def select(stage):
    return next(
        b for b in BINDINGS if b["point_id"] == 445010 and b["role"] == STAGES[stage]
    )


def capture(stage):
    q.check_lab()
    b = select(stage)
    live = q.sql("""select to_jsonb(br) from benchmark_results br
      where id in (445010,9445010) order by id""")
    row = json.loads(live)
    assert row["id"] == b["local_id"] and row["trace_replay_id"] == b["trace_replay_id"]
    assert q.r.sha(q.r.encode(row["metrics"])) == b["metrics_sha256"]
    tid = row["trace_replay_id"]
    prof = gzip.decompress(q.get_blob(tid, "profile_export_jsonl_gz"))
    info, rows = record(b, (prof, q.get_blob(tid, "request_timeline_gz")))
    out = Path(os.environ["OUTPUT"])
    q.r.save(out / f"trace-{stage}.json", info)
    f = out / info["ledger"]
    if f.exists():
        assert gzip.decompress(f.read_bytes()) == rows
    else:
        f.write_bytes(gzip.compress(rows, mtime=0))
    print(
        stage,
        info["id"],
        info["requests"],
        "timeline rows,",
        info["completed"],
        "completed",
    )


def check(folder):
    sets = {}
    for stage in STAGES:
        info, rows = record(select(stage))
        assert info == q.r.load(folder / f"trace-{stage}.json")
        assert rows == gzip.decompress((folder / info["ledger"]).read_bytes())
        sets[info["role"]] = {json.loads(r)["request_id"] for r in rows.splitlines()}
    assert sets["original"].isdisjoint(sets["replacement"])
    print("four database trace observations match the two archived profiles exactly")


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        check(Path(sys.argv[2]))
    else:
        capture(sys.argv[1])
