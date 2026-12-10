"""枚举公开历史点并对照当前视图。默认从网络采集至新目录，--offline 对已有证据做校验。"""

import argparse, collections, concurrent.futures, datetime, gzip, hashlib, json, pathlib, re, subprocess, urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
BASE = "https://inferencex.semianalysis.com/api/v1/"
REGISTRY_SHA = "3aa13aded9b8636c8c1ef3594f8a75303415ee7f"


def compact(x):
    return json.dumps(x, separators=(",", ":"))


def pretty(x):
    return json.dumps(x, ensure_ascii=False, indent=2) + "\n"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def count(xs):
    return dict(sorted(collections.Counter(xs).items()))


class Archive:
    def __init__(self, where, offline):
        self.where = where
        self.offline = offline
        if not offline:
            where.mkdir(parents=True, exist_ok=False)
        self.manifest = json.loads((where / "http.json").read_text()) if offline else {}

    def collect(self, urls):
        urls = list(urls)
        if not self.offline:

            def fetch(url):
                b = subprocess.check_output(
                    [
                        "curl",
                        "-fLsS",
                        "--compressed",
                        "--retry",
                        "2",
                        "--max-time",
                        "90",
                        url,
                    ]
                )
                if b[:2] == bytes([31, 139]):
                    b = gzip.decompress(b)
                payload = json.loads(b)
                info = {
                    "utc": utc(),
                    "decoded_http_sha256": digest(b),
                    "decoded_bytes": len(b),
                }
                if "/reproduce?" in url:
                    b = compact({k: payload[k] for k in ("id", "run")}).encode()
                    info["kept"] = "id and run only"
                info["stored_sha256"] = digest(b)
                return b, info

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for u, (b, info) in zip(urls, pool.map(fetch, urls)):
                    self.manifest[u] = info
                    path = self.where / (info["stored_sha256"] + ".gz")
                    if not path.exists():
                        path.write_bytes(gzip.compress(b, mtime=0))
            (self.where / "http.json").write_text(pretty(self.manifest))

        def get(u):
            h = self.manifest[u]["stored_sha256"]
            raw = gzip.decompress((self.where / (h + ".gz")).read_bytes())
            assert digest(raw) == h
            return json.loads(raw)

        return [get(u) for u in urls]


def main(d, offline):
    arc = Archive(d / "responses", offline)
    all_avail = arc.collect([BASE + "availability"])[0]
    avail = [r for r in all_avail if r.get("benchmark_type") == "agentic_traces"]
    keys = sorted(
        set((HERE / "models.txt").read_text().splitlines())
        | {r["model"] for r in all_avail}
    )
    groups = {}
    for kind, path in [("history", "benchmarks/history"), ("latest", "benchmarks")]:
        urls = [
            BASE
            + path
            + "?model="
            + urllib.parse.quote(k)
            + (("&benchmarkType=agentic_traces") if kind == "history" else "")
            for k in keys
        ]
        raw = arc.collect(urls)
        groups[kind] = {
            k: [r for r in a if r["benchmark_type"] == "agentic_traces"]
            for k, a in zip(keys, raw)
        }
        if kind == "history":
            assert all(len(groups[kind][k]) == len(a) for k, a in zip(keys, raw))
    pts = {}
    source_rows = {}
    snaps = set()
    omit = {"curve_date", "curve_workflow_run_id", "curve_run_started_at"}
    for rows in groups["history"].values():
        for r in rows:
            id = r["id"]
            snaps.add((id, r["curve_workflow_run_id"], r["curve_date"]))
            physical = {k: v for k, v in r.items() if k not in omit}
            if id in source_rows:
                assert source_rows[id] == physical
            else:
                source_rows[id] = physical
            if id not in pts or r["workflow_run_id"] == r["curve_workflow_run_id"]:
                pts[id] = r
    rows = [pts[id] for id in sorted(pts, key=int)]
    latest = {r["id"] for group in groups["latest"].values() for r in group}
    assert latest <= set(pts), latest - set(pts)
    runs = collections.defaultdict(list)
    for x in rows:
        runs[x["workflow_run_id"]].append(x)
    rep = {
        k: BASE + "reproduce?id=" + p[0]["id"]
        for k, p in runs.items()
        if not p[0]["run_url"]
    }
    fill = dict(zip(rep, arc.collect(rep.values())))
    run_map = {}
    for k, a in sorted(runs.items(), key=lambda kv: int(kv[0])):
        first = a[0]
        url = first["run_url"]
        assert all(x["run_url"] == url for x in a)
        m = re.fullmatch(
            r"https?://github.com/([^/]+/[^/]+)/actions/runs/(\d+)/attempts/(\d+)",
            url or "",
        )
        record = dict(
            workflow_run_id=k,
            run_url=url,
            source_repo=None,
            github_run_id=None,
            run_attempt=None,
            representative_id=first["id"],
            point_count=len(a),
        )
        if m:
            record.update(
                source_repo=m[1],
                github_run_id=int(m[2]),
                run_attempt=int(m[3]),
                method="run_url",
            )
        else:
            assert not url and str(fill[k]["id"]) == first["id"]
            r = fill[k]["run"]
            record.update(
                method="reproduce",
                github_run_id=r["github_run_id"],
                run_attempt=r["run_attempt"],
                head_sha=r["head_sha"],
            )
        run_map[k] = record
    projection = lambda r: (
        r["model"],
        r["date"],
        r["hardware"],
        r["framework"],
        r["precision"],
    )
    av = {projection(r) for r in avail}
    seen = {projection(r) for r in rows}
    count_raw = sum(len(g) for g in groups["history"].values())
    summary = {
        "registry_commit": REGISTRY_SHA,
        "query_keys": keys,
        "models": count(r["model"] for r in rows),
        "model_dates": count(r["date"][:7] for r in rows),
        "first_date": min(r["date"] for r in rows),
        "last_date": max(r["date"] for r in rows),
        "history_response_rows": count_raw,
        "alias_repeats": count_raw - len(snaps),
        "unique_memberships": len(snaps),
        "extra_snapshot_memberships": len(snaps) - len(pts),
        "point_count": len(pts),
        "has_own_snapshot": sum(
            r["workflow_run_id"] == r["curve_workflow_run_id"] for r in rows
        ),
        "latest_count": len(latest),
        "history_only": len(set(pts) - latest),
        "latest_not_in_history": len(latest - set(pts)),
        "availability_rows": len(avail),
        "availability_tuples": len(av),
        "seen_tuples": len(seen),
        "availability_only_tuples": sorted(av - seen),
        "history_only_tuples": sorted(seen - av),
        "internal_runs": len(runs),
        "source_run_numbers": len(set(r["github_run_id"] for r in run_map.values())),
        "by_source": count(
            (
                run_map[r["workflow_run_id"]]["source_repo"]
                or (
                    "missing_url"
                    if run_map[r["workflow_run_id"]]["github_run_id"] > 0
                    else "negative_number"
                )
            )
            for r in rows
        ),
        "point_submission_valid_present": sum(
            "submission_valid" in r or "submission_valid" in r["metrics"] for r in rows
        ),
        "by_query": {k: {kind: len(groups[kind][k]) for kind in groups} for k in keys},
    }

    def save(f, s):
        x = d / f
        if offline:
            assert x.read_text() == s, f
        else:
            x.write_text(s)

    save("points.jsonl", "".join(compact(x) + "\n" for x in rows))
    save("runs.jsonl", "".join(compact(x) + "\n" for x in run_map.values()))
    save("summary.json", pretty(summary))
    print(summary["point_count"], summary["latest_count"], summary["by_source"])


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("directory", type=pathlib.Path)
    a.add_argument("--offline", action="store_true")
    opt = a.parse_args()
    main(opt.directory, opt.offline)
