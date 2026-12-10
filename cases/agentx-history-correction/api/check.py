"""Verify actual GETs on one correction lab and emit reproducible CSVs and chart."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import sys
import zipfile
from functools import lru_cache
from pathlib import Path

from competitors import TARGETS, load, metadata
from competitors import read as public

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT = ROOT / "evidence/api"
sys.path.insert(0, str(ROOT))
PREFIX = "/api/v1/"
PHASES = ("before", "dry-run", "after", "idempotent", "rollback", "rollback-idempotent")
CHARTS = ("439301", "440062")
RETRIES = {"439242", "440062", "445010"}


def new(id):
    return str(9000000 + int(id))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def csv_bytes(rows):
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def pointset(res):
    return sorted(
        [
            {
                "id": str(p["id"]),
                "hwKey": s["hwKey"],
                "x": p["x"],
                "y": p["y"],
                "frontier": p["frontier"],
                "bestPerSku": p["bestPerSku"],
                "conc": p["concurrency"],
            }
            for s in res["series"]
            for p in s["points"]
        ],
        key=lambda x: x["id"],
    )


def profile(res):
    if isinstance(res, list):
        return sorted(
            str(p["id"]) for p in res if p["benchmark_type"] == "agentic_traces"
        )
    return {
        "points": pointset(res),
        "xField": res["xAxis"]["field"],
        "metric": res["metric"]["configKey"],
        "precisions": res["params"]["precisions"],
        "optimal": res["params"]["optimal"],
        "best": res["params"]["best"],
        "direction": res["frontier"]["direction"],
    }


def ids(data):
    return set(data) if isinstance(data, list) else {p["id"] for p in data["points"]}


def hist(model):
    return (
        PREFIX + "benchmarks/history?model=" + model + "&benchmarkType=agentic_traces"
    )


def detail(route, id):
    return PREFIX + route + "?id=" + id


@lru_cache(None)
def original(id):
    binding = next(
        p
        for p in json.loads((ROOT / "seed/expected.json").read_text())
        if str(p["local_id"]) == id
    )
    archive = ROOT / binding["profile_zip_path"]
    assert sha(archive.read_bytes()) == binding["profile_zip_sha256"]
    with zipfile.ZipFile(archive) as z:
        raw = z.read(binding["profile_member"])
    assert sha(raw) == binding["profile_member_sha256"]
    from seed.timeline import build

    expected, _ = build(raw)
    records = list(map(json.loads, raw.splitlines()))
    profiling = [r for r in records if r["metadata"]["benchmark_phase"] == "profiling"]
    return expected, {
        "raw_artifact_id": binding["raw_artifact_id"],
        "profile_artifact_id": binding["profile_artifact_id"],
        "profile_sha256": sha(raw),
        "raw_rows": len(records),
        "timeline_rows": len(expected["requests"]),
        "profiling": len(profiling),
        "warmup": sum(r["metadata"]["benchmark_phase"] == "warmup" for r in records),
        "profiling_errors": sum(bool(r.get("error")) for r in profiling),
        "profiling_success": sum(not r.get("error") for r in profiling),
        "profiling_cancelled": sum(
            r["metadata"].get("was_cancelled") is True for r in profiling
        ),
        "total_requests_completed": binding["total_requests_completed"],
    }


def assert_chart(t, c):
    # Official tuples retain the input order, express time offsets in us, and
    # round the two latency fields to 0.001 ms like Math.round on positive values.
    roundjs = lambda x: math.floor(x + 0.5)
    ms = lambda v: None if v is None else roundjs(v * 1000) / 1000
    assert all(t[k] == c[k] for k in ("startNs", "endNs", "durationS"))
    assert t["version"] == c["timelineVersion"] == 6
    assert len(c["requests"]) == len(t["requests"])
    for i, (r, x) in enumerate(zip(t["requests"], c["requests"])):
        expected = [
            r["cid"],
            r["phase"],
            roundjs(r["start"] / 1000),
            roundjs(r["end"] / 1000),
            ms(r["ttftMs"]),
            ms(r["tpotMs"]),
            r["isl"],
            r["osl"],
            int(r["cancelled"]),
        ]
        actual = [c["cids"][x[0]], c["phases"][x[1]], *x[2:]]
        assert expected == actual, (i, expected, actual)


class Manifest:
    def __init__(self, folder, name):
        self.folder = folder
        self.phase = name
        f = json.loads((folder / (name + ".json")).read_text())
        self.r = f["responses"]
        self.c = f["context"]
        assert f["stage"] == name

    def get(self, url, status=200):
        record = self.r[url]
        assert record["status"] == status, (url, record["status"], status)
        return data(self.folder, record["sha256"])


@lru_cache(None)
def data(folder, h):
    assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)
    b = gzip.decompress((folder / "objects" / (h + ".json.gz")).read_bytes())
    assert sha(b) == h
    return json.loads(b)


def verify(folder=DEFAULT, write=False, allow_dev=False):
    phases = list(PHASES)
    captures = {s: Manifest(folder, s) for s in phases}
    rows = {r["id"]: r for r in load()[0]}
    byid = {
        str(r["local_id"]): r
        for r in json.loads((ROOT / "seed/expected.json").read_text())
    }
    assert len(rows) == 575
    ref = captures["before"]
    final = captures["after"]
    queries = metadata()["queries"]
    summary = {
        "routes_per_stage": len(ref.r),
        "phases": phases,
        "comparisons_to_public": 0,
        "responses_unchanged": sum(ref.r[p] == final.r[p] for p in ref.r),
        "responses_changed": sum(ref.r[p] != final.r[p] for p in ref.r),
        "response_hashes": {},
        "stored_rows": {},
        "traces": {},
        "frontiers": {},
    }
    table = []
    views = []
    fig = {}
    unchanged = {}
    for phase, m in captures.items():
        applied = phase in ("after", "idempotent")
        summary["stored_rows"][phase] = m.c["rows"]
        assert m.c["database"] == "history_lab" and (
            allow_dev or (not m.c["can_write"] and m.c["reader"] == "lab_reader")
        )
        baseline = final if applied else ref
        assert m.r == baseline.r, (phase, [p for p in m.r if m.r[p] != baseline.r[p]])
        assert len(m.r) == 75
        for p, r in m.r.items():
            m.get(p, r["status"])
        summary["response_hashes"][phase] = sha(
            json.dumps(m.r, sort_keys=True, separators=(",", ":")).encode()
        )
        avail = m.get(next(p for p in m.r if "trace-availability?" in p))
        expected = {new(id) for id in RETRIES} if applied else TARGETS
        assert avail == {id: True for id in expected}
        active = {
            r["id"]: r
            for model in ("glm5.2", "minimaxm3", "kimik3")
            for r in m.get(hist(model))
        }
        assert set(active) == (set(rows) - TARGETS) | expected
        assert m.c["rows"] == len(active)
        same = {id: r for id, r in active.items() if id not in expected}
        if phase == "before":
            unchanged = same
        assert same == unchanged and len(same) == 568
        for id in sorted(TARGETS):
            b = byid[id]
            rid = str(b["source_run_id"])
            exact = (
                PREFIX
                + "benchmarks?model="
                + rows[id]["model"]
                + "&runId="
                + rid
                + "&exactRun=true"
            )
            matched = {p["id"]: p for p in m.get(exact)}
            current = None
            for key in (id, new(id)):
                valid = key in expected
                assert (key in matched) == valid
                details = [
                    m.get(detail(endpoint, key), 200 if valid else 404)
                    for endpoint in (
                        "benchmark-siblings",
                        "request-timeline",
                        "request-chart-data",
                    )
                ]
                if not valid:
                    continue
                current = key
                siblings, timeline, chart = details
                assert [
                    str(p["id"]) for p in siblings["siblings"] if p["is_current"]
                ] == [key]
                a = byid[key]
                p = matched[key]
                assert str(p["workflow_run_id"]) == str(a["workflow_run_id"])
                for name in ("total_requests_completed", "tput_per_gpu"):
                    assert p["metrics"][name] == a[name]
                generated, info = original(key)
                for k in ("startNs", "endNs"):
                    assert float(generated[k]) == float(timeline[k])
                assert generated["requests"] == timeline["requests"], (
                    key,
                    "timeline fields",
                )
                assert generated["durationS"] == timeline["durationS"]
                assert_chart(timeline, chart)
                info = {
                    **info,
                    "api_timeline_sha256": m.r[detail("request-timeline", key)][
                        "sha256"
                    ],
                }
                summary["traces"][key] = info
            table.append(
                {
                    "phase": phase,
                    "original_id": id,
                    "active_id": current,
                    "original_detail_status": m.r[detail("benchmark-siblings", id)][
                        "status"
                    ],
                    "replacement_detail_status": m.r[
                        detail("benchmark-siblings", new(id))
                    ]["status"],
                    "original_timeline_status": m.r[detail("request-timeline", id)][
                        "status"
                    ],
                    "replacement_timeline_status": m.r[
                        detail("request-timeline", new(id))
                    ]["status"],
                    "active_timeline_requests": byid[current]["timeline_requests"]
                    if current
                    else None,
                    "active_completed": byid[current]["total_requests_completed"]
                    if current
                    else None,
                    "active_throughput": byid[current]["tput_per_gpu"]
                    if current
                    else None,
                }
            )
        for id in CHARTS:
            current = (new(id) if id in RETRIES else None) if applied else id
            points = {}
            for scope, path in queries[id].items():
                x = profile(m.get(path))
                if phase == "before":
                    assert x == profile(public(path)), (id, scope)
                    summary["comparisons_to_public"] += 1
                y = profile(ref.get(path))
                a = ids(x)
                b = ids(y)
                views.append(
                    {
                        "phase": phase,
                        "target": id,
                        "scope": scope,
                        "count": len(a),
                        "removed": " ".join(sorted(b - a)),
                        "added": " ".join(sorted(a - b)),
                        "has_original": id in a,
                        "has_replacement": new(id) in a,
                        "url": path,
                    }
                )
                if scope.startswith("latest-"):
                    assert x == y
                if scope.endswith(("-all", "-front", "-rows")):
                    points[scope] = x
            for scope in ("historical", "run"):
                name = scope + "-front"
                path = queries[id][name]
                expected_front = ids(profile(ref.get(path)))
                if applied:
                    expected_front = (expected_front - {id}) | (
                        {current} if current else set()
                    )
                assert ids(points[name]) == expected_front, (id, phase, name)
            for p in points["historical-front"]["points"]:
                assert p["frontier"] and p["bestPerSku"]
            summary["frontiers"].setdefault(id, {})[phase] = sorted(
                ids(points["historical-front"])
            )
            fig.setdefault(id, {})[phase] = {
                "views": points,
                "current": current,
                "date": rows[id]["date"],
            }
    assert summary["comparisons_to_public"] == 30
    traces = summary["traces"]
    mixed = {
        k for k, t in traces.items() if t["raw_artifact_id"] != t["profile_artifact_id"]
    }
    assert mixed == {"439242", "440062"}
    for k in mixed:
        assert traces[k]["api_timeline_sha256"] == traces[new(k)]["api_timeline_sha256"]
    unique = {t["profile_sha256"]: t["timeline_rows"] for t in traces.values()}
    summary["linked_timeline_rows"] = sum(t["timeline_rows"] for t in traces.values())
    summary["unique_timeline_rows"] = sum(unique.values())
    summary["unique_profiles"] = len(unique)
    template = (HERE / "explore.template").read_text()
    payload = json.dumps(
        {"points": fig, "trace": summary["traces"]}, separators=(",", ":")
    ).replace("<", "\\u003c")
    files = {
        "points.csv": csv_bytes(table),
        "views.csv": csv_bytes(views),
        "summary.json": (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode(),
        "explore.html": template.replace("@@DATA@@", payload).encode(),
    }
    for path, content in files.items():
        if write:
            (folder / path).write_bytes(content)
        else:
            assert (folder / path).read_bytes() == content, path
    print(
        f"GET verified {len(phases)} phases × {len(ref.r)} routes, 30 archived projections, 568 unchanged control points, {summary['unique_timeline_rows']} requests in {len(unique)} linked profiles."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--allow-dev", action="store_true", help="local dev superuser only"
    )
    args = parser.parse_args()
    verify(args.folder, args.write, args.allow_dev)
