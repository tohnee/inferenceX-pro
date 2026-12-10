"""核查未匹配点是否在来源运行中有可进一步检查的日志 ZIP。"""

import collections, datetime, gzip, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def rows(p):
    with (gzip.open if p.suffix == ".gz" else open)(p, "rt") as f:
        return list(map(json.loads, f))


d = ROOT / "supplemental"
gcs = rows(d / "gcs.jsonl.gz")
starts = ("multinode_server_logs_", "server_logs_")
assert all(a["artifact_name"].startswith(starts) for a in gcs)
daily = dict(s.split() for s in (d / "daily-counts.txt").read_text().splitlines())
dates = collections.Counter(a["date"] for a in gcs)
days = [
    str(datetime.date(2026, 7, 25) + datetime.timedelta(days=i)) for i in range(134)
]
assert sorted(daily) == days and all(dates[dt] == int(daily[dt]) for dt in days)
all_files = list((ROOT / "acquisition/runs").glob("*.json.gz"))
gh = []
for p in all_files:
    for a in json.loads(gzip.decompress(p.read_bytes())):
        if a["name"].startswith(starts):
            gh.append(
                {
                    "run_id": int(a["workflow_run"]["id"]),
                    "artifact_id": a["id"],
                    "artifact_name": a["name"],
                    "expired": a["expired"],
                }
            )
total = gcs + [a for a in gh if not a["expired"]]
by_run = collections.Counter(a["run_id"] for a in total)
not_matched = rows(ROOT / "matching/unavailable.jsonl.gz")
pending = [r for r in not_matched if r.get("github_run_id") in by_run]
physical = rows(ROOT / "population/points.jsonl")
choose = lambda id: [
    r for r in physical if "/runs/" + str(id) + "/" in (r["run_url"] or "")
]
same = choose(32180077157)
assert len(same) == 13
comparison = choose(32424103771)
assert len(comparison) == 13
checks = []
for point in same:
    siblings = [
        r
        for r in comparison
        if r["recipe_fingerprint"] == point["recipe_fingerprint"]
        and r["conc"] == point["conc"]
    ]
    checks.append(
        {
            "id": point["id"],
            "conc": point["conc"],
            "fingerprint": point["recipe_fingerprint"],
            "ttft_s": point["metrics"]["p90_ttft"],
            "similar": [
                {k: r[k] for k in ("id", "date")} | {"ttft_s": r["metrics"]["p90_ttft"]}
                for r in siblings
            ],
        }
    )
    assert all(
        r["metrics"]["p90_ttft"] != point["metrics"]["p90_ttft"] for r in siblings
    )
prefixes = {r["recipe_fingerprint"][:16] for r in same}
primary = rows(ROOT / "backup/artifacts.jsonl.gz")
lookalike = {
    r["run_id"] for r in primary if any(s in r["artifact_name"] for s in prefixes)
}
assert lookalike == {32424103771}
gh_missing = json.loads(
    gzip.decompress((ROOT / "acquisition/runs/32180077157.json.gz").read_bytes())
)
assert len(gh_missing) == 0
summary = {
    "missing": len(not_matched),
    "missing_with_candidate_count": len(pending),
    "missing_with_candidates": [x["id"] for x in pending],
    "gcs_dates": len(days),
    "start": days[0],
    "end": days[-1],
    "gcs_artifacts": len(gcs),
    "gcs_runs": len(dates) and len({a["run_id"] for a in gcs}),
    "gcs_first": min(dates),
    "gcs_last": max(dates),
    "github_lists": len(all_files),
    "github_artifacts": len(gh),
    "github_active": sum(not a["expired"] for a in gh),
    "unique_live_artifact_ids": len({a["artifact_id"] for a in total}),
    "missing_run": 32180077157,
    "github_missing_run_artifact_count": len(gh_missing),
    "gcs_missing_run_log_count": by_run[32180077157],
    "shared_fingerprint_runs": sorted(lookalike),
    "pairs_with_equal_conc_and_fingerprint": sum(len(a["similar"]) for a in checks),
    "equal_ttft_pairs": 0,
    "distinct_from_neighbor": checks,
}
print(json.dumps(summary, indent=2))
