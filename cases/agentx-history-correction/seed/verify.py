"""Offline verification of inventory identities, raw and public trajectory sources."""

import json
import os
import zipfile
from collections import defaultdict

os.environ.setdefault("WORK", "/tmp")
import prepare as q
import hydrate as h
from timeline import build


def main():
    if not __debug__:
        raise SystemExit("assertions required")
    bindings = q.r.load(q.CASE / "seed/expected.json")
    logs = q.r.load(q.CASE / "seed/server-logs.json")
    hits = defaultdict(list)
    raw_profiles = {}
    for b in bindings:
        p = b["point_id"]
        role = b["role"]
        ids = next(x[2:] for x in q.CANDIDATES if x[:2] == (p, role))
        inv = {a["id"]: a for a in q.r.inventory[str(b["source_run_id"])]["artifacts"]}
        assert ids[:2] == (b["raw_artifact_id"], b["bmk_artifact_id"])
        for typ in ("raw", "profile", "bmk", "server_logs"):
            a = inv[b[typ + "_artifact_id"]]
            arc = q.r.original(
                a
            )  # checks full ZIP against independent inventory digest
            assert (q.CASE / b[typ + "_zip_path"]).resolve() == arc.resolve()
            assert b[typ + "_zip_sha256"] == a["digest"][7:]
            with zipfile.ZipFile(arc) as z:
                if typ == "server_logs":
                    v = z.read(
                        "results/benchmark.log" if p == 445010 else "results/server.log"
                    )
                    digest = q.r.sha(v)
                    assert digest == b["server_log_primary_sha256"]
                    if role == "original":
                        assert (
                            digest == logs[str(p)]["sha256"]
                            and len(v) == logs[str(p)]["bytes"]
                        )
                    continue
                data = z.read(b[typ + "_member"])
                assert q.r.sha(data) == b[typ + "_member_sha256"]
                if typ == "raw":
                    meta = json.loads(data)["metadata"]
                    assert (
                        meta["submission_valid"]
                        is b["submission_valid"]
                        is (role == "replacement")
                    )
                    assert (
                        meta.get("submission_invalid_reasons", [])
                        == b["submission_invalid_reasons"]
                    )
                    raw = z.read(q.PROFILE)
                    assert q.r.sha(raw) == b["aggregate_paired_profile_sha256"]
                    timeline, _ = build(raw)
                    raw_profiles[p, role] = len(timeline["requests"])
                    assert (
                        len(timeline["requests"])
                        == b["aggregate_paired_profile_requests"]
                        == len(raw.splitlines())
                    )
                    if timeline == h.get(h.urls(str(p))[1]):
                        hits[p].append((role, a["id"]))
                elif typ == "bmk":
                    agg = json.loads(data)
                    if isinstance(agg, list):
                        [agg] = agg
                    assert (
                        agg["num_requests_successful"] == b["total_requests_completed"]
                    )
                    assert (
                        agg["request_metrics"]["throughput"]["per_gpu"][
                            "total_tput_tps"
                        ]
                        == b["tput_per_gpu"]
                    )
    assert len(raw_profiles) == 10 and sum(raw_profiles.values()) == 7493
    for b in bindings:
        if b["role"] == "original":
            assert hits[b["point_id"]] == [
                (b["profile_source_role"], b["profile_artifact_id"])
            ]
    assert {p for p, [(role, _)] in hits.items() if role == "replacement"} == {
        439242,
        440062,
    }
    print(
        "10 independent profiles, 7,493 raw requests; 7 exact public matches, including 2 cross-attempt links"
    )


if __name__ == "__main__":
    main()
