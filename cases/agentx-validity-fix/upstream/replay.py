"""Run the real producer CLI locally, using archived inputs from the preceding replay."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
FIX = HERE.parent
PRIOR = FIX.parent / "agentx-current-replay"
BASE = "86b4838bee9107d22b839914aee3bf01a3b823d7"
HEAD = "0251afebf1efd906478c4b74f8dd906d71fcf334"
PATCH = FIX / "patches/InferenceX.patch"
REPO = Path(os.getenv("INFERENCEX_REPO", FIX.parents[1] / "InferenceX"))
REF = json.loads((PRIOR / "upstream/results.json").read_bytes())
OLD_ROWS = json.loads((PRIOR / "upstream/aggregates.json").read_bytes())
SUMMARY = "aiperf_artifacts/profile_export_aiperf.json"
LOG = "aiperf_artifacts/profile_export.jsonl"
FIELDS = {"submission_valid", "submission_invalid_reasons"}
STATES = {"false": False, "true": True, "missing": None}
RETRY = "445010-attempt2"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def write(p, obj):
    p.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf8",
    )


def snapshot(dst, patched):
    dst.mkdir()
    b = subprocess.check_output(
        ["git", "-C", REPO, "archive", BASE, "inferencex-e2e/infx"]
    )
    with tarfile.open(fileobj=io.BytesIO(b)) as tf:
        for f in tf:
            if f.isfile() and f.name.endswith(".py"):
                assert ".." not in Path(f.name).parts and not f.name.startswith("/")
                tf.extract(f, dst)
    if patched:
        subprocess.run(["git", "apply", "--check", str(PATCH)], cwd=dst, check=True)
        subprocess.run(["git", "apply", str(PATCH)], cwd=dst, check=True)
    return dst / "inferencex-e2e"


def environment(source, d):
    return dict(
        PATH=os.defpath,
        HOME=str(d),
        PYTHONPATH=str(source),
        HF_HOME=str(d),
        HF_HUB_OFFLINE="1",
        PYTHONDONTWRITEBYTECODE="1",
    )


def cli(source, d, module, *args, params=None):
    env = environment(source, d)
    env.update(params or {})
    p = subprocess.run(
        [sys.executable, "-m", "infx.results." + module, *map(str, args)],
        cwd=d,
        env=env,
        capture_output=True,
    )
    if p.returncode:
        print(p.stderr.decode(errors="replace"), file=sys.stderr)
    p.check_returncode()
    return p.stdout


def inputs():
    data = {}
    for k, c in REF.items():
        path = PRIOR / "upstream" / c["archive"]
        data[k] = dict(
            path=path,
            params=c["params"],
            artifact_sha=c["source"]["zip_sha256"],
            members=c["members"],
        )
    path = PRIOR / "retry/archives/11874120780.zip"
    m = next(
        x
        for x in json.loads((PRIOR / "retry/inventory.json").read_bytes())[
            "38451594384"
        ]["artifacts"]
        if x["id"] == 11874120780
    )
    with ZipFile(path) as z:
        members = [f for f in REF["445010"]["members"] if f in z.namelist()]
    data[RETRY] = dict(
        path=path,
        params={**REF["445010"]["params"], "GITHUB_RUN_ATTEMPT": "2"},
        artifact_sha=m["digest"].removeprefix("sha256:"),
        members=members,
    )
    return data


def variant(raw, state):
    data = json.loads(raw)
    m = data["metadata"]
    if state == "missing":
        del m["submission_valid"]
        pat = rb'"submission_valid"\s*:\s*(?:true|false)'
        b, n = re.subn(pat + rb"\s*,", b"", raw)
        if not n:
            b, n = re.subn(rb",\s*" + pat, b"", raw)
    else:
        m["submission_valid"] = STATES[state]
        b, n = re.subn(
            rb'("submission_valid"\s*:\s*)(?:true|false)', rb"\1" + state.encode(), raw
        )
    assert n == 1 and json.loads(b) == data
    return b


def replay(source, key, case, patched):
    rows = {}
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        assert sha(case["path"].read_bytes()) == case["artifact_sha"]
        with ZipFile(case["path"]) as z:
            for f in case["members"]:
                z.extract(f, d)
        raw = (d / SUMMARY).read_bytes()
        m = json.loads(raw)["metadata"]
        assert m["submission_valid"] is (key == RETRY)
        for state, valid in STATES.items():
            b = variant(raw, state)
            if key in REF:
                assert sha(b) == REF[key]["variants"][state]["input_sha256"]
            (d / SUMMARY).write_bytes(b)
            params = dict(
                RESULT_DIR=str(d),
                RESULT_FILENAME="result",
                AGENTIC_OUTPUT_DIR=str(d / state),
                **case["params"],
            )
            cli(source, d, "agentic.process_agentic_result", params=params)
            val = (d / state / "result.json").read_bytes()
            row = json.loads(val)
            if patched:
                assert row.get("submission_valid", "absent") is valid and row[
                    "submission_invalid_reasons"
                ] == m.get("submission_invalid_reasons", [])
            else:
                assert not (row.keys() & FIELDS)
            old = {k: v for k, v in row.items() if k not in FIELDS}
            if key in OLD_ROWS:
                assert old == OLD_ROWS[key][state], (key, state)
                if not patched:
                    assert sha(val) == REF[key]["variants"][state]["aggregate_sha256"]
            else:
                with ZipFile(PRIOR / "retry/archives/11874035970.zip") as z:
                    original = json.loads(z.read(z.namelist()[0]))
                assert (
                    old["num_requests_successful"]
                    == original["num_requests_successful"]
                )
                assert (
                    old["request_metrics"]["throughput"]
                    == original["request_metrics"]["throughput"]
                )
                assert old["recipe_fingerprint"] == original["recipe_fingerprint"]
            rows[state] = row
            checks[state] = dict(
                input_sha256=sha(b),
                aggregate_sha256=sha(val),
                carried={f: row[f] for f in sorted(FIELDS) if f in row},
            )
        assert len(set(x["aggregate_sha256"] for x in checks.values())) == (
            3 if patched else 1
        )
    return rows, dict(
        archive=os.path.relpath(case["path"], HERE),
        archive_sha256=case["artifact_sha"],
        raw_sha256=sha(raw),
        states=checks,
    )


def collect(source, rows):
    # Keep all candidates, including both attempts of #445010, for row-level admission downstream.
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        input_ = d / "inputs"
        input_.mkdir()
        cases = list((r["false"] if p != RETRY else r["true"]) for p, r in rows.items())
        for i, row in enumerate(cases):
            # As in actions/download-artifact, keep separate artifact directories, same basename allowed.
            dest = input_ / ("bmk_agentic_" + str(i))
            dest.mkdir()
            write(dest / "row.json", row)
        cli(source, d, "collect_results", str(input_), "bmk")
        out = json.loads((d / "agg_bmk.json").read_bytes())
        assert out == cases
        return dict(
            rows=len(out),
            attempts=[r["run_attempt"] for r in out[-2:]],
            flags=[r.get("submission_valid") for r in out],
            sha256=sha((d / "agg_bmk.json").read_bytes()),
        )


def run(variant_, dest):
    patched = variant_ == "after"
    rows = {}
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        source = snapshot(Path(tmp) / "source", patched)
        for key, case in inputs().items():
            print(f"{variant_} #{key}", flush=True)
            rows[key], checks[key] = replay(source, key, case, patched)
            if key == "445010" and patched:
                write(dest / "aggregates.json", rows)
        collection = collect(source, rows)
    write(
        dest / f"{variant_}.json",
        dict(
            base=BASE,
            patched_commit=HEAD if patched else None,
            patch_sha256=sha(PATCH.read_bytes()) if patched else None,
            checks=checks,
            collection=collection,
        ),
    )
    if patched:
        write(dest / "retry-aggregates.json", rows[RETRY])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=HERE)
    p.add_argument("--mode", choices=["before", "after", "all"], default="all")
    a = p.parse_args()
    a.out.mkdir(exist_ok=True, parents=True)
    for mode in ("after", "before"):
        if a.mode in (mode, "all"):
            run(mode, a.out)
