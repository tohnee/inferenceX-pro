"""Verify retrieval coverage against inventories of both public sources. Offline, stdout JSON."""

import collections, gzip, json, pathlib, re

D = pathlib.Path(__file__).resolve().parent
B = D.parent / "backup"


def read(f):
    return (json.loads(l) for l in gzip.open(f))


bc = {
    a["artifact_id"]: a
    for a in read(B / "artifacts.jsonl.gz")
    if a["artifact_name"].startswith("agentic_")
}
runs = {
    int(p.name.split(".")[0]): json.load(gzip.open(p))
    for p in (D / "runs").glob("*.json.gz")
}
expected = {
    a["github_run_id"]
    for a in map(json.loads, (D.parent / "population/runs.jsonl").open())
    if a.get("source_repo") == "SemiAnalysisAI/InferenceX"
}
assert expected == set(runs)
gh = {
    a["id"]: a
    for arr in runs.values()
    for a in arr
    if a["name"].startswith("agentic_") and not a["expired"]
}
out = {
    "github_runs": len(runs),
    "github_catalog_all_types": sum(map(len, runs.values())),
    "github_available_raw": len(gh),
    "gcs_raw": len(bc),
    "same_artifact_ids_both_catalogs": len(set(gh) & set(bc)),
    "github_only": len(set(gh) - set(bc)),
    "union_size": len(gh.keys() | bc.keys()),
}
readids = {}
sigs = {}
for directory, catalog in ((D, gh), (B, bc)):
    ids = set()
    locations = collections.Counter()
    for a in read(directory / "summaries.jsonl.gz"):
        aid = a["artifact_id"]
        assert aid in catalog and a["status"] in ("ok", "member_missing")
        ids.add(aid)
        locations[a["status"]] += 1
        key = (aid, a.get("member"))
        val = (a["status"], a.get("member_sha256"))
        assert key not in sigs or sigs[key] == val
        sigs[key] = val
    readids[directory] = ids
    out[directory.name] = {"ids": len(ids), "outcomes": dict(sorted(locations.items()))}
assert readids[D] | readids[B] == set(bc) | set(gh)
out["read_via_both"] = len(readids[D] & readids[B])
out["unique_outcomes"] = dict(
    sorted(collections.Counter(s for s, h in sigs.values()).items())
)
print(json.dumps(out, indent=2))
