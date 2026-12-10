"""Check archived source, experiment receipts, database rows, and read-path rows."""

import hashlib
import json
import zipfile
from argparse import ArgumentParser
from pathlib import Path

from replay import B0, B1, COLLECTED, HERE, MERGE, PINS, R0, R1, SOURCE, F, load, verify

SCENARIOS = ("archive", "invert_flags", "missing_flag", "invert_times")


def read(id_, member=None):
    with zipfile.ZipFile(HERE / "archives" / f"{id_}.zip") as z:
        if member is None:
            assert len(z.namelist()) == 1
            member = z.namelist()[0]
        return json.loads(z.read(member))


def c24(v):
    return [x for x in (v if isinstance(v, list) else [v]) if x.get("conc") == 24]


def point(row):
    req = row["request_metrics"]
    return dict(
        total_requests_completed=row["num_requests_successful"],
        median_ttft=req["latency"]["ttft"]["p50"],
        median_e2el=req["latency"]["e2el"]["p50"],
        tput_per_gpu=req["throughput"]["per_gpu"]["total_tput_tps"],
        output_tput_per_gpu=req["throughput"]["per_gpu"]["output_tput_tps"],
    )


def main():
    parser = ArgumentParser()
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--versions", nargs="+", choices=PINS, default=list(PINS))
    parser.add_argument("--scenarios", nargs="+", choices=SCENARIOS, default=SCENARIOS)
    args = parser.parse_args()
    inv = verify()
    artifacts = inv[SOURCE]["artifacts"] + inv[MERGE]["artifacts"]
    assert len(inv[SOURCE]["artifacts"]) == 64 and len(artifacts) == 65
    assert sum(x["size_in_bytes"] for x in artifacts) == 183896278
    meta = {a["id"]: a for a in artifacts}
    assert COLLECTED == sorted(a["id"] for a in artifacts if a["name"] == "results_bmk")
    assert load(HERE / "pr.json")["merge_commit_sha"] == PINS["after"]
    first, second = [read(x, F) for x in (R0, R1)]
    assert first["metadata"]["submission_valid"] is False and first["metadata"][
        "submission_invalid_reasons"
    ] == ["run_cancelled"]
    assert second["metadata"]["submission_valid"] is True
    bad, good = [c24(read(x))[0] for x in (B0, B1)]
    assert all(
        "run_attempt" not in x and "submission_valid" not in json.dumps(x)
        for x in [bad, good]
    )
    assert c24(read(COLLECTED[-1])) == [good, bad]
    assert bad["recipe_fingerprint"] == good["recipe_fingerprint"]
    assert bad["num_requests_successful"] == first["request_count"]["avg"] == 1
    assert good["num_requests_successful"] == second["request_count"]["avg"] == 2543
    matrix = []
    for v in args.versions:
        for s in args.scenarios:
            key = f"{v}_{s}"
            base = args.results / key
            output = load(base.with_suffix(".json"))
            q = load(base.with_suffix(".query.json"))
            log = base.with_suffix(".txt").read_text()
            assert (output["commit"], output["scenario"]) == (PINS[v], s)
            baseline = args.results / f"{v}_archive.query.json"
            if s in ("invert_flags", "missing_flag") and baseline.exists():
                assert q == load(baseline), (key, "stored or read results changed")
            assert (
                q["all_count"] == 9
                and len(q["visible"]) == len(q["dated"]) == len(q["stored"]) == 1
            )
            expect_bad = v == "before" or s == "invert_times"
            raw_id, bmk_id = (R0, B0) if expect_bad else (R1, B1)
            metrics = point(bad if expect_bad else good)
            for path in ("stored", "visible", "dated"):
                m = q[path][0]["metrics"]
                assert "submission_valid" not in m
                assert all(m[k] == val for k, val in metrics.items()), (key, path)
                assert q[path][0]["recipe_fingerprint"] == bad["recipe_fingerprint"]
            kept = output["retained"]
            flags = (
                (True, False)
                if s == "invert_flags"
                else (False, None)
                if s == "missing_flag"
                else (False, True)
            )
            assert [kept[str(x)]["submission_valid"] for x in (R0, R1)] == list(flags)
            for id_ in (R0, R1, B0, B1):
                assert kept[str(id_)]["kept"] == (
                    v == "before" or id_ in (raw_id, bmk_id)
                ), (key, id_)
                reference = (
                    {B0: B1, B1: B0}.get(id_, id_) if s == "invert_times" else id_
                )
                assert kept[str(id_)]["created_at"] == meta[reference]["created_at"]
            assert ("Superseded retry copy" in log) == (v != "before")
            assert ("skipped 10 row(s) already held by per-job files" in log) == (
                v != "before"
            )
            assert (
                q["stored"][0]["run_attempt"] == 3
                and str(q["stored"][0]["github_run_id"]) == SOURCE
            )
            rec = load(base.with_suffix(".receipt.json"))
            assert not rec["errors"] and str(rec["runId"]) == SOURCE
            power = load(base.with_suffix(".power.json"))
            p = [x for x in power["points"] if x["identity"]["conc"] == 24]
            assert len(p) == 1
            power_id = B1 if v == "before" else bmk_id
            assert p[0]["artifact"]["path"].startswith(meta[power_id]["name"] + "/")
            with zipfile.ZipFile(HERE / "archives" / f"{power_id}.zip") as z:
                assert (
                    hashlib.sha256(z.read(z.namelist()[0])).hexdigest()
                    == p[0]["artifact"]["sha256"]
                )
            if v == "latest":
                report = load(base.with_suffix(".report.json"))
                assert report["status"] == "succeeded" and report["counts"][
                    "benchmark"
                ] == dict(new=9, duplicate=0, skipped=10, unmapped=0, failed=0)
            if s == "archive" and v in ("before", "after"):
                uncapped = load(HERE / "default-cap" / f"{key}.query.json")
                assert all(
                    uncapped["stored"][0]["metrics"][k] == val
                    for k, val in metrics.items()
                )
            matrix.append(
                dict(
                    case=key,
                    raw_id=raw_id,
                    bmk_id=bmk_id,
                    power_bmk_id=power_id,
                    flag=kept[str(raw_id)]["submission_valid"],
                    **metrics,
                )
            )
    print(
        json.dumps(
            dict(verified_archives=65, verified_cases=len(matrix), matrix=matrix),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
