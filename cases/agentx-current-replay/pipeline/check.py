"""Verify all 72 PostgreSQL trial records, ZIP inputs and strict triplet equivalence."""

import hashlib, json, sys, collections
from pathlib import Path

D = Path(__file__).resolve().parent
C = D.parent
OLD = C.parent / "agentx-validity-history"
out = Path(sys.argv[1]) if len(sys.argv) > 1 else D


def load(p):
    return json.loads(p.read_bytes())


def sha(v):
    return hashlib.sha256(v).hexdigest()


states = {"true", "false", "missing"}
points = {"439242", "439301", "439555", "439560", "439567", "440062", "445010"}
lost = {"439242", "440062", "445010"}
trials = load(out / "trials.json")
assert len(trials) == 72, len(trials)
groups = collections.defaultdict(dict)
counts = collections.Counter()
for x in trials:
    p = x["id"]
    state = x["state"]
    mode = x["mode"]
    s = groups[mode, p]
    assert state in states and state not in s
    s[state] = x
    assert p in points
    if mode in ("database", "regenerated", "selected"):
        assert (
            x["match"]
            and x["visible_history"]
            and x["visible_latest"]
            and not x["flag_in_metrics"]
        )
        assert x["matches_historical_values"] == (mode != "selected" or p not in lost)
        assert all(code == 0 for code in x["stages"].values()), (mode, p, x["stages"])
        assert x["ingest_status"] == "succeeded" and x["write_errors"] == 0
    else:
        assert p == "439301" and not x["match"] and x["stored"] == 0
        if mode == "require-power":
            assert (
                x["stages"]["prepare-ci-artifacts"] == 1
                and "sweep manifest missing" in x["prepare-ci-artifacts_error"]
            )
        else:
            assert x["stages"]["ingest-ci-run"] == 0
    counts[mode] += 1
for (mode, p), g in groups.items():
    assert set(g) == states and len({v["summary_sha256"] for v in g.values()}) == 3
    assert len({v["summary_except_flag_sha256"] for v in g.values()}) == 1
    assert len({v.get("metrics_sha256") for v in g.values()}) == 1
    for name in [mode] + (["selectedRuns"] if mode == "selected" else []):
        data = load(out / (name + ".json"))[p]
        assert data["true"] == data["false"] == data["missing"], (name, p)
        if out.resolve() != D.resolve():
            assert data == load(D / (name + ".json"))[p], (name, p, "snapshot changed")
    row = load(out / (mode + ".json"))[p]["false"]
    if row:
        assert (
            sha(
                json.dumps(
                    row["metrics"],
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ).encode()
            )
            == g["false"]["metrics_sha256"]
        )
assert counts == dict(
    database=21,
    regenerated=21,
    selected=21,
    **{"require-power": 3, "zero-success": 3, "outcome-failed": 3},
)
archives = set()
for inv in [D / "inventory.json", C / "retry/inventory.json"]:
    for run, info in load(inv).items():
        for a in info.get("artifacts", []):
            n = str(a["id"]) + ".zip"
            for folder in (
                D / "archives",
                C / "upstream/archives",
                C / "retry/archives",
                OLD / "matching/siblings",
                OLD / "publication/439242",
            ):
                f = folder / n
                if f.exists():
                    break
            assert f.exists() and "sha256:" + sha(f.read_bytes()) == a["digest"], n
            archives.add(a["id"])
assert len(archives) == 209
print(
    json.dumps(
        dict(
            postgres_trials=counts,
            unique_original_zips=len(archives),
            equal_triplet_groups=len(groups),
            surviving_original=sorted(points - lost),
            replaced=sorted(lost),
        ),
        indent=2,
    )
)
