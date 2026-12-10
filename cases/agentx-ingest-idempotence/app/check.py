"""Compare all leaves of 972 official GET responses, per scope and revision."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path

from strict import P, S, losses

HERE = Path(__file__).resolve().parent
DEFAULT = HERE / "evidence"
R = HERE.parent / "replay"
MISSING = "<absent>"
C = {
    "439242": (549, 34, 30, 5, 4, False, 832),
    "440062": (549, 1, 1, 17, 6, True, 1133),
    "445010": (431, 2, 2, 22, 8, True, 2816),
}


def read(f):
    return json.loads(f.read_text())


@lru_cache(None)
def get(d, h):
    b = gzip.decompress((d / "objects" / (h + ".json.gz")).read_bytes())
    assert hashlib.sha256(b).hexdigest() == h
    return json.loads(b)


def enum(m):
    return [(k, url, m["responses"][url]["sha256"]) for k, url in m["paths"].items()]


def batch(d, v, p, n, s):
    body = read(d / f"{v}-{p}-{n}-{s}.json")
    context = body["context"]
    assert context == dict(
        database=f"round_{v}_{p}_{n}",
        rows=C[p][0] if s == "cohort" else 1,
        reader="lab_reader",
        can_write=False,
    )
    assert len(body["paths"]) == len(body["responses"]) == 27
    assert all(a["status"] == 200 for a in body["responses"].values())
    return body, {k: get(d, h) for k, url, h in enum(body)}


def delta(a, b, path=""):
    if a == b:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            yield from delta(a.get(k, MISSING), b.get(k, MISSING), path + "/" + str(k))
    elif isinstance(a, list) and isinstance(b, list):
        for i in range(max(len(a), len(b))):
            yield from delta(
                a[i] if i < len(a) else MISSING,
                b[i] if i < len(b) else MISSING,
                path + "/" + str(i),
            )
    else:
        yield path, a, b


def single(r):
    [a] = [x for x in r if int(x["id"]) == 1]
    return a


def pts(view):
    return sorted(
        [
            {**p, "hardware_key": s["hwKey"]}
            for s in view["series"]
            for p in s["points"]
        ],
        key=lambda p: p["id"],
    )


def summarize(d, versions):
    states = []
    viewrows = []
    fields = []
    screens = []
    ref = {}
    objects = set()
    for v in versions:
        for p in P:
            stages = read(R / v / f"{p}-repeat.json")["stages"]
            size, changed, hchanged, alln, fn, onfront, timeline = C[p]
            for s in S:
                previous = None
                for n in (1, 2, 3):
                    key = dict(version=v, public_id=p, scope=s, round=n)
                    m, data = batch(d, v, p, n, s)
                    objects.update(h for k, url, h in enum(m))
                    if n == 1:
                        if (p, s) in ref:
                            assert ref[p, s] == data, (
                                p,
                                s,
                                list(delta(ref[p, s], data))[:3],
                            )
                        ref[p, s] = data
                    metrics = stages[n - 1]["row"]["metrics"]
                    for route in ["date", "run"]:
                        assert single(data[route])["metrics"] == metrics
                    hist = single(data["history"])["metrics"]
                    assert len(data["history"]) == (size if s == "cohort" else 1)
                    assert (
                        len(data["timeline"]["requests"])
                        == len(data["chart"]["requests"])
                        == timeline
                    )
                    for k, val in hist.items():
                        assert metrics[k] == val
                    for k in ["server_gpu_cache_hit_rate", "server_cpu_cache_hit_rate"]:
                        assert data["server"]["meta"][k] == metrics.get(k)
                    changes = {}
                    if previous:
                        for k, w in data.items():
                            dif = list(delta(previous[k], w))
                            for path, a, b in dif:
                                fields.append(
                                    dict(
                                        **key,
                                        route=k,
                                        json_path=path,
                                        prior=a,
                                        current=b,
                                    )
                                )
                            if dif:
                                changes[k] = len(dif)
                            if k in ("history", "run", "date"):
                                assert [
                                    r for r in previous[k] if int(r["id"]) != 1
                                ] == [r for r in w if int(r["id"]) != 1]
                        marked = v == "before" and n == 2
                        assert changes.get("run", 0) == (changed if marked else 0)
                        assert changes.get("history", 0) == (hchanged if marked else 0)
                        assert not set(changes) & {
                            "stats",
                            "normalized",
                            "chart",
                            "timeline",
                            "siblings",
                            "availability",
                            "date-ttft-all",
                            "date-e2e-all",
                        }
                        if marked:
                            assert len(changes) == (
                                (19 if s == "direct" else 8) if p == "439242" else 4
                            )
                        else:
                            assert not changes
                    panel = {}
                    for k, w in data.items():
                        if "series" not in w:
                            continue
                        points = pts(w)
                        t = next((x for x in points if int(x["id"]) == 1), {})
                        if previous:
                            old = pts(previous[k])
                            assert [r for r in old if int(r["id"]) != 1] == [
                                r for r in points if int(r["id"]) != 1
                            ]
                            assert [r["id"] for r in old] == [r["id"] for r in points]
                        viewrows.append(
                            dict(
                                **key,
                                label=k,
                                points=len(points),
                                visible=bool(t),
                                x=t.get("x"),
                                y=t.get("y"),
                                frontier=t.get("frontier"),
                                best_per_sku=t.get("bestPerSku"),
                                changed_leaves=changes.get(k, 0),
                                ids=" ".join(str(r["id"]) for r in points),
                            )
                        )
                        if s == "cohort" and k.startswith("latest-"):
                            assert not t
                        if k.endswith("-all") and ("-p75-" in k or "-p90-" in k):
                            frontids = {
                                x["id"]
                                for x in pts(data[k.removesuffix("all") + "front"])
                            }
                            panel[k.removesuffix("-all")] = [
                                dict(
                                    id=p if int(x["id"]) == 1 else str(x["id"]),
                                    x=x["x"],
                                    y=x["y"],
                                    selected=x["id"] in frontids,
                                    conc=x["concurrency"],
                                    group=x["hardware_key"],
                                )
                                for x in points
                            ]
                    q = panel["date-p90"]
                    t = next(x for x in q if x["id"] == p)
                    if s == "cohort":
                        assert (
                            len(q) == alln
                            and t["selected"] == onfront
                            and sum(r["selected"] for r in q) == fn
                        )
                    assert (
                        t["x"]
                        == 1 / metrics.get("p90_full_response_itl", metrics["p90_itl"])
                        and t["y"] == metrics["tput_per_gpu"]
                    )
                    row = dict(
                        **key,
                        model=m["spec"]["model"],
                        date=m["spec"]["date"],
                        sku=m["spec"]["hardware"],
                        candidates=len(q),
                        front=sum(x["selected"] for x in q),
                        visible=t["selected"],
                        x=t["x"],
                        y=t["y"],
                        gpu_hit=metrics.get("server_gpu_cache_hit_rate"),
                        cpu_hit=metrics.get("server_cpu_cache_hit_rate"),
                        n_metrics=len(metrics),
                        changed_run=changes.get("run", 0),
                        changed_history=changes.get("history", 0),
                        changed_urls=len(changes),
                    )
                    states.append(row)
                    if s == "cohort":
                        screens.append(
                            dict(**row, panel=panel, metrics=metrics, changes=changes)
                        )
                    previous = data
    assert {x.name for x in (d / "objects").glob("*.json.gz")} == {
        h + ".json.gz" for h in objects
    }
    assert len(losses(d, "before")) == 6
    if "after" in versions:
        assert not losses(d, "after")
    summary = dict(
        reads=len(states) * 27,
        manifests=len(states),
        views=len(viewrows),
        leaves_changed=len(fields),
        objects=len(objects),
        changed_requests=sum(x["changed_urls"] for x in states),
        before=losses(d, "before"),
        after=losses(d, "after") if "after" in versions else None,
    )
    return states, fields, viewrows, screens, summary


def csvstr(items):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=items[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(items)
    return buf.getvalue()


def check(d, write=False, partial=False):
    versions = ["before"] if partial else ["before", "after"]
    rows, fields, views, screens, summary = summarize(d, versions)
    print(
        json.dumps({k: v for k, v in summary.items() if k not in {"before", "after"}})
    )
    output = {
        "points.csv": csvstr(rows),
        "changes.csv": csvstr(fields),
        "views.csv": csvstr(views),
        "summary.json": json.dumps(summary, indent=2) + "\n",
    }
    template = HERE / "explore.template"
    if template.is_file():
        data = json.dumps(screens, ensure_ascii=False, separators=(",", ":")).replace(
            "<", r"\u003c"
        )
        output["explore.html"] = template.read_text().replace("__DATA__", data)
    if d.resolve() != DEFAULT.resolve():
        for f in d.glob("*.json"):
            assert read(f) == read(DEFAULT / f.name), f
    for f, data in output.items():
        path = HERE / f
        if write:
            path.write_text(data)
        elif not partial:
            assert data == path.read_text(), path


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path, nargs="?", default=DEFAULT)
    p.add_argument("--write", action="store_true")
    p.add_argument("--partial", action="store_true")
    a = p.parse_args()
    check(a.directory, a.write, a.partial)
