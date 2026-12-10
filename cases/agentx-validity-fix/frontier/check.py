"""Regression expectations for real chart GET projections of both targets."""

import argparse, gzip, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BEFORE = ROOT.parents[1] / "agentx-current-replay/frontier"


def inspect(path):
    return json.loads((path / "outcomes.json").read_text()), json.loads(
        gzip.decompress((path / "projections.json.gz").read_bytes())
    )


def check(path):
    m, s = inspect(path)
    old, arch = inspect(BEFORE)
    assert (m["sources"], m["workflows"], m["baselineChecks"]) == (549, 75, 30)
    failures = []
    for id in ["439301", "440062"]:
        pre = old["targets"][id]["scenarios"]
        post = m["targets"][id]["scenarios"]
        assert post["public"]["projection"] == pre["public"]["projection"]
        for mode in ["database", "regenerated", "selectedRuns"]:
            for state in ["false", "true", "missing"]:
                key = f"{mode}/{state}"
                q = post[key]
                views = s[q["projection"]]
                ref = arch[pre[key]["projection"]]
                expected = state != "false"
                if mode == "selectedRuns" and id == "440062":
                    # Selected valid retry has its own identity, independently of old marker.
                    expected = False
                    assert q["selected"][3] == 1046 and q["selected"][-2:] == [
                        74.29420505200595,
                        9651.09687,
                    ]
                    assert any(
                        p["id"] == q["selected"][0]
                        for p in views["historical-front"]["points"]
                    )
                if mode != "selectedRuns":
                    assert any(p["id"] == id for p in ref["historical-front"]["points"])
                for view in [
                    "historical-rows",
                    "historical-all",
                    "historical-front",
                    "historical-model-throughput",
                    "historical-api-defaults",
                    "run-rows",
                    "run-front",
                    "latest-rows",
                    "latest-front",
                ]:
                    v = views[view]
                    exists = (
                        id in v
                        if isinstance(v, list)
                        else any(p["id"] == id for p in v["points"])
                    )
                    expected_here = expected and not view.startswith("latest")
                    if expected_here != exists:
                        failures.append(
                            f"#{id} {key} {view} expected {expected_here}, got {exists}"
                        )
                # Compare the entire dual-filter frontier and every live snapshot, not only the target ID.
                original_front = ref["historical-front"]["points"]
                if state == "false":
                    desired = [r for r in original_front if r["id"] != id]
                else:
                    desired = original_front
                if views["historical-front"]["points"] != desired:
                    failures.append(
                        f"#{id} {key} unexpected change to the dual-filter front"
                    )
                for view in [k for k in ref if k.startswith("latest-")]:
                    assert views[view] == ref[view], (id, key, view)
                if state == "false" and mode != "selectedRuns":
                    if q["selected"] is not None:
                        failures.append(f"#{id} {key} original was written")
                if state != "false" and mode != "selectedRuns":
                    assert q["selected"] == pre[key]["selected"]
    if failures:
        raise AssertionError("\n" + "\n".join(failures))
    case = m["targets"]["440062"]["scenarios"]
    expected = {
        "public": 1168536.659,
        "database/false": 1146848.470,
        "selectedRuns/false": 1183728.576,
    }
    for key, score in expected.items():
        pts = s[case[key]["projection"]]["historical-all"]["points"]
        for hw, wanted in [("mi355x_atom", score), ("mi355x_sglang", 780849.841)]:
            best = 0
            area = 0.0
            for pt in sorted(
                [p for p in pts if p["hwKey"] == hw], key=lambda p: -p["x"]
            ):
                enters = pt["y"] > best
                assert enters == pt["frontier"]
                if enters:
                    area += pt["x"] * (pt["y"] - best)
                    best = pt["y"]
            assert round(area, 3) == wanted, (key, hw, area)
    print(
        "OK 2 targets × 3 methods × 3 marker states. Checked SQL membership, chart/filter visibility, and replacement identity."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("path", type=Path, nargs="?", default=ROOT)
    check(p.parse_args().path)
