"""读取官方公开历史图表，返回精确运行、按日期以及当前视图中的点身份。"""

import argparse, concurrent.futures, datetime, gzip, hashlib, json, pathlib, re, subprocess, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = "https://inferencex.semianalysis.com"


def load_rows(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as f:
        return [json.loads(s) for s in f]


def fetch(url):
    body = subprocess.check_output(
        ["curl", "-fLsS", "--compressed", "--retry", "2", "--max-time", "50", url]
    )
    return gzip.decompress(body) if body[:2] == bytes([31, 139]) else body


def get(d, urls, offline=False):
    m = d / "http.json"
    if not offline:
        d.mkdir(parents=True, exist_ok=True)
        manifest = {}

        def receive(url):
            body = fetch(url)
            return body, datetime.datetime.now(datetime.timezone.utc).isoformat()

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for u, (b, t) in zip(urls, pool.map(receive, urls)):
                sha = hashlib.sha256(b).hexdigest()
                manifest[u] = {"sha256": sha, "utc": t}
                (d / (sha + ".json.gz")).write_bytes(gzip.compress(b, mtime=0))
        m.write_text(json.dumps(manifest, indent=2) + "\n")
    data = {}
    for u, v in json.loads(m.read_text()).items():
        b = gzip.decompress((d / (v["sha256"] + ".json.gz")).read_bytes())
        assert hashlib.sha256(b).hexdigest() == v["sha256"]
        data[u] = json.loads(b)
    return data


def main(d, offline=False):
    pts = {str(r["id"]): r for r in load_rows(ROOT / "population/points.jsonl")}
    ids = sorted(
        set(str(r["id"]) for r in load_rows(ROOT / "matching/false.jsonl.gz")), key=int
    )
    records = []
    for id in ids:
        r = pts[id]
        rid = int(re.search(r"/runs/(\d+)", r["run_url"])[1])
        args = {
            "model": r["model"],
            "scenario": "agentic-traces",
            "metric": "y_tpPerGpu",
            "gpus": r["hardware"],
            "precisions": r["precision"],
            "best": "false",
            "optimal": "false",
        }
        q = lambda p: BASE + "/api/v1/views/inference?" + urllib.parse.urlencode(p)
        urls = {
            "exact": q({**args, "runId": rid}),
            "asof": q({**args, "date": r["date"]}),
            "current": q(args),
            "filtered": q(
                {**args, "date": r["date"], "best": "true", "optimal": "true"}
            ),
            "detail": BASE + "/api/v1/benchmark-siblings?id=" + id,
        }
        records.append(
            dict(
                id=id,
                urls=urls,
                source_run=rid,
                model=r["model"],
                hardware=r["hardware"],
                framework=r["framework"],
                date=r["date"],
                precision=r["precision"],
                conc=r["conc"],
            )
        )
    urls = sorted({u for x in records for u in x["urls"].values()})
    data = get(d, urls, offline)
    for x in records:
        r = pts[x["id"]]
        m = r["metrics"]
        x["history_metrics"] = {
            k: m.get(k)
            for k in ("tput_per_gpu", "p90_intvty", "p90_full_response_itl", "p90_itl")
        }
        for k, url in x["urls"].items():
            obj = data[url]
            if k == "detail":
                x[k] = {
                    "source_run": obj["sku"]["github_run_id"],
                    "idPresent": any(
                        int(s["id"]) == int(x["id"]) for s in obj["siblings"]
                    ),
                }
                assert x[k]["idPresent"] and x[k]["source_run"] == x["source_run"]
                continue
            matches = [
                (s["hwKey"], p)
                for s in obj["series"]
                for p in s["points"]
                if int(p["id"]) == int(x["id"])
            ]
            assert len(matches) <= 1
            if matches:
                hw, p = matches[0]
                assert p["runId"] == x["source_run"] and p["concurrency"] == r["conc"]
                x["hwKey"] = hw
                x[k] = p
            else:
                x[k] = None
    out = d / "points.json"
    if offline:
        assert records == json.loads(out.read_text())
    else:
        out.write_text(json.dumps(records, indent=2) + "\n")
    for r in records:
        print(
            r["id"],
            r.get("hwKey"),
            r["exact"] and (r["exact"]["x"], r["exact"]["y"]),
            bool(r["asof"]),
            bool(r["current"]),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=pathlib.Path)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    main(args.directory, args.offline)
