"""Offline verification of production-only evidence. Local SQL replay is checked separately."""

import argparse
import gzip
import json
import re
import sys
import zipfile
from collections import Counter

from collect import APP_IDS, JOBS, MERGE_IDS, SOURCE_IDS, TARGETS, sha
from fingerprint import PREV, SOURCE, D, compare, read

OLD = SOURCE.parent / "agentx-validity-history"
sys.path.insert(0, str(PREV))
from inspection.public import urls
from seed.timeline import build

PUBLIC = PREV / "inspection/public"


def observed(path):
    val = read(PUBLIC / "http.json")[path]
    data = gzip.decompress((PUBLIC / (val["sha256"] + ".gz")).read_bytes())
    assert sha(data) == val["sha256"] and val["status"] == 200
    return json.loads(data)


def attachments():
    info = read(SOURCE / "pipeline/provenance.json")
    logs = read(PREV / "seed/server-logs.json")
    inv = {
        **read(SOURCE / "pipeline/inventory.json"),
        **read(SOURCE / "retry/inventory.json"),
    }
    result = {}
    for id, src in zip(TARGETS, SOURCE_IDS):
        bench_url, time_url, chart_url = urls(id)
        [p] = [r for r in observed(bench_url) if r["id"] == id]
        t = observed(time_url)
        matches = []
        for a in info[id]["candidates"]:
            raw = a["raw"]
            rawpath = SOURCE / raw["path"]
            assert sha(rawpath.read_bytes()) == raw["sha256"]
            with zipfile.ZipFile(rawpath) as z:
                profile = z.read("aiperf_artifacts/profile_export.jsonl")
                reconstructed, _ = build(profile)
            suffix = raw["name"].removeprefix("agentic_")
            [la] = [
                l for l in inv[src]["artifacts"] if l["name"] == "server_logs_" + suffix
            ]
            folder = "retry" if id == "445010" else "pipeline"
            archive = SOURCE / folder / "archives" / (str(la["id"]) + ".zip")
            assert "sha256:" + sha(archive.read_bytes()) == la["digest"]
            f = "results/benchmark.log" if id == "445010" else "results/server.log"
            with zipfile.ZipFile(archive) as z:
                log = z.read(f)
            counts = (
                [int(x) for x in re.findall(rb"pool_blocks=(\d+)", log)]
                if id == "440062"
                else []
            )
            scalar = bool(
                a["can_identify"]
                and len(a["stats"]) == (8 if id == "445010" else 18)
                and all(p["metrics"].get(k) == v for k, v in a["stats"].items())
                and p["metrics"]["tput_per_gpu"] == a["tput_per_gpu"]
                and p["metrics"]["total_requests_completed"] == a["completed"]
            )
            matches.append(
                dict(
                    aggregate_artifact_id=a["aggregate"]["id"],
                    raw_artifact_id=raw["id"],
                    server_log_artifact_id=la["id"],
                    primary_member=f,
                    server_log_sha256=sha(log),
                    attempt=a["producer_attempt"],
                    profile_rows=len(reconstructed["requests"]),
                    profile_sha256=sha(profile),
                    total_requests_completed=a["completed"],
                    tput_per_gpu=a["tput_per_gpu"],
                    submission_valid=a["submission_valid"],
                    atom_blocks=counts,
                    matches_primary=sha(log) == logs[id]["sha256"],
                    matches_profile=reconstructed == t,
                    matches_metrics=scalar,
                )
            )
        [s] = [x for x in matches if x["matches_metrics"]]
        [l] = [x for x in matches if x["matches_primary"]]
        [r] = [x for x in matches if x["matches_profile"]]
        assert l == r and s["submission_valid"] is False
        assert (r != s) == (id != "445010")
        assert (
            r["raw_artifact_id"]
            == read(D / "profile-matches.json")[id]["matched_artifact"]
        )
        result[id] = dict(
            observed=logs[id]["fetched_utc"],
            scalar_artifact=s["aggregate_artifact_id"],
            log_artifact=l["server_log_artifact_id"],
            profile_artifact=r["raw_artifact_id"],
            scalar_attempt=s["attempt"],
            attachments_attempt=l["attempt"],
            mixed=r != s,
            candidates=matches,
        )
    return result


def chronology():
    jobs = read(D / "initial.json")["apps"]
    original = {str(x["source"]["id"]): x for x in read(OLD / "audit/trace.json")}
    for p, src, merge, run, job in zip(TARGETS, SOURCE_IDS, MERGE_IDS, APP_IDS, JOBS):
        r = jobs[p]
        assert (
            r["source_run_id"],
            r["merge_run_id"],
            str(r["run"]["id"]),
            str(r["job"]["id"]),
        ) == (src, merge, run, job)
        assert (
            r["run"]["conclusion"] == "success"
            and r["run"]["event"] == "repository_dispatch"
        )
        if p != "445010":
            assert (
                r["job_log_http"] == 410
                and r["run_log_http"] == 410
                and r["artifact_count"] == 0
            )
            [dispatch] = original[src]["production_dispatches"]
            assert (
                dispatch["app_candidates"][0]["head_sha"] == r["run"]["head_sha"]
                and len(dispatch["app_candidates"]) == 1
            )
            assert [line["text"].split('"')[3] for line in dispatch["lines"]] == [
                src,
                merge,
                "production",
            ]
        else:
            assert r["job_log_http"] == 200 and r["artifact_count"] == 1
            assert (
                "sha256:" + sha((OLD / "publication/445010/power.zip").read_bytes())
                == r["artifacts"][0]["digest"]
            )
    log = read(D / "october-steps.json")
    assert log["source_sha256"] == jobs["445010"]["job_log_sha256"]
    event = {x["line"]: x["text"] for x in log["excerpts"]}
    target = {
        366: "Selected ingest target: production",
        674: "[5/11]",
        680: "benchmark rows: +1 new",
        702: "server_logs linked",
        710: "[6/11]",
        716: "benchmark rows: +0 new, 1 dup",
        719: "timeline_requests=289",
        733: "assembled trace_replay_id=3859",
        735: "linked benchmark rows",
        738: "done (",
        743: "skipping blob insert",
        1122: "[445010]",
    }
    for line, text in target.items():
        assert text in event[line], (line, text)
    [batch] = [x for x in event.values() if "[11/11]" in x]
    assert "results_bmk" in batch and "tput=0" in event[1122]
    assert read(D / "integrity.json")["rows"]["445010"]["point"]["trace_id"] == "3859"
    for id, data in read(D / "server-metrics.json").items():
        assert (
            data["linux_gzip_md5"]
            == read(D / "integrity.json")["rows"][id]["point"]["server_hash"]
        )
    w = read(D / "backfills.json.gz")
    first = next(r for r in w if any(not a["expired"] for a in r["artifacts"]))
    assert first["id"] == read(D / "integrity.json")["run"]["id"]
    named = [
        r
        for r in w
        if any(src in r["display_title"] for src in SOURCE_IDS)
        and "(production)" in r["display_title"]
    ]
    assert [r["id"] for r in named] == [33716864129, 33773888279]
    return {r["display_title"]: r["id"] for r in named}


def census():
    m = read(D / "manual.json.gz")
    group = read(D / "census.json.gz")["workflows"]
    assert len(m) == group["ingest"]["total"] + group["agentic"]["total"] == 29
    assert all(not v["target_sources_present"] for r in m for v in r["groups"].values())
    summary = dict(manual_logs=dict(Counter(str(r["status"]) for r in m)))
    if (D / "dispatch-inputs.json.gz").is_file():
        known = read(D / "dispatches.json.gz")
        rows = [r for a in known.values() for r in a]
        trace = read(D / "dispatch-inputs.json.gz")
        kept = {r["id"] for r in rows if r["display_title"] == "ingest-agentic-results"}
        assert len(trace) == len(kept) == 654 and {r["id"] for r in trace} == kept
        matched = [r for r in trace if set(r["inputs"]) & set(SOURCE_IDS)]
        assert [str(r["id"]) for r in matched] == [APP_IDS[-1]]
        assert all((r["status"] == 200) == bool(r["inputs"]) for r in trace)
        summary.update(
            dispatch_total=len(rows),
            agentic_dispatch=len(kept),
            dispatch_logs=dict(Counter(str(r["status"]) for r in trace)),
            textual_hits=[r for r in trace if r["match"]],
            matching_inputs=matched,
        )
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = attachments()
    data = dict(public=result, named_recompute=chronology(), census=census())
    compare(D / "summary.json", data, args.write)
    print(
        "Verified three production chains, candidate-by-candidate profile and primary log, 8 or 18 scalar statistics and October job chronology."
    )
