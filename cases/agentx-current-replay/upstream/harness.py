"""Replay current harness predicates over historical exported signals and configuration.

No requests are sent. The adapters below replace only tracker storage, message delivery
and shutdown side effects. Decision functions are imported from the actual repository
(or alternatively the pinned release wheel).
"""
import argparse
import asyncio
import datetime
import json
import sys
from pathlib import Path
from types import SimpleNamespace as Obj
from zipfile import ZipFile

from inputs import CASES, HARNESS, HERE, LOG, SUMMARY, archive, check_repo, save

if "--wheel" not in sys.argv:
    sys.path.insert(0, str(check_repo("agentx-harness", HARNESS) / "src"))
else:
    from importlib.metadata import version

    assert version("agentx-harness") == "1.0.14"
from aiperf.common.scenario.validator import apply_scenario
from aiperf.config.resolution.plan import BenchmarkRun
from aiperf.controller.system_controller import SystemController
from aiperf.exporters.aggregate.aggregate_base_exporter import (
    _build_run_metadata_dict,
    compute_submission_outcome,
)
from aiperf.metrics.accumulator import MetricRecordsData, MetricsAccumulator
from aiperf.records.records_manager import AccumulatorType, CreditPhase, RecordsManager


def noop(*args, **kwargs):
    pass


async def async_noop():
    pass


async def replay(case):
    with ZipFile(archive(case)) as z:
        summary = json.loads(z.read(SUMMARY))
        log = z.read(LOG).splitlines()
    run = BenchmarkRun(
        benchmark_id=summary["benchmark_id"],
        cfg=summary["input_config"],
        artifact_dir=HERE,
        random_seed=summary["run_info"].get("random_seed"),
    )
    cfg = apply_scenario(run)
    (phase,) = run.cfg.get_profiling_phases()
    acc = MetricsAccumulator(run)
    n = errors = 0
    dt = datetime.datetime.fromisoformat(summary["start_time"]).replace(
        tzinfo=datetime.timezone.utc
    )
    start = int(dt.timestamp()) * 10**9 + dt.microsecond * 1000
    stats = Obj(start_ns=start, requests_end_ns=None, phase_index=None)
    tracker = Obj(
        total_records_for_phase=lambda *a: n,
        error_records_for_phase=lambda *a: errors,
        create_stats_for_phase=lambda *a: stats,
    )
    shutdown = Obj(
        _exit_errors=[],
        _abort_recorded=False,
        warning=noop,
        error=noop,
        debug=noop,
        trace_or_debug=noop,
        _result_join_coordinator=Obj(complete_domain=noop),
        _check_and_trigger_shutdown=async_noop,
    )

    async def cancel(reason, detail):
        await SystemController._record_abort_on_profile_cancel(
            shutdown,
            Obj(reason=reason, reason_detail=detail, service_id="records_manager"),
        )
        return True

    mgr = Obj(
        run=run,
        _accumulators={AccumulatorType.METRIC_RESULTS: acc},
        _iter_concrete_phase_stats=lambda *a: [],
        _has_multiple_phase_instances=lambda *a: False,
        _records_tracker=tracker,
        _failed_request_threshold=phase.failed_request_threshold,
        _failed_request_grace_floor=max(phase.concurrency, 10),
        _failed_request_abort_triggered=False,
        info=noop,
        warning=noop,
        error=noop,
        _request_profile_cancel=cancel,
    )
    for line in log:
        row = json.loads(line)
        m = row["metadata"]
        signal = {}
        for k in ("time_to_first_token", "inter_token_latency"):
            if v := row["metrics"].get(k):
                assert v["unit"] == "ms"
                signal[k] = round(v["value"] * 10**6)
        record = MetricRecordsData(metadata=m, metrics=signal, error=row.get("error"))
        await acc.process_record(record)
        if m["benchmark_phase"] == "profiling":
            n += 1
            errors += int(row.get("error") is not None)
            await RecordsManager._maybe_trigger_failed_request_abort(
                mgr, CreditPhase.PROFILING
            )
    cancelled = mgr._failed_request_abort_triggered
    assert cancelled == summary["was_cancelled"]
    coverage, fatal = RecordsManager._validate_profile_metric_duration_coverage(
        mgr, CreditPhase.PROFILING, cancelled
    )
    await SystemController._on_process_records_result_message(
        shutdown,
        Obj(
            service_id="records_manager",
            results=Obj(errors=[], results=Obj(records=[]), fatal_errors=fatal),
        ),
    )
    reasons = ["insufficient_profile_metric_coverage"] if fatal else []

    def num(name):
        return int((summary.get(name) or {}).get("avg") or 0)

    total = num("request_count") + num("error_request_count")
    assert n == total and errors == num("error_request_count")
    valid, reason = compute_submission_outcome(
        scenario_name=run.cfg.scenario,
        validator_submission_valid=cfg.submission_valid,
        validator_reasons=cfg.submission_invalid_reasons,
        total_responses=total + num("skipped_context_overflow_count"),
        context_overflow_count=num("context_overflow_count"),
        was_cancelled=cancelled,
        runtime_invalid_reasons=reasons,
    )
    md = _build_run_metadata_dict(
        scenario_name=run.cfg.scenario,
        submission_valid=valid,
        submission_invalid_reasons=reason,
    )
    original = summary["metadata"]
    for c0, c1 in zip(
        original.get("metric_duration_coverage", []), coverage, strict=True
    ):
        for key in ("ttft_ratio", "inter_token_latency_ratio"):
            assert abs(c0[key] - getattr(c1, key)) < 1e-9
    return dict(
        scenario=cfg.scenario_name,
        scenario_config_valid=cfg.submission_valid,
        log_entries=len(log),
        profiling=n,
        errors=errors,
        live_threshold=mgr._failed_request_threshold,
        grace_floor=mgr._failed_request_grace_floor,
        live_cancel=cancelled,
        coverage=[c.model_dump(mode="json") for c in coverage],
        historical_coverage=original.get("metric_duration_coverage"),
        historical_valid=original["submission_valid"],
        historical_reasons=original["submission_invalid_reasons"],
        validity_from_current_predicates=md,
        controller_errors=[
            dict(type=x.error_details.type, message=x.error_details.message)
            for x in shutdown._exit_errors
        ],
        replay_rc_implied_by_observed_errors=int(bool(shutdown._exit_errors)),
    )


async def main():
    return {c["id"]: await replay(c) for c in CASES}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "harness.json")
    ap.add_argument("--wheel", action="store_true")
    args = ap.parse_args()
    save(args.out, asyncio.run(main()))
