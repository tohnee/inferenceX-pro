"""File discovery and loading for the AgentX result and power CLIs."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path
from typing import Any

_AFTER_ID_KEY = re.compile(r'[ \t\r\n]*(:[ \t\r\n]*(?:"([^"]*)")?)?')


def resolve_profile_dir(base: Path, run: str | None = None) -> Path:
    """Resolve one attempt as a unit, including incomplete/stale attempts in ambiguity checks."""
    files = (
        "profile_export.jsonl",
        "profile_export_aiperf.json",
        "server_metrics_export.json",
        "server_metrics_export.csv",
    )
    paths = [base]
    if base.is_dir():
        paths.extend(sorted(p for p in base.iterdir() if p.is_dir()))
        paths.extend(sorted(p for p in base.glob("profile_runs/run_*") if p.is_dir()))
    candidates = [p for p in paths if any((p / name).is_file() for name in files)]
    selector = run if run is not None else os.getenv("AIPERF_PROFILE_RUN")
    if selector:
        matches = [p for p in candidates if selector in (p.relative_to(base).as_posix(), p.name)]
        if len(matches) == 1:
            return matches[0]
        raise ValueError(f"AIPERF_PROFILE_RUN={selector!r} must select one run below {base}")
    if len(candidates) > 1:
        names = ", ".join(p.relative_to(base).as_posix() for p in candidates)
        raise ValueError(f"ambiguous AIPerf runs ({names}) in {base}; set AIPERF_PROFILE_RUN")
    return candidates[0] if candidates else base


def resolve_artifact_dir(result_dir: Path) -> Path:
    return resolve_profile_dir(result_dir / "aiperf_artifacts")


def check_profile_counts(summary: dict, accounting: dict) -> None:
    """AIPerf metric objects count profiling successes separately from errors."""
    check_benchmark_id(summary, accounting)
    successful = accounting["records_profiled"]
    failed = accounting["records_error_dropped"]
    for key, count in (
        ("request_count", successful),
        ("error_request_count", failed),
        ("completed_request_count", successful + failed),
    ):
        metric = summary.get(key)
        if (
            metric is None
            and key == "error_request_count"
            and isinstance(summary.get("request_count"), dict)
        ):
            metric = {"avg": 0}
        if metric is None and key == "request_count":
            raise ValueError("request_count.avg is missing")
        if metric is not None:
            value = metric.get("avg") if isinstance(metric, dict) else metric
            if isinstance(value, bool) or value != count:
                raise ValueError(f"{key}.avg={value!r}, profiling detail count={count}")


def check_benchmark_id(summary: dict, server: dict) -> None:
    expected, observed = summary.get("benchmark_id"), server.get("benchmark_id")
    if expected and observed and observed != expected:
        raise ValueError(
            f"benchmark_id differs between summary ({expected}) and artifact ({observed})"
        )


def load_aggregate(path: Path) -> dict[str, Any]:
    """Return the JSON object stored at ``path``."""
    with open(path) as f:
        return json.load(f)


def load_records(path: Path) -> list[dict[str, Any]]:
    """Return the profiled, error-free records from the profile_export.jsonl at ``path``."""
    records, _ = load_records_with_accounting(path)
    return records


def load_records_with_accounting(
    path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load profiling records from profile_export.jsonl.

    Warmup rows are diagnostics only. Older artifacts did not have
    metadata.benchmark_phase, so missing phase is treated as profiling.
    """
    records: list[dict[str, Any]] = []
    accounting: dict[str, Any] = {
        "records_total": 0,
        "records_profiled": 0,
        "records_dropped_total": 0,
        "records_warmup_dropped": 0,
        "records_error_dropped": 0,
        "error_categories": {},
    }
    seen = set()
    with open(path) as f:
        for line_number, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            accounting["records_total"] += 1
            if not isinstance(obj, dict) or not isinstance(obj.get("metadata", {}), dict):
                raise ValueError(f"{path}:{line_number}: invalid profiling row")
            meta = obj.get("metadata", {})
            phase = meta.get("benchmark_phase") or "profiling"
            export_id = meta.get("benchmark_id") or obj.get("benchmark_id")
            if export_id and accounting.setdefault("benchmark_id", export_id) != export_id:
                raise ValueError(f"{path}:{line_number}: mixed benchmark_id values")
            request_id = meta.get("x_request_id")
            if request_id:
                if not isinstance(request_id, str):
                    raise ValueError(f"{path}:{line_number}: invalid x_request_id")
                key = (phase, meta.get("phase_index"), request_id)
                if key in seen:
                    raise ValueError(
                        f"{path}:{line_number}: duplicate {phase} x_request_id {request_id}"
                    )
                seen.add(key)
            is_warmup = phase is not None and phase != "profiling"
            error = obj.get("error")
            if is_warmup:
                accounting["records_warmup_dropped"] += 1
                continue
            if meta.get("context_overflow_skip") or meta.get("was_cancelled"):
                key = (
                    "records_skipped" if meta.get("context_overflow_skip") else "records_cancelled"
                )
                accounting[key] = accounting.get(key, 0) + 1
                continue
            if error:
                accounting["records_error_dropped"] += 1
                category = _error_category(error)
                categories = accounting["error_categories"]
                categories[category] = categories.get(category, 0) + 1
                continue
            records.append(obj)
    accounting["records_profiled"] = len(records)
    accounting["records_dropped_total"] = accounting["records_total"] - len(records)
    return records, accounting


def _error_category(error: Any) -> str:
    """Reduce a record's ``error`` field to a short category name, ``"unknown"`` when empty."""
    if isinstance(error, dict):
        for key in ("type", "error_type", "code", "class", "status"):
            value = error.get(key)
            if value not in (None, ""):
                return str(value)
        message = error.get("message") or error.get("error")
    else:
        message = error

    message = str(message or "").strip()
    if not message:
        return "unknown"
    first_line = message.splitlines()[0]
    return (first_line.split(":", 1)[0] or "unknown")[:120]


def load_server_metrics(path: Path) -> dict[str, Any]:
    """Return the server metrics JSON at ``path``, or an empty dict when the file is missing."""
    if not path.exists():
        return {}
    with open(path) as f:
        return json.load(f)


def load_server_log_head(path: Path, max_bytes: int = 64 * 1024 * 1024) -> str | None:
    """Return up to ``max_bytes`` of the log at ``path`` as text without NUL bytes, or None if missing."""
    if not path.exists():
        return None
    with open(path, "rb") as f:
        data = f.read(max_bytes)
    return data.decode("utf-8", errors="replace").replace("\x00", "")


def find_server_log_paths(result_dir: Path) -> list[Path]:
    """List server.log in ``result_dir`` and watchtower-*.out files from it and three parents, deduplicated."""
    paths: list[Path] = []
    direct = result_dir / "server.log"
    if direct.is_file():
        paths.append(direct)

    for root in (result_dir, *result_dir.parents[:3]):
        if not root.is_dir():
            continue
        paths.extend(sorted(root.glob("watchtower-*.out")))

    deduped: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        deduped.append(path)
    return deduped


def _hf_traces_dir(hf_dataset_name: str | None, env: Mapping[str, str]) -> Path | None:
    """Return the single cached snapshot dir of the HF dataset named ``hf_dataset_name``, else None.

    The hub cache root comes from HF_HUB_CACHE, HUGGINGFACE_HUB_CACHE or HF_HOME in ``env``.
    """
    if not hf_dataset_name:
        return None

    hub_cache = env.get("HF_HUB_CACHE") or env.get("HUGGINGFACE_HUB_CACHE")
    if hub_cache:
        cache_root = Path(hub_cache)
    else:
        home = env.get("HF_HOME")
        cache_root = Path(home) / "hub" if home else Path.home() / ".cache" / "huggingface" / "hub"

    snap_root = cache_root / f"datasets--{hf_dataset_name.replace('/', '--')}" / "snapshots"
    if not snap_root.is_dir():
        return None

    snapshots = [path for path in snap_root.iterdir() if path.is_dir()]
    return snapshots[0] if len(snapshots) == 1 else None


def _other_trace(line: str, wanted: Collection[str]) -> bool:
    """Whether the JSON object on ``line`` is a trace whose ``id`` is surely not in ``wanted``.

    Only an object written without escapes can be told: each of its ``"id"`` keys is then
    followed by its value as written, so a line that names no wanted id holds no wanted trace.
    """
    if not line.startswith("{") or "\\" in line:
        return False
    position = line.find('"id"')
    while position != -1:
        key, value = _AFTER_ID_KEY.match(line, position + 4).groups()
        if key is not None and (value is None or value in wanted):
            return False
        position = line.find('"id"', position + 4)
    return True


def _iter_trace_blobs(
    traces_dir: Path, wanted: Collection[str] | None = None
) -> Iterator[dict[str, Any]]:
    """Yield the JSON objects of the *.jsonl and *.json files in ``traces_dir``, skipping
    unreadable ones, and unparsed any *.jsonl trace whose id is surely not in ``wanted``."""
    for path in sorted(traces_dir.glob("*.jsonl")):
        try:
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if not line or (wanted is not None and _other_trace(line, wanted)):
                        continue
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue
        except OSError:
            continue

    for path in sorted(traces_dir.glob("*.json")):
        try:
            with open(path) as f:
                yield json.load(f)
        except (json.JSONDecodeError, OSError):
            continue


def iter_trace_blobs(
    aggregate: Mapping[str, Any],
    env: Mapping[str, str],
    wanted: Collection[str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Read the declared dataset only when request processing consumes traces.

    ``wanted`` names the trace ids the consumer looks up; other *.jsonl traces are not parsed.
    """
    metadata = aggregate.get("metadata")
    dataset = metadata.get("dataset") if isinstance(metadata, dict) else None
    hf_dataset_name = dataset.get("hf_dataset_name") if isinstance(dataset, dict) else None
    if not isinstance(hf_dataset_name, str):
        return
    traces_dir = _hf_traces_dir(hf_dataset_name, env)
    if traces_dir is not None:
        yield from _iter_trace_blobs(traces_dir, wanted)
