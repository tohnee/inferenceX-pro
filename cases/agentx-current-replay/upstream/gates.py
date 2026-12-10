"""Validate pinned run metadata, collect benchmark rows, and compare wheel contents."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from inputs import CASES, HARNESS, HERE, IX, JOBS, OLD, archive, check_repo, save, sha

SOURCE = check_repo("InferenceX", IX) / "inferencex-e2e"
sys.path.insert(0, str(SOURCE))
from infx.workflows import reuse


def wheel():
    harness = check_repo("agentx-harness", HARNESS)
    info = json.loads((HERE / "package/release.json").read_bytes())
    filename = HERE / "package" / info["filename"]
    assert sha(filename.read_bytes()) == info["digests"]["sha256"]
    tag = subprocess.check_output(
        ["git", "-C", str(harness), "rev-parse", "agentx-v1.0.14^{}"], text=True
    ).strip()
    assert tag == HARNESS
    with ZipFile(filename) as z:
        files = [
            n for n in z.namelist() if n.startswith("aiperf/") and n.endswith(".py")
        ]
        delta = [
            n
            for n in files
            if not (p := harness / "src" / n).is_file() or p.read_bytes() != z.read(n)
        ]
    assert set(delta) == {"aiperf/__init__.py", "aiperf/_build_info.py"}
    return dict(
        pypi_url=info["url"],
        sha256=info["digests"]["sha256"],
        tag_commit=tag,
        module_count=len(files),
        non_identical=delta,
    )


def historical_rc(c):
    p = c["id"]
    if p in JOBS:
        job = JOBS[p]
        f = OLD / "audit/inputs" / job["archive"]
        name = job["member"]
        with ZipFile(f) as z:
            b = z.read(name)
        lines = [
            x
            for x in b.decode(errors="replace").splitlines()
            if re.search("agentic trace replay exited with code 1", x)
        ]
        assert lines
        return dict(
            replay_rc_observed=1,
            proof=lines[-1],
            job_log=os.path.relpath(f, HERE),
            job_member=name,
            job_member_sha256=sha(b),
        )
    assert p == "445010"
    f = HERE / "archives/38451594384-logs_attempt_1.zip"
    with ZipFile(f) as z:
        name = next(n for n in z.namelist() if b"11868038479" in z.read(n))
        b = z.read(name)
    lines = [
        x
        for x in b.decode(errors="replace").splitlines()
        if "Benchmark failed with exit code 1" in x
    ]
    assert lines
    with ZipFile(archive(c)) as z:
        log = z.read("benchmark.log").decode(errors="replace")
        assert (
            "AIPerf System Exit Errors" in log
            and "ProfileAborted" in log
            and "23/24 profiling requests failed" in log
        )
    return dict(
        replay_rc_observed=None,
        outer_rc_observed=1,
        replay_rc_inferred=1,
        proof=lines[-1],
        job_log=os.path.relpath(f, HERE),
        job_member=name,
        job_member_sha256=sha(b),
        job_log_url=c["raw"]["url"].split("/artifacts")[0] + "/logs_attempt_1.zip",
    )


def main(folder):
    sources = {
        r["source"]["id"]: r["source"]
        for r in json.loads((OLD / "audit/trace.json").read_bytes())
    }
    obj = json.loads((OLD / "publication/445010/chain.json").read_bytes())["source"]
    obj["status"] = json.loads((HERE.parent / "retry/inventory.json").read_bytes())[str(obj["id"])]["metadata"]["status"]
    sources[obj["id"]] = obj
    gates = {}
    aggregates = json.loads((folder / "aggregates.json").read_bytes())
    harness = json.loads((folder / "harness.json").read_bytes())
    results = json.loads((folder / "results.json").read_bytes())
    for c in CASES:
        rid, p = c["source_run"], c["id"]
        selected = {}
        # Check the run-validation predicate given a known original bmk artifact name.
        # The original authorization, full PR resolution, network access and push are out of scope.
        names = {c["sibling"]["artifact_name"]}
        reuse.artifact_names = lambda *a, names=names: names
        for label, pinned in [("pinned", True), ("unpinned", False)]:
            try:
                reuse.validate_reusable_run(
                    "SemiAnalysisAI/InferenceX",
                    "run-sweep.yml",
                    sources[rid],
                    "",
                    allow_failed=pinned,
                )
            except RuntimeError as e:
                selected[label] = dict(passed=False, error=str(e))
            else:
                selected[label] = dict(passed=True)
        assert selected["pinned"]["passed"]
        h = historical_rc(c)
        rc = harness[p]["replay_rc_implied_by_observed_errors"]
        row = results[p]["variants"]["false"]
        gates[p] = dict(
            source_run=rid,
            source_conclusion=sources[rid]["conclusion"],
            run_predicate=selected,
            historical=h,
            score_with_historical_rc=row["score_with_replay_rc_1"],
            score_with_current_rc=row[f"score_with_replay_rc_{rc}"],
        )
    # Explicitly run the same collect_results module as collect-results.yml, independently per state.
    collective = {}
    for state in ("false", "true", "missing"):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp) / "results"
            d.mkdir()
            for p in sorted(aggregates):
                save(d / f"{p}.json", aggregates[p][state])
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "infx.results.collect_results",
                    str(d),
                    "bmk",
                ],
                cwd=temp,
                env=dict(PATH=os.defpath, PYTHONPATH=str(SOURCE)),
                check=True,
            )
            b = (Path(temp) / "agg_bmk.json").read_bytes()
            rows = json.loads(b)
            assert rows == [aggregates[p][state] for p in sorted(aggregates)]
            collective[state] = dict(sha256=sha(b), count=len(rows))
    assert collective["false"] == collective["true"] == collective["missing"]
    return dict(package=wheel(), points=gates, collect_results=collective)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE)
    arg = parser.parse_args()
    save(arg.out / "gates.json", main(arg.out))
