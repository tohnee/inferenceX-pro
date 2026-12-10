"""Check completed DB stages against independent values and identify first overwrite after enrichment."""

import argparse
import csv
import io
from pathlib import Path

from recompute import HERE, encode, load

MISSING = "[missing]"


def check(directory):
    rows = []
    summary = {}
    prior = load(HERE.parents[1] / "agentx-mixed-provenance/current/summary.json")[
        "same_source_metric_changes"
    ]
    for point, values in load(HERE / "values.json").items():
        old = load(directory / "before" / (point + "-repeat.json"))
        new = load(directory / "after" / (point + "-repeat.json"))
        assert new["aggregate"] == old["aggregate"]
        inp = load(HERE / "inputs.json")[point]
        raw = old["aggregate"]["request_metrics"]["latency"]
        for typ, k in [
            ("content", "itl"),
            ("content_inverse", "intvty"),
            ("explicit", "full_response_itl"),
        ]:
            for stat, x in inp[typ].items():
                assert round(x, 5) == raw[k]["p50" if stat == "median" else stat]

        def metrics(trial):
            return [s["row"]["metrics"] for s in trial["stages"]]

        a, b = metrics(old), metrics(new)
        assert len(a) == len(b) == 3
        assert a[0] == b[0] and a[1] == a[2] and b[0] == b[1] == b[2]
        changed = sorted(
            k
            for k in a[0].keys() | a[1].keys()
            if a[0].get(k, MISSING) != a[1].get(k, MISSING)
        )
        assert set(changed) == prior[point].keys() <= values.keys()
        for k, item in values.items():
            assert item["value"] == a[0][k], (point, k)
            for i in range(3):
                assert item["value"] == b[i][k]
            for stage in new["stages"][1:]:
                for evt in stage["events"]:
                    assert item["value"] == evt["new_state"]["metrics"][k]
        for k in changed:
            target = values[k]["value"]
            [evt] = old["stages"][1]["events"]
            assert evt["query"].strip().startswith("insert into benchmark_results")
            assert evt["old_state"]["metrics"][k] == target
            assert evt["new_state"]["metrics"].get(k, MISSING) == a[1].get(k, MISSING)
            assert [target, a[1].get(k)] == prior[point][k]
            enrichment = next(
                e
                for e in old["stages"][0]["events"]
                if e["new_state"]["metrics"].get(k, MISSING) == target
            )
            rows.append(
                dict(
                    point=point,
                    field=k,
                    policy=values[k]["policy"],
                    raw=values[k]["raw"],
                    first_enrichment_seq=enrichment["seq"],
                    reentry_overwrite_seq=evt["seq"],
                    expected=target,
                    before2=a[1].get(k, MISSING),
                    before3=a[2].get(k, MISSING),
                    after2=b[1][k],
                    after3=b[2][k],
                )
            )
        summary[point] = dict(
            verified=len(values),
            total=len(a[0]),
            not_recomputed=sorted(a[0].keys() - values.keys()),
            lost=sum(k not in a[1] for k in changed),
            shifted=sum(k in a[1] for k in changed),
            after_drift=0,
        )
    stream = io.StringIO(newline="")
    w = csv.DictWriter(stream, list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return {"drift.csv": stream.getvalue().encode(), "coverage.json": encode(summary)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("directory", nargs="?", type=Path, default=HERE.parent / "replay")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    for k, v in check(a.directory).items():
        if a.write:
            (HERE / k).write_bytes(v)
        else:
            assert (HERE / k).read_bytes() == v
    print(
        "all independent values match the first ingest; original drifts reproduced and all repeat writes verified"
    )
