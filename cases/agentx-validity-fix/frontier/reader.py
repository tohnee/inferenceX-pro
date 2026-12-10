"""Compute exact set differences against the previously frozen real GET baseline."""

import csv, json, sys
from pathlib import Path
from check import ROOT, BEFORE, inspect

out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
before, pre = inspect(BEFORE)
after, post = inspect(out)
curves = {
    k: {
        name: res
        for name, res in d.items()
        if name.endswith("-front") or name.endswith("-all") or name.endswith("-rows")
    }
    for k, d in {**pre, **post}.items()
}
payload = {"curves": {}, "targets": {}, "snapshotDate": before["snapshotDate"]}
rows = []
changes = {}


def ids(x):
    return set(x) if isinstance(x, list) else {p["id"] for p in x["points"]}


def join(x):
    return " ".join(sorted(x))


for id, t in after["targets"].items():
    data = {"historicalDate": t["historicalDate"], "scenarios": {}}
    payload["targets"][id] = data
    changes[id] = {}
    for key, exp in t["scenarios"].items():
        if key == "public":
            continue
        baseline = before["targets"][id]["scenarios"][key]
        for k, v in [("before", baseline), ("after", exp)]:
            data["scenarios"][k + "/" + key] = {
                name: v[name]
                for name in ("projection", "sameMeasurement", "selected", "runPoints")
            }
            payload["curves"][v["projection"]] = curves[v["projection"]]
        old = pre[baseline["projection"]]
        new = post[exp["projection"]]
        diff = {}
        for view in new:
            a, b = ids(old[view]), ids(new[view])
            diff[view] = dict(
                before=sorted(a),
                after=sorted(b),
                removed=sorted(a - b),
                added=sorted(b - a),
            )
        changes[id][key] = diff
        m, f = key.split("/")
        a, b = diff["historical-front"]["before"], diff["historical-front"]["after"]
        rows.append(
            {
                "点ID": id,
                "输入": m,
                "标记": f,
                "前运行点数": baseline["runPoints"],
                "后运行点数": exp["runPoints"],
                "前SKU候选数": len(diff["historical-all"]["before"]),
                "后SKU候选数": len(diff["historical-all"]["after"]),
                "前双筛": join(a),
                "后双筛": join(b),
                "前沿退出": join(set(a) - set(b)),
                "前沿补位": join(set(b) - set(a)),
                "修复后原测量仍在前沿": id in b,
                "修复后槽位": ("无" if exp["selected"] is None else exp["selected"][0]),
            }
        )
with (out / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0])
    w.writeheader()
    w.writerows(rows)
import gzip

(out / "sets.json.gz").write_bytes(
    gzip.compress(json.dumps(changes, separators=(",", ":")).encode(), mtime=0)
)
src = (ROOT / "explore.template").read_text()
(out / "explore.html").write_text(
    src.replace(
        "@@DATA@@",
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
    )
)
