"""Run pinned InferenceX post-processing on the original archived measurements."""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

from inputs import (
    BASE,
    CASES,
    HERE,
    IX,
    JOBS,
    LOG,
    OLD,
    SUMMARY,
    archive,
    check_archive,
    check_repo,
    historical,
    save,
    sha,
)

SOURCE = check_repo("InferenceX", IX) / "inferencex-e2e"
sys.path.insert(0, str(SOURCE))
from infx.bench.agentic import run
from infx.results.agentic.validate_agentic_result import validate_result


def variant(source, state):
    """Byte-level change only, preserving reasons, historical version and all other fields."""
    original = json.loads(source)
    assert original["metadata"]["submission_valid"] is False
    pattern = rb'("submission_valid"\s*:\s*)false'
    if state == "true":
        data, n = re.subn(pattern, rb"\1true", source)
        original["metadata"]["submission_valid"] = True
    elif state == "missing":
        data, n = re.subn(pattern + rb"\s*,", b"", source)
        del original["metadata"]["submission_valid"]
    elif state == "false":
        data, n = source, 1
    else:
        raise ValueError(state)
    assert n == 1 and original == json.loads(data)
    return data


def params(id, h):
    fields = {
        "hw": "RUNNER_TYPE",
        "conc": "CONC",
        "image": "IMAGE",
        "recipe_fingerprint": "RECIPE_FINGERPRINT",
        "model": "MODEL",
        "infmax_model_prefix": "MODEL_PREFIX",
        "framework": "FRAMEWORK",
        "precision": "PRECISION",
        "spec_decoding": "SPEC_DECODING",
        "spec_algorithm": "SPEC_ALGORITHM",
        "spec_draft_model": "SPEC_DRAFT_MODEL",
        "disagg": "DISAGG",
        "is_multinode": "IS_MULTINODE",
        "tp": "TP",
        "ep": "EP_SIZE",
        "pp": "PP_SIZE",
        "dcp_size": "DCP_SIZE",
        "pcp_size": "PCP_SIZE",
        "dp_attention": "DP_ATTENTION",
        "kv_offloading": "KV_OFFLOADING",
        "kv_p2p_transfer": "KV_P2P_TRANSFER",
        "num_gpus": "GPU_COUNT",
    }
    d = {v: str(h[k]) for k, v in fields.items() if h.get(k) != None}
    if b := h.get("kv_offload_backend"):
        d.update(
            KV_OFFLOAD_BACKEND=b["name"], KV_OFFLOAD_BACKEND_METADATA=json.dumps(b)
        )
    if router := h.get("router"):
        d["ROUTER_METADATA"] = json.dumps(router)
    if id in JOBS:
        job = JOBS[id]
        with ZipFile(OLD / "audit/inputs" / job["archive"]) as z:
            s = z.read(job["member"]).decode(errors="replace")
        counts = set(re.findall(r"\bGPU_COUNT\s*[:=]\s*(\d+)", s))
        assert len(counts) == 1
        d["GPU_COUNT"] = counts.pop()
        d["GITHUB_RUN_ATTEMPT"] = str(job["attempt"])
    else:
        assert id == "445010"
        jobs = json.loads((OLD / "publication/445010/jobs.json").read_bytes())
        d["GITHUB_RUN_ATTEMPT"] = str(jobs[0]["run_attempt"])
    return d


def diffs(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            sub = f"{path}/{k}"
            if k not in a:
                out.append([sub, "added"])
            elif k not in b:
                out.append([sub, "removed"])
            else:
                out += diffs(a[k], b[k], sub)
        return out
    return [[path, "changed"]] if a != b else []


def compute(c):
    old = historical(c)
    meta = check_archive(c, archive(c))
    params_ = params(c["id"], old)
    data = {}
    outputs = {}
    with tempfile.TemporaryDirectory() as temp:
        t = Path(temp)
        d = t / "results"
        d.mkdir()
        raw = d / "aiperf_artifacts"
        with ZipFile(archive(c)) as z:
            members = [SUMMARY, LOG] + [
                f
                for f in [
                    BASE + "server_metrics_export.json",
                    BASE + "server_metrics_export.csv",
                    "server.log",
                ]
                if f in z.namelist()
            ]
            for f in members:
                z.extract(f, d)
        original = (d / SUMMARY).read_bytes()
        for state in ("false", "true", "missing"):
            input_ = variant(original, state)
            (d / SUMMARY).write_bytes(input_)
            out = t / state
            plan = SimpleNamespace(
                power="off",
                required_metric_prefix=None,
                result_dir=d,
                output_dir=out,
                result_filename="row",
                replay=SimpleNamespace(artifact_dir=raw, concurrency=old["conc"]),
            )
            env = dict(
                PATH=os.defpath,
                HOME=temp,
                HF_HOME=temp,
                HF_HUB_OFFLINE="1",
                PYTHONDONTWRITEBYTECODE="1",
                PYTHONPATH=str(SOURCE),
                RESULT_DIR=str(d),
                AGENTIC_OUTPUT_DIR=str(out),
                RESULT_FILENAME="row",
                **params_,
            )
            rc = {}
            original_results = run._results

            def observe(python, environment, name, *args):
                code = original_results(python, environment, name, *args)
                rc[name] = code
                return code

            try:
                run._results = observe
                score0 = run._score(plan, sys.executable, env, 0)
                # Run the real children again with the alternate replay exit status.
                f = out / "row.json"
                first = f.read_bytes()
                f.unlink()
                prior = dict(rc)
                rc.clear()
                score1 = run._score(plan, sys.executable, env, 1)
                assert rc == prior and f.read_bytes() == first
            finally:
                run._results = original_results
            f = out / "row.json"
            val = f.read_bytes() if f.is_file() else None
            row = json.loads(val) if val else None
            assert row is not None and rc["agentic.process_agentic_result"] == 0
            assert (
                "submission_valid" not in json.dumps(row)
                and "benchmark_outcome" not in row
            )
            outputs[state] = row
            data[state] = dict(
                input_sha256=sha(input_),
                aggregate_sha256=sha(val),
                stage_codes=rc,
                score_with_replay_rc_0=score0,
                score_with_replay_rc_1=score1,
            )
        assert len({x["aggregate_sha256"] for x in data.values()}) == 1
        assert len({x["input_sha256"] for x in data.values()}) == 3
        assert (
            outputs["false"]["num_requests_successful"]
            == old["num_requests_successful"]
        )
        errors = validate_result(raw, float(run.FAILED_REQUEST_THRESHOLD))
    return (
        dict(
            source=meta,
            archive=os.path.relpath(archive(c), HERE),
            members=members,
            params=params_,
            failed_request_threshold=float(run.FAILED_REQUEST_THRESHOLD),
            validation_errors=errors,
            variants=data,
            changes_from_historical_aggregate=diffs(old, row),
            outcome_key="absent",
            submission_valid_key="absent",
        ),
        outputs,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE)
    args = ap.parse_args()
    records, rows = {}, {}
    for c in CASES:
        records[c["id"]], rows[c["id"]] = compute(c)
    save(args.out / "results.json", records)
    save(args.out / "aggregates.json", rows)
