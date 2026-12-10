"""Re-bind the three valid source bundles and compute their target field values from original ZIPs."""

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
OLDER = HERE.parents[1] / "agentx-ingest-idempotence"
OLD = OLDER / "oracle"
ARCHIVES = HERE.parents[1] / "agentx-history-correction"
EXPECTED = HERE / "expected.json"
SLOTS = {"439242": 34, "440062": 1, "445010": 2}


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sys.path.insert(0, str(OLD))
oracle = module("_old_metric_oracle", OLD / "recompute.py")
sys.path.pop(0)
timeline = module("_timeline", ARCHIVES / "seed/timeline.py")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sha_stream(f):
    h = hashlib.sha256()
    while buf := f.read(1024 * 1024):
        h.update(buf)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def digest(x):
    return sha(
        json.dumps(
            x, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    )


def normalized(x):
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, list):
        return [normalized(t) for t in x]
    if isinstance(x, dict):
        return {k: normalized(v) for k, v in x.items()}
    return x


def canonical(x):
    return sha(
        json.dumps(
            normalized(x),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    )


def require(v, why):
    if not v:
        raise ValueError(why)


def selected(path):
    n = PurePosixPath(path).name.lower()
    names = r"(recipe\.lock\.yaml|config\.yaml|fingerprint_.+\.json|trtllm_config_.+\.yaml|.+_config\.json|benchmark_command\.txt)"
    return n.endswith((".log", ".out")) or re.fullmatch(names, n)


def attachments(path):
    files = {}

    def add(key, f):
        p = PurePosixPath(key)
        require(
            ".." not in p.parts and not p.is_absolute(), "unexpected archive member"
        )
        require(str(p) not in files, "duplicate normalized member")
        files[str(p)] = sha_stream(f)

    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if selected(n):
                with z.open(n) as f:
                    add(n, f)
            if n == "srt-single-node-logs.tar.gz":
                with z.open(n) as f, tarfile.open(fileobj=f, mode="r|gz") as tar:
                    for m in tar:
                        if m.isfile() and selected(m.name):
                            with tar.extractfile(m) as member:
                                add(
                                    str(PurePosixPath("srt-single-node-logs") / m.name),
                                    member,
                                )
    # localeCompare orders benchmark_command.txt before benchmark.log in the tested runtime.
    # Use only the standard collation operation (no App imports).
    js = "console.log(JSON.stringify(JSON.parse(await Bun.stdin.text()).sort((a,b)=>a.localeCompare(b))))"
    names = json.loads(
        subprocess.check_output(
            ["bun", "-e", js], input=json.dumps(list(files)).encode()
        )
    )
    return {name: files[name] for name in names}


def build():
    require(__debug__, "unoptimized Python required to retain oracle assertions")
    out = {}
    old_values = load(OLD / "values.json")
    fields = {k: [] for k in SLOTS}
    with (OLD / "drift.csv").open() as f:
        for row in csv.DictReader(f):
            fields[row["point"]].append(row["field"])
    for b in load(ARCHIVES / "seed/expected.json"):
        if b["role"] != "replacement":
            continue
        point = str(b["point_id"])
        require(point in SLOTS and point not in out, "unexpected candidate")
        require(len(set(fields[point])) == SLOTS[point], "unexpected scope")
        for kind in ("raw", "bmk", "server_logs"):
            path = ARCHIVES / b[kind + "_zip_path"]
            with path.open("rb") as src:
                require(sha_stream(src) == b[kind + "_zip_sha256"], "ZIP digest")
        metrics, info = oracle.measure(b)
        require(metrics == old_values[point], "full oracle changed")
        src, path = (
            b["raw_artifact_name"],
            b["bmk_artifact_name"] + "/" + b["bmk_member"],
        )
        summary = [src + "/" + b["raw_member"], b["raw_member_sha256"]]
        pp = src + "/aiperf_artifacts/"
        with zipfile.ZipFile(ARCHIVES / b["raw_zip_path"]) as z:
            profile = z.read(b["profile_member"])
            csv_data = z.read("aiperf_artifacts/server_metrics_export.csv")
            raw = json.loads(z.read(b["raw_member"]))
            server_len = z.getinfo(
                "aiperf_artifacts/server_metrics_export.json"
            ).file_size
        require(raw["metadata"]["submission_valid"] is True, "only valid retry allowed")
        full_timeline, _ = timeline.build(profile)
        logs = attachments(ARCHIVES / b["server_logs_zip_path"])
        prim = (
            "results/server.log"
            if "results/server.log" in logs
            else "results/benchmark.log"
        )
        require(logs[prim] == b["server_log_primary_sha256"], "unexpected primary")
        logs_list = [
            [n, [b["server_logs_artifact_name"] + "/" + n, h]] for n, h in logs.items()
        ]
        bundle = [
            "agentx-source-v1",
            path,
            b["bmk_member_sha256"],
            [src + "/" + b["profile_member"], sha(profile)],
            [pp + "server_metrics_export.csv", sha(csv_data)],
            [pp + "server_metrics_export.json", info["server_sha256"]],
            logs_list,
        ]
        fp = digest([digest(bundle), 0, summary])
        older = load(OLDER / "replay/before" / (point + "-repeat.json"))["stages"][1]
        require(
            fp == older["row"]["agentx_source_sha256"],
            f"{point} wrong bundle fingerprint {fp}",
        )
        config = {k: v for k, v in older["config"].items() if k != "id"}
        slot = {
            k: older["row"][k]
            for k in (
                "benchmark_type",
                "offload_mode",
                "isl",
                "osl",
                "conc",
                "image",
                "recipe_fingerprint",
                "date",
                "workers",
            )
        }
        out[point] = dict(
            source_sha256=fp,
            source_run_id=b["source_run_id"],
            submission_valid=True,
            run_attempt=older["workflow"]["run_attempt"],
            config=config,
            slot=slot,
            raw_artifact_id=b["raw_artifact_id"],
            aggregate_artifact_id=b["bmk_artifact_id"],
            log_artifact_id=b["server_logs_artifact_id"],
            profile_sha256=sha(profile),
            profile_bytes=len(profile),
            profile_count=len(profile.splitlines()),
            timeline_sha256=canonical(full_timeline),
            server_metrics_sha256=info["server_sha256"],
            server_metrics_bytes=server_len,
            server_csv_sha256=sha(csv_data),
            primary_log_sha256=logs[prim],
            primary_log_name=prim,
            selected_log_count=len(logs),
            fingerprint_bundle=bundle,
            raw_summary=summary,
            fields={k: metrics[k]["value"] for k in fields[point]},
            oracle_count=len(metrics),
            counts=info["counts"],
            server_tokens={
                k: info[k] for k in ("gpu", "cpu", "prompt", "aggregate_denominator")
            },
        )
    require(out.keys() == SLOTS.keys(), "target set mismatch")
    return out


def catalog():
    result = build()
    require(result == load(EXPECTED), "identity/expected.json mismatch")
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.out:
        args.out.write_bytes(oracle.encode(build()))
    else:
        catalog()
        print(
            "3 source fingerprints, 241 metric values and 37 correction fields independently verified"
        )
