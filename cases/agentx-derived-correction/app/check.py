"""Verify all official GET captures on one DB by phase; write audit tables and explorer."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from identity.recompute import canonical

DEFAULT = HERE.parent / "evidence/app"
PREV = HERE.parents[1] / "agentx-ingest-idempotence"
STAGES = (
    "pristine",
    "before",
    "dry-run",
    "after",
    "repeat",
    "reingest",
    "rollback",
    "rollback-repeat",
)
GOOD = {"pristine", "after", "repeat", "reingest"}
P = ("439242", "440062", "445010")
C = {
    "439242": (549, 34, 30, 5, 4, False, 832),
    "440062": (549, 1, 1, 17, 6, True, 1133),
    "445010": (431, 2, 2, 22, 8, True, 2816),
}
MISSING = "<absent>"


def read(f):
    return json.loads(f.read_text())


@lru_cache(None)
def get(d, h):
    b = gzip.decompress((d / "objects" / (h + ".json.gz")).read_bytes())
    assert hashlib.sha256(b).hexdigest() == h
    return json.loads(b)


def delta(a, b, path=""):
    if a == b:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            yield from delta(a.get(k, MISSING), b.get(k, MISSING), path + "/" + str(k))
    elif isinstance(a, list) and isinstance(b, list):
        assert len(a) == len(b), (path, len(a), len(b))
        for i, (x, y) in enumerate(zip(a, b)):
            yield from delta(x, y, path + "/" + str(i))
    else:
        yield path, a, b


def select(rows, p):
    [x] = [r for r in rows if str(r["id"]) == p]
    return x


def pts(data):
    return [
        {**x, "hardware_key": s["hwKey"]} for s in data["series"] for x in s["points"]
    ]


def reference(p):
    m = read(PREV / "app/evidence" / f"before-{p}-1-cohort.json")
    return {r: m["responses"][m["paths"][r]]["sha256"] for r in ["timeline", "chart"]}


def run(d, partial=False):
    stages = STAGES[:2] if partial else STAGES
    canon = {p: read(PREV / "replay/before" / f"{p}-repeat.json")["stages"] for p in P}
    verified = read(HERE.parent / "identity" / "expected.json")
    ref = {p: reference(p) for p in P}
    sums = []
    screens = []
    fields = []
    views = []
    objects = set()
    byphase = []
    standard = {}
    last = {}
    primary = {}
    neighbors = None
    for stage in stages:
        good = stage in GOOD
        m = read(d / (stage + ".json"))
        assert m["stage"] == stage and set(m["spec"]) == set(P)
        assert m["context"] == dict(
            rows=980, reader="lab_reader", can_write=False, database="derived_lab"
        )
        assert len(m["responses"]) == 79 and all(
            r["status"] == 200 for r in m["responses"].values()
        )
        # These equality assertions include every response, ID and stored value.
        payload = {k: m[k] for k in ("responses", "spec", "context")}
        assert standard.setdefault(good, payload) == payload, stage
        objects |= {r["sha256"] for r in m["responses"].values()}
        data = {u: get(d, r["sha256"]) for u, r in m["responses"].items()}
        labels = {u: a for s in m["spec"].values() for a, u in s["paths"].items()}
        assert data.keys() == labels.keys()
        other = {}
        changed = {}
        phaseviews = 0
        for url, x in data.items():
            delta_fields = list(delta(last.get(url, x), x))
            if delta_fields:
                changed[url] = len(delta_fields)
            label = labels[url]
            for key, start, end in delta_fields:
                fields.append(
                    dict(
                        stage=stage,
                        label=label,
                        url=url,
                        json_path=key,
                        prior=start,
                        current=end,
                    )
                )
            if label in ("history", "run", "date"):
                rows = {str(r["id"]): r for r in x if str(r["id"]) not in P}
                if label == "history":
                    other.update(rows)
                assert rows == {
                    str(r["id"]): r for r in last.get(url, x) if str(r["id"]) not in P
                }
            elif "/views/inference?" in url:
                points = pts(x)
                old = pts(last.get(url, x))
                assert [p["id"] for p in points] == [p["id"] for p in old]
                assert [p for p in points if str(p["id"]) not in P] == [
                    p for p in old if str(p["id"]) not in P
                ]
                observed = {
                    str(p["id"]): [p["x"], p["y"]] for p in points if str(p["id"]) in P
                }
                views.append(
                    dict(
                        stage=stage,
                        label=label,
                        url=url,
                        changed_leaves=len(delta_fields),
                        count=len(points),
                        ids=" ".join(str(p["id"]) for p in points),
                        targets=json.dumps(observed, separators=(",", ":")),
                    )
                )
                if (
                    label.startswith("latest-")
                    or label.endswith("-front")
                    or label.endswith("-default")
                    or label in ("date-ttft-all", "date-e2e-all")
                ):
                    assert not delta_fields
                if label.startswith("latest-"):
                    assert not observed
                phaseviews += 1
            elif label == "server":
                assert all(
                    k
                    in (
                        "/meta/server_gpu_cache_hit_rate",
                        "/meta/server_cpu_cache_hit_rate",
                    )
                    for k, x, y in delta_fields
                )
            else:
                assert not delta_fields
        assert len(other) == 977 and phaseviews == 50
        if neighbors is None:
            neighbors = other
        assert other == neighbors
        states = {}
        for p in P:
            group, nd, hnd, alln, fn, selected, tl = C[p]
            spec = m["spec"][p]
            paths = spec["paths"]
            assert len(paths) == 27
            v = {k: data[u] for k, u in paths.items()}
            db = spec["row"]
            metric = db["metrics"]
            fields_except_metrics = {k: val for k, val in db.items() if k != "metrics"}
            if p not in primary:
                primary[p] = fields_except_metrics
            assert primary[p] == fields_except_metrics
            assert str(db["id"]) == p and db["trace_replay_id"] and db["server_log_id"]
            expected = canon[p][0 if good else 1]["row"]
            assert (
                expected["metrics"] == metric
                and db["agentx_source_sha256"] == expected["agentx_source_sha256"]
            )
            for k in ["date", "run"]:
                assert select(v[k], p)["metrics"] == metric
            assert len(v["history"]) == group
            now = select(v["history"], p)["metrics"]
            assert all(metric[key] == value for key, value in now.items())
            histdelta = len(
                list(
                    delta(
                        select(last.get(paths["history"], v["history"]), p)["metrics"],
                        now,
                    )
                )
            )
            diff = len(list(delta(canon[p][0]["row"]["metrics"], metric)))
            assert diff == (0 if good else nd)
            assert histdelta == (hnd if stage in ("before", "after", "rollback") else 0)
            identity = verified[p]
            assert canonical(v["timeline"]) == identity["timeline_sha256"]
            assert identity["source_sha256"] == db["agentx_source_sha256"]
            deviations = {
                k
                for k, val in identity["fields"].items()
                if metric.get(k, MISSING) != val
            }
            assert deviations == (set() if good else set(identity["fields"]))
            for route in ("timeline", "chart"):
                assert len(v[route]["requests"]) == tl
                assert ref[p][route] == m["responses"][paths[route]]["sha256"]
            for key in ("server_gpu_cache_hit_rate", "server_cpu_cache_hit_rate"):
                assert v["server"]["meta"][key] == metric.get(key)
            panel = {}
            for scope in ("date", "run", "latest"):
                for pct in ("p75", "p90"):
                    key = scope + "-" + pct
                    selected_ids = {str(x["id"]) for x in pts(v[key + "-front"])}
                    panel[key] = [
                        dict(
                            id=str(x["id"]),
                            x=x["x"],
                            y=x["y"],
                            selected=str(x["id"]) in selected_ids,
                            concurrency=x["concurrency"],
                            group=x["hardware_key"],
                        )
                        for x in pts(v[key + "-all"])
                    ]
            points = panel["date-p90"]
            x = select(points, p)
            assert (
                len(points) == alln
                and sum(i["selected"] for i in points) == fn
                and x["selected"] == selected
            )
            assert (
                x["x"] == 1 / metric.get("p90_full_response_itl", metric["p90_itl"])
                and x["y"] == metric["tput_per_gpu"]
            )
            row = dict(
                stage=stage,
                public_id=p,
                model=spec["model"],
                date=spec["date"],
                sku=spec["hardware"],
                workflow_id=db["workflow_run_id"],
                trace_id=db["trace_replay_id"],
                log_id=db["server_log_id"],
                source_sha256=db["agentx_source_sha256"],
                n_metrics=len(metric),
                different_from_first=diff,
                changed_metrics=changed.get(paths["run"], 0),
                changed_history=histdelta,
                gpu_hit=metric.get("server_gpu_cache_hit_rate"),
                cpu_hit=metric.get("server_cpu_cache_hit_rate"),
                x=x["x"],
                y=x["y"],
                selected=selected,
                all_points=alln,
                front_count=fn,
            )
            sums.append(row)
            states[p] = dict(**row, metrics=metric, panel=panel)
        if stage in ("pristine", "before"):
            screens.append(states)
        byphase.append(
            dict(
                stage=stage,
                queries=len(data),
                views=phaseviews,
                changed_responses=len(changed),
                changed_leaves=sum(changed.values()),
                changed_views=sum("/views/inference?" in u for u in changed),
                same_as="pristine" if good else "before",
            )
        )
        last = data
    assert len(byphase[1:]) > 0 and byphase[1]["changed_responses"] > 0
    assert {x.name for x in (d / "objects").glob("*.json.gz")} == {
        h + ".json.gz" for h in objects
    }
    if not partial:
        plan = read(d.parent / "plan.json")
        assert plan["field_count"] == 37 and plan["point_count"] == 3
        for e in plan["entries"]:
            p = str(e["point_id"])

            def seen(ok):
                doc = standard[ok]
                h = doc["responses"][doc["spec"][p]["paths"]["run"]]["sha256"]
                return select(get(d, h), p)["metrics"]

            before, after = seen(False), seen(True)
            actual = {k[1:]: (old, new) for k, old, new in delta(before, after)}
            assert actual == {
                f["field"]: (
                    f["before"] if f["before_present"] else MISSING,
                    f["after"] if f["after_present"] else MISSING,
                )
                for f in e["fields"]
            }
    report = dict(
        stages=byphase,
        queries=79 * len(stages),
        views=len(views),
        objects=len(objects),
        neighbors=len(neighbors),
    )
    return (
        report,
        sums,
        fields,
        views,
        dict(
            pristine=screens[0],
            before=screens[1],
            phases={s: "pristine" if s in GOOD else "before" for s in stages},
        ),
    )


def csvstr(items):
    b = io.StringIO()
    w = csv.DictWriter(b, fieldnames=items[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(items)
    return b.getvalue()


def check(d, write=False, partial=False):
    report, sums, fields, views, screen = run(d, partial)
    print(json.dumps(report, ensure_ascii=False))
    if partial:
        return
    data = json.dumps(screen, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    outputs = {
        "points.csv": csvstr(sums),
        "changes.csv": csvstr(fields),
        "views.csv": csvstr(views),
        "summary.json": json.dumps(report, indent=2) + "\n",
        "explore.html": (HERE / "explore.template")
        .read_text()
        .replace("__DATA__", data),
    }
    if not write and d.resolve() != DEFAULT.resolve():
        for stage in STAGES:
            name = stage + ".json"
            assert read(d / name) == read(DEFAULT / name), stage
    for path, text in outputs.items():
        f = HERE / path
        if write:
            f.write_text(text)
        else:
            assert f.read_text() == text, f


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("directory", type=Path, nargs="?", default=DEFAULT)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--partial", action="store_true")
    args = ap.parse_args()
    check(args.directory, args.write, args.partial)
