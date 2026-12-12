"""Publication, attempt selection and server counters on offline AIPerf artifacts."""

import json
import os
import subprocess
import sys

import pytest

from infx.results.agentic.artifacts import (
    check_profile_counts,
    load_records_with_accounting,
    resolve_profile_dir,
)
from infx.results.agentic.request_metrics import compute_workload_stats, replayed_trace_ids
from infx.results.agentic.server_metrics import compute_server_metrics
from infx.results.agentic.validate_agentic_result import validate_result


def write(directory, summary, data):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "profile_export_aiperf.json").write_text(json.dumps(summary))
    (directory / "profile_export.jsonl").write_text("".join(json.dumps(x) + "\n" for x in data))


def request(key, **meta):
    return {"metadata": {"x_request_id": key, **meta}}


@pytest.mark.parametrize("problem", ["missing", "duplicate", "server", "summary", "ambiguous"])
def test_processor_and_validation_cli_reject_same_inconsistent_attempt(tmp_path, problem):
    root = tmp_path / "aiperf_artifacts"
    d = root / "profile_runs/run_0001"
    summary = {"benchmark_id": "x", "request_count": {"avg": 2}}
    records = [request("1"), request("2")]
    if problem == "missing":
        records.pop()
    elif problem == "duplicate":
        records[1] = records[0]
    elif problem == "summary":
        summary["completed_request_count"] = {"avg": 3}
    elif problem == "ambiguous":
        write(root / "run_2", summary, records)
    write(d, summary, records)
    if problem == "server":
        (d / "server_metrics_export.json").write_text('{"benchmark_id":"y"}')
    env = dict(
        os.environ,
        RESULT_DIR=str(tmp_path),
        AGENTIC_OUTPUT_DIR=str(tmp_path),
        RESULT_FILENAME="agg",
    )
    for args in (
        ["process_agentic_result"],
        ["validate_agentic_result", str(root), "--failed-request-threshold", "0.1"],
    ):
        proc = subprocess.run(
            [sys.executable, "-m", "infx.results.agentic." + args[0], *args[1:]],
            capture_output=True,
            text=True,
            env=env,
        )
        assert proc.returncode == 1
        assert "ERROR:" in proc.stderr and "Traceback" not in proc.stderr
    assert not (tmp_path / "agg.json").exists()


def test_nested_attempt_and_explicit_verdict(tmp_path, monkeypatch):
    d = tmp_path / "profile_runs/run_0001"
    summary = {
        "request_count": {"avg": 1},
        "metadata": {"submission_valid": False, "submission_invalid_reasons": ["warmup"]},
    }
    write(d, summary, [request("1")])
    assert resolve_profile_dir(tmp_path) == d
    assert "warmup" in validate_result(tmp_path, 0)[0]
    write(tmp_path / "run_2", {"request_count": {"avg": 1}}, [request("1")])
    monkeypatch.setenv("AIPERF_PROFILE_RUN", "run_2")
    assert validate_result(tmp_path, 0) == []


def test_phase_local_ids_and_skipped_rows(tmp_path):
    detail = [
        request("a"),
        request("a", benchmark_phase="warmup") | {"error": "warm"},
        request("x", context_overflow_skip=True),
        request("y", was_cancelled=True),
        request("a", phase_index=2),
        request("e") | {"error": "failed"},
    ]
    write(tmp_path, {}, detail)
    _, stats = load_records_with_accounting(tmp_path / "profile_export.jsonl")
    assert (
        stats["records_error_dropped"]
        == stats["records_skipped"]
        == stats["records_cancelled"]
        == 1
    )
    check_profile_counts(
        {
            "request_count": {"avg": 2},
            "completed_request_count": {"avg": 3},
            "error_request_count": {"avg": 1},
        },
        stats,
    )


def test_subagent_uses_original_outer_and_inner_positions():
    trace = {
        "id": "A",
        "requests": [
            {"type": "n", "out": 10},
            {"type": "subagent", "requests": [{"type": "tool"}, {"type": "n", "out": 90}]},
            {"type": "n", "out": 30},
        ],
    }
    rows = [
        request("a", source_trace_id="A", source_outer_idx=0),
        request(
            "b",
            conversation_id="alias::sa:c",
            source_trace_id="A",
            source_outer_idx=1,
            source_inner_idx=1,
            turn_index=0,
        ),
        request(
            "c", source_trace_id="A", source_kind="weka_flat", source_outer_idx=2, turn_index=0
        ),
        request("d", conversation_id="A::sa:legacy", turn_index=0),
    ]
    assert replayed_trace_ids(rows) == {"A"}
    _, tokens = compute_workload_stats(rows, [trace])
    assert tokens["output_expected"]["mean"] == pytest.approx(130 / 3)
    assert tokens["output_expected"]["unmatched"] == 1


@pytest.mark.parametrize(
    "hits, prompt, rates",
    [
        ([0, 10], 100, (0, 0.1)),
        ([20, 0], 100, (0.2, 0)),
        ([20, 1], 20, (None, None)),
        ([10], None, (None, None)),
    ],
)
def test_cache_source_zero_and_unknown(hits, prompt, rates):
    data = {
        "sglang:cached_tokens": {
            "series": [
                {"labels": {"cache_source": source}, "stats": {"total": n}}
                for source, n in zip(("device", "host"), hits)
            ]
        }
    }
    if prompt is not None:
        data["sglang:prompt_tokens"] = {"series": [{"stats": {"total": prompt}}]}
    flat, _, _ = compute_server_metrics({"metrics": data}, framework="sglang", records=[])
    assert (flat["server_gpu_cache_hit_rate"], flat["server_cpu_cache_hit_rate"]) == rates
    assert flat["server_external_cache_hit_rate"] == rates[1]


@pytest.mark.parametrize(("warm_miss", "expected"), [(10, 0.8), (11, None)])
def test_warmup_removal_needs_same_server_and_balanced_work(warm_miss, expected):
    def series(count, windows, **labels):
        return {
            "endpoint_url": "http://engine/metrics",
            "labels": {"engine_type": "unified", "model_name": "test", **labels},
            "stats": {"total": count},
            "timeslices": [
                {"start_ns": t, "end_ns": t + 1, "total": n, "rate": n} for t, n in windows
            ],
        }

    def phase(warm):
        hits = 30 if warm else 110
        miss = warm_miss if warm else 30
        windows = [(8, 30)] if warm else [(1, 0), (8, 30), (10, 80)]
        return {
            "sglang:cached_tokens": {"series": [series(hits, windows, cache_source="device")]},
            "sglang:prompt_tokens": {"series": [series(100, [(10, 100)])]},
            "sglang:realtime_tokens": {
                "series": [
                    series(hits, windows, mode="prefill_cache"),
                    series(miss, [(8 if warm else 10, miss)], mode="prefill_compute"),
                ]
            },
        }

    flat, nested, _ = compute_server_metrics(
        {"metrics": phase(False), "warmup_metrics": phase(True)}, framework="sglang", records=[]
    )
    assert flat["server_gpu_cache_hit_rate"] == expected
    assert nested["cache_window"]["observed"]["device"] == 110
    assert nested["cache_window"]["status"] == ("warmup_removed" if expected else "unresolved")
