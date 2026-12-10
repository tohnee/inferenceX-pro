"""Cross-check a staged historical row against the independently frozen artifact catalog."""

import hashlib
import json
import zipfile
from pathlib import Path

OLD = Path(__file__).resolve().parents[2] / "agentx-current-replay"
CATALOG = json.loads((OLD / "pipeline/provenance.json").read_text())
ORIGINAL = {439242, 439301, 439555, 439560, 439567, 440062, 445010}
REPLACE = {439242, 440062, 445010}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_candidate(point_id, role, e):
    replace = role == "replacement"
    require(
        role in ("original", "replacement")
        and point_id in (REPLACE if replace else ORIGINAL),
        "unexpected candidate",
    )
    p = CATALOG[str(point_id)]
    expected = p["selected_raw_id" if replace else "original_raw_id"]
    (c,) = [c for c in p["candidates"] if c["raw"]["id"] == expected]
    b = e["binding"]
    require(e["id"] == point_id + (9000000 if replace else 0), "bad point ID")
    require(
        int(e["github_run_id"]) == int(b["source_run_id"]) == p["run"], "bad source run"
    )
    require(int(e["run_attempt"]) == p["workflow_run_attempt"], "bad workflow attempt")
    loaded = []
    for tag, k in [("raw", "raw"), ("bmk", "aggregate")]:
        a = c[k]
        f = OLD / a["path"]
        require(int(b[tag + "_artifact_id"]) == a["id"], "bad " + tag + " artifact ID")
        require(
            sha(f.read_bytes()) == a["sha256"] == b[tag + "_zip_sha256"],
            "bad " + tag + " ZIP",
        )
        with zipfile.ZipFile(f) as z:
            member = z.read(a["member"])
        require(
            sha(member) == a["member_sha256"] == b[tag + "_member_sha256"],
            "bad " + tag + " member",
        )
        loaded.append(json.loads(member))
    summary, agg = loaded
    if isinstance(agg, list):
        (agg,) = [a for a in agg if a.get("conc") == p["slot"]["conc"]]
    m = summary["metadata"]
    require(
        m["submission_valid"] is replace and b["submission_valid"] is replace,
        "bad raw validity",
    )
    require(
        (m.get("submission_invalid_reasons") or []) == b["submission_invalid_reasons"],
        "bad raw reasons",
    )
    for key in ("conc", "recipe_fingerprint"):
        require(e["slot"][key] == agg.get(key) == p["slot"][key], "bad slot " + key)
    require(
        e["completed"]
        == summary["request_count"]["avg"]
        == agg["num_requests_successful"]
        == c["completed"],
        "request count mismatch",
    )
    require(
        e["tput"]
        == c["tput_per_gpu"]
        == agg["request_metrics"]["throughput"]["per_gpu"]["total_tput_tps"],
        "throughput mismatch",
    )
    require(
        e["median_ttft"] == agg["request_metrics"]["latency"]["ttft"]["p50"],
        "TTFT mismatch",
    )


def verify_plan(plan):
    entries = plan["entries"]
    require(
        len(entries) == len(ORIGINAL) and {r["point_id"] for r in entries} == ORIGINAL,
        "target set mismatch",
    )
    for row in entries:
        id_ = row["point_id"]
        require(
            row["action"] == ("replace" if id_ in REPLACE else "withdraw"),
            "action mismatch",
        )
        verify_candidate(id_, "original", row["original"])
        if id_ in REPLACE:
            verify_candidate(id_, "replacement", row["replacement"])
            require(
                row["original"]["slot"] == row["replacement"]["slot"],
                "replacement slot mismatch",
            )
        else:
            require(row["replacement"] is None, "unexpected replacement")


def verify_payload(sample, expected):
    import base64
    import gzip

    binding = sample["binding"]
    # The catalog separates a mixed historical performance source from its trace source.
    for field in (
        "point_id",
        "role",
        "profile_artifact_id",
        "profile_zip_sha256",
        "profile_member_sha256",
        "metrics_sha256",
        "timeline_sha256",
        "profile_requests",
        "timeline_requests",
        "server_logs_artifact_id",
        "server_logs_zip_sha256",
    ):
        require(binding.get(field) == expected.get(field), "unexpected " + field)
    raw = base64.b64decode(sample["profile"])
    plain = gzip.decompress(raw)
    require(sha(plain) == expected["profile_member_sha256"], "profile SHA mismatch")
    require(
        sample["timeline_sha256"] == expected["timeline_sha256"],
        "timeline SHA mismatch",
    )
    encoded = json.dumps(
        sample["metrics"],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    require(sha(encoded) == expected["metrics_sha256"], "metrics SHA mismatch")
    path = Path(__file__).resolve().parents[1] / expected["profile_zip_path"]
    require(
        sha(path.read_bytes()) == expected["profile_zip_sha256"],
        "profile ZIP SHA mismatch",
    )
    with zipfile.ZipFile(path) as z:
        require(plain == z.read(expected["profile_member"]), "profile bytes mismatch")
