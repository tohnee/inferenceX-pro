"""下载指定线上视图响应以逐点对照本地正式 GET 结果。只读。"""

import argparse
import concurrent.futures
import datetime
import gzip
import hashlib
import json
import pathlib
import subprocess
import urllib.parse

BASE = "https://inferencex.semianalysis.com"
TARGETS = {
    "439301": ("2026-08-08", "mi325x", "fp8", "31229823255"),
    "440062": ("2026-08-19", "mi355x", "fp4", "31765309673"),
}
HISTORY = "/api/v1/benchmarks/history?model=glm5.2&benchmarkType=agentic_traces"


def captures():
    paths = {}
    model = {"model": "glm5.2"}
    sc = {**model, "scenario": "agentic-traces"}
    for id, (date, gpu, precision, run) in TARGETS.items():
        base = {**sc, "metric": "y_tpPerGpu", "gpus": gpu, "precisions": precision}
        all_flags = {"best": "false", "optimal": "false"}
        path = {}
        for key, time in [
            ("historical", {"date": date}),
            ("latest", {}),
            ("run", {"runId": run}),
        ]:
            path[key + "-rows"] = "/api/v1/benchmarks?" + urllib.parse.urlencode(
                {**model, **time, **({"exactRun": "true"} if key == "run" else {})}
            )
            views = {
                "all": {**base, **all_flags},
                "front": {**base, "best": "true", "optimal": "true"},
                "model-throughput": {
                    **sc,
                    "metric": "y_tpPerGpu",
                    "precisions": "fp4,fp8",
                },
                "model-rental": {**sc, "precisions": "fp4,fp8"},
                "api-defaults": sc,
            }
            if key == "run":
                views = {k: v for k, v in views.items() if k in ["all", "front"]}
            for name, params in views.items():
                path[key + "-" + name] = (
                    "/api/v1/views/inference?"
                    + urllib.parse.urlencode({**params, **time})
                )
        paths[id] = path
    return paths


def fetch(path):
    result = subprocess.check_output(
        [
            "curl",
            "-fLSs",
            "--compressed",
            "--retry",
            "3",
            "--max-time",
            "60",
            BASE + path,
        ]
    )
    if result[:2] == bytes([31, 139]):
        result = gzip.decompress(result)
    return result, datetime.datetime.now(datetime.timezone.utc).isoformat()


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    paths = captures()
    urls = sorted({HISTORY} | {x for p in paths.values() for x in p.values()})
    manifest = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for path, (body, ts) in zip(urls, pool.map(fetch, urls)):
            digest = hashlib.sha256(body).hexdigest()
            manifest[path] = {"utc": ts, "sha256": digest, "bytes": len(body)}
            (out / (digest + ".json.gz")).write_bytes(gzip.compress(body, mtime=0))
    rows = json.loads(
        gzip.decompress((out / (manifest[HISTORY]["sha256"] + ".json.gz")).read_bytes())
    )
    anonymous = {}
    for r in sorted(rows, key=lambda x: int(x["id"])):
        run = r["workflow_run_id"]
        if r["run_url"] or run in anonymous:
            continue
        body, utc = fetch("/api/v1/reproduce?id=" + str(r["id"]))
        doc = json.loads(body)
        assert str(doc["id"]) == str(r["id"])
        anonymous[run] = {
            name: doc["run"].get(name)
            for name in ("github_run_id", "run_attempt", "head_sha")
        }
        anonymous[run].update(
            representative_id=r["id"],
            method="reproduce",
            utc=utc,
            body_sha256=hashlib.sha256(body).hexdigest(),
        )
    (out / "anonymous-runs.json").write_text(json.dumps(anonymous, indent=2) + "\n")
    (out / "http.json").write_text(
        json.dumps(
            dict(origin=BASE, history=HISTORY, queries=paths, responses=manifest),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=pathlib.Path)
    main(ap.parse_args().out)
