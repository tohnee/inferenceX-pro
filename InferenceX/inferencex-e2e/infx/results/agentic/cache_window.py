"""SGLang token counts for the profiling window. Never infer hits from client metrics."""

from __future__ import annotations

import math
from typing import Any


def _valid(n: Any) -> bool:
    return (
        isinstance(n, (int, float))
        and not isinstance(n, bool)
        and math.isfinite(n)
        and 0 <= n < 2**53
        and int(n) == n
    )


Series = list[dict[str, Any]]
Metrics = dict[str, dict[str, Any]]


def _series(metrics: Metrics, name: str) -> Series:
    return metrics.get(f"sglang:{name}", {}).get("series", [])


def _sum(series: Series) -> float | None:
    if not series:
        return None
    counts = []
    for row in series:
        slices = row.get("timeslices")
        if slices:
            counts.extend(bucket.get("total") for bucket in slices)
        else:
            counts.append(row.get("stats", {}).get("total"))
    return sum(counts) if all(_valid(n) for n in counts) else None


def _warmup_adjustment(
    profile: Metrics, warmup: Metrics, prompt: float | None, hits: float | None
) -> tuple[float, float] | None:
    """Return (hits, misses) to deduct, zero for no evidence, None for unresolved overlap."""
    current, previous = [_series(phase, "cached_tokens") for phase in (profile, warmup)]
    if len(current) != 1 or len(previous) != 1:
        return (0, 0)
    row, prior = current[0], previous[0]
    first = next((b for b in row.get("timeslices", []) if (b.get("total") or 0) > 0), {})
    boundary = (prior.get("timeslices") or [{}])[-1].get("end_ns")
    warm_hits = prior.get("stats", {}).get("total")
    if (
        boundary is None
        or first.get("start_ns", boundary) >= boundary
        or not warm_hits
        or first.get("total") != warm_hits
    ):
        return (0, 0)

    def same_meter(item: dict[str, Any]) -> bool:
        labels = item.get("labels", {})
        return (
            bool(row.get("endpoint_url"))
            and item.get("endpoint_url") == row["endpoint_url"]
            and labels.get("engine_type") == "unified"
            and labels.get("model_name") == row.get("labels", {}).get("model_name")
        )

    def work(phase: Metrics, mode: str) -> float | None:
        matching = [
            r
            for r in _series(phase, "realtime_tokens")
            if same_meter(r) and r["labels"].get("mode") == mode
        ]
        return matching[0].get("stats", {}).get("total") if len(matching) == 1 else None

    miss, warm_miss = (work(p, "prefill_compute") for p in (profile, warmup))
    if (
        all(_valid(n) for n in (miss, warm_miss, prompt, hits, warm_hits))
        and all(same_meter(r) for r in (row, prior, *_series(profile, "prompt_tokens")))
        and all(r["labels"].get("cache_source") == "device" for r in (row, prior))
        and first.get("end_ns", 0) >= boundary
        and hits == row.get("stats", {}).get("total") == work(profile, "prefill_cache")
        and warm_hits == work(warmup, "prefill_cache")
        and hits >= warm_hits
        and miss >= warm_miss
        and hits - warm_hits + miss - warm_miss == prompt
    ):
        return warm_hits, warm_miss
    return None


def reconcile_cache_window(
    metrics: Metrics,
    warmup: Metrics,
    flat: dict[str, Any],
    nested: dict[str, Any],
    warnings: list[str],
) -> None:
    cached = _series(metrics, "cached_tokens")
    if not cached:
        return
    prompt_rows = _series(metrics, "prompt_tokens")
    prompt = _sum(prompt_rows)
    sources = {r.get("labels", {}).get("cache_source", "total") for r in cached}
    counts = {
        src: _sum([r for r in cached if r.get("labels", {}).get("cache_source", "total") == src])
        for src in sources
    }
    gpu, host = counts.get("device"), counts.get("host")
    adjustment = _warmup_adjustment(metrics, warmup, prompt, gpu)
    tokens = nested["tokens"]
    if prompt is not None:
        flat["total_prompt_tokens"] = tokens["prompt_total"] = int(prompt)
    evidence = {
        "version": 1,
        "phase": "profiling",
        "prompt": prompt,
        "source": "timeslices"
        if all(r.get("timeslices") for r in cached + prompt_rows)
        else "counter",
        "observed": dict(counts),
        "status": "observed",
    }
    if gpu is not None and adjustment and adjustment[0]:
        gpu = counts["device"] = gpu - adjustment[0]
        tokens["prompt_by_source"]["computed"] -= adjustment[1]
        evidence.update(
            status="warmup_removed", deducted_hits=adjustment[0], deducted_misses=adjustment[1]
        )
    if gpu is None and sources == {"host"}:
        gpu = 0
    layers = [value for key, value in counts.items() if key != "total"]
    total = counts.get("total")
    if total is None and all(_valid(x) for x in layers):
        total = sum(layers)
    valid = (
        prompt
        and _valid(total)
        and all(_valid(x) for x in counts.values())
        and adjustment is not None
        and total <= prompt
        and (not layers or sum(layers) == total)
    )
    if not valid:
        evidence["status"] = "unresolved"
        warnings.append("SGLang cache counters have no consistent profiling denominator or window")
    nested["cache_window"] = evidence
    tokens["prompt_by_source"].update(gpu_cache_hit=gpu, cpu_or_external_cache_hit=host, raw=counts)
    nested["cache"]["cached_tokens_by_source"] = counts
    for layer, value in (("gpu", gpu), ("cpu", host), ("external", host), ("overall", total)):
        rate = value / prompt if valid and value is not None else None
        key = f"{layer}_cache_hit_rate"
        flat[f"server_{key}"] = nested["cache"][key] = rate
