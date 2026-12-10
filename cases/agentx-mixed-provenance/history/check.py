"""Validate the identities and causal ordering of SQL observations, and write compact summaries."""

import argparse, csv, gzip, json, re
from pathlib import Path
from deps import HERE, PINS, ver, check as deps_check
import observer as o


def load(f):
    return json.loads(f.read_bytes())


PUBLIC = HERE.parents[1] / "agentx-history-correction" / "inspection/public"


def public(run, p):
    [h] = [v for k, v in load(PUBLIC / "http.json").items() if run in k]
    data = gzip.decompress((PUBLIC / (h["sha256"] + ".gz")).read_bytes())
    assert o.sha(data) == h["sha256"]
    return next(row for row in json.loads(data) if row["id"] == p)


def triple(v):
    return tuple(v[x + "_source"] for x in ("metrics", "profile", "log"))


def step(q):
    q = q.strip()
    if q.startswith("insert into benchmark_results"):
        return "aggregate upsert"
    if "set server_log_id" in q:
        return "link primary log"
    if "set trace_replay_id" in q:
        return "link trace"
    return "derived metrics update"


def check(path):
    r = load(path)
    log = gzip.decompress(path.with_suffix(".log.gz").read_bytes()).decode()
    seq = r["events"]
    p = r["point_id"]
    prov = o.PROVENANCE[p]
    assert r["candidates"] == o.catalog(p)
    assert r["app_sha"] == PINS[p] and r["bun"] == ver(p)
    assert r["file_order"] == re.findall(
        r"^\s*\[\d+/\d+\] ((?:bmk_|results_).*?\.json) ", log, re.M
    )
    files = {c["bmk_name"]: c["role"] for c in r["candidates"]}
    roles = [files[k] for k in (f.split("/")[0] for f in r["file_order"]) if k in files]
    writes = [s for s in roles if s != "other"]
    assert len(writes) == 2
    bulk = any(x == "results_bmk/agg_bmk.json" for x in r["file_order"])
    assert bulk == (p == "445010" and r["order"] != "original-no-bulk")
    if bulk:
        assert r["file_order"][-1] == "results_bmk/agg_bmk.json"
        writes += ["original"]
    assert writes == [
        e["new_state"]["metrics_source"]
        for e in seq
        if step(e["query"]) == "aggregate upsert"
    ]
    audit = []
    former = None
    for e in seq:
        assert former == e["old_state"]
        v = e["new_state"]
        former = v
        metric, prof, logrole = triple(v)
        assert metric in ("original", "replacement")
        raw = prov["original_raw_id" if metric == "original" else "selected_raw_id"]
        [c] = [c for c in prov["candidates"] if c["raw"]["id"] == raw]
        assert c["stats"] and all(
            v["metrics"][k] == value for k, value in c["stats"].items()
        )
        assert v["completed"] == c["completed"] and v["throughput"] == c["tput_per_gpu"]
        if prof:
            [cp] = [
                x for x in r["candidates"] if x["profile_sha256"] == v["profile_sha256"]
            ]
            assert cp["role"] == prof and cp["profile_rows"] == v["profile_rows"]
        if logrole:
            [cl] = [
                x
                for x in r["candidates"]
                if v["server_log_sha256"] in x["server_logs"].values()
            ]
            assert cl["role"] == logrole
        assert v["mixed"] == (len(set(triple(v)) - {None}) > 1)
        audit.append(
            dict(
                scope=path.parent.name,
                id=p,
                order=r["order"],
                workers=r["workers"],
                seq=e["seq"],
                tx=e["tx"],
                op=e["op"],
                local_id=e["point_id"],
                step=step(e["query"]),
                metrics=metric,
                completed=v["completed"],
                throughput=v["throughput"],
                matched_statistics=len(c["stats"]),
                profile=prof,
                profile_rows=v["profile_rows"],
                log=logrole,
                mixed=v["mixed"],
            )
        )
    mixed = next(x for x in seq if x["new_state"]["mixed"])
    assert mixed == r["first_mixed"]
    assert step(mixed["query"]) == "aggregate upsert"
    assert mixed["old_state"]["metrics_source"] == mixed["old_state"]["log_source"]
    assert mixed["new_state"]["metrics_source"] != mixed["new_state"]["log_source"]
    assert mixed["old_state"]["server_log_id"] == mixed["new_state"]["server_log_id"]
    assert r["final"] == former
    metric, prof, logrole = triple(former)
    assert logrole == writes[0] and metric == writes[-1]
    if r["workers"] == 1:
        assert prof == writes[0]
    pub = public(str(prov["run"]), p)["metrics"]
    diff = sorted(
        k
        for k in pub.keys() | former["metrics"].keys()
        if pub.get(k) != former["metrics"].get(k)
    )
    expected = (
        ("original", "original", "original")
        if p == "445010"
        else ("original", "replacement", "replacement")
    )
    if triple(former) == expected:
        b = next(
            b
            for b in load(PUBLIC.parents[1] / "seed/expected.json")
            if str(b["point_id"]) == p and b["role"] == "original"
        )
        assert former["profile_sha256"] == b["profile_member_sha256"]
        assert former["server_log_sha256"] == b["server_log_primary_sha256"]
        assert former["completed"] == b["total_requests_completed"]
        assert former["throughput"] == b["tput_per_gpu"]
    row = dict(
        id=p,
        trial=path.parent.name + "/" + path.stem,
        order=r["order"],
        workers=r["workers"],
        relevant_file_order=roles,
        rollup=bulk,
        aggregate_writes=writes,
        local_rows=r["stored_rows"],
        first_mixed_seq=mixed["seq"],
        first_mixed_step=step(mixed["query"]),
        first_mixed_sources=triple(mixed["new_state"]),
        final_sources=triple(former),
        matches_public_sources=triple(former) == expected,
        metrics_differences=diff,
    )
    return row, audit


def run(d):
    for p in PINS:
        deps_check(p)
    expected = {p + "-native" for p in PINS} | {"439242-replacement-first"}
    ctrls = {
        p + "-" + order
        for p in PINS
        for order in ("original-first", "replacement-first")
    } | {"445010-original-no-bulk"}
    ctrls.discard("445010-replacement-first")
    summary = []
    data = []
    for group, keys in [("results", expected), ("controls", ctrls)]:
        paths = sorted((d / group).glob("*.json"))
        assert keys == {f.stem for f in paths}, keys - {f.stem for f in paths}
        for f in paths:
            row, rows = check(f)
            summary.append(row)
            data.extend(rows)
    for p in PINS:
        assert any(x["matches_public_sources"] for x in summary if x["id"] == p)
    return json.loads(json.dumps(summary)), data


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", default=HERE, type=Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    s, data = run(a.folder)
    if a.write:
        (a.folder / "summary.json").write_text(
            json.dumps(s, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        )
        with (a.folder / "steps.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    elif (a.folder / "summary.json").exists():
        assert s == load(a.folder / "summary.json")
    print(len(s), "trials,", len(data), "observed target SQL writes, checked")
