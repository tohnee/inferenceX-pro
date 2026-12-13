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


_METER_LABELS = (
    "model_name",
    "engine_type",
    "component",
    "dynamo_component",
    "disaggregation_mode",
    "worker_id",
    "dp_rank",
    "tp_rank",
    "pp_rank",
    "ep_rank",
    "moe_ep_rank",
)


def _meter(row: dict[str, Any]) -> tuple[Any, ...]:
    labels = row.get("labels", {})
    return (row.get("endpoint_url"), *(labels.get(k) for k in _METER_LABELS))


def _span(row: dict[str, Any], deducted: float = 0) -> tuple[int, int, int] | None:
    """Return start, end and first nonzero bucket end, after a proved warmup carry."""
    buckets = row.get("timeslices") or []
    if not buckets:
        return None
    start = end = first = None
    for bucket in buckets:
        a, b, n = (bucket.get(k) for k in ("start_ns", "end_ns", "total"))
        if not (type(a) is int and type(b) is int and a < b and _valid(n)):
            raise ValueError("Invalid SGLang counter bucket")
        if deducted:
            if n:
                if n != deducted:
                    raise ValueError("Unexpected warmup carry")
                deducted = 0
            continue
        if end is not None and a != end:
            raise ValueError("Non-contiguous SGLang counter buckets")
        if start is None:
            start = a
        if first is None and n:
            first = b
        end = b
    if start is None or end is None:
        raise ValueError("Missing profiling window")
    return start, end, first if first is not None else end


def _compatible(prompt: dict[str, Any], hit: dict[str, Any], deducted: float) -> bool:
    left, right = _span(prompt), _span(hit, deducted)
    if left is None or right is None:
        return left is right  # Legacy paired summary counters, no bucket evidence.
    a, b, first = left
    c, d, _ = right
    if b != d:
        return False
    # A cold meter can have zero padding before the first request (#439242).
    # Allow only the first request bucket to straddle the origin of a late meter.
    if a == c or (
        a < c < first
        and first < b
        and any(x["total"] == 0 and x["end_ns"] <= c for x in prompt["timeslices"])
    ):
        return True
    if deducted:
        # The crossing slice was accounted for by the independent work identity.
        return a <= c < b and c <= prompt["timeslices"][0]["end_ns"]
    return False


def _comparable(prompts: Series, hits: Series, deducted: float) -> bool:
    """Validate individual endpoint budgets before summing token counts."""
    if not prompts:
        return False
    for key in {_meter(r) for r in prompts + hits}:
        p = [r for r in prompts if _meter(r) == key]
        h = [r for r in hits if _meter(r) == key]
        if not p or not h:
            return False
        # SGLang exports an inactive non-streaming prompt series next to the active one.
        active = [r for r in p if _sum([r]) != 0] or p
        if not all(_compatible(x, y, deducted) for x in active for y in h):
            return False
        total = _sum(p)
        if total is None:
            return False
        groups: dict[str, int] = {}
        for row in h:
            layer = row.get("labels", {}).get("cache_source", "total")
            n = _sum([row])
            if n is None or layer in groups:
                return False
            groups[layer] = int(n)
        reported = groups.pop("total", None)
        if reported is not None and groups and sum(groups.values()) != reported:
            return False
        count = reported if reported is not None else sum(groups.values())
        if not 0 <= count - deducted <= total:
            return False
    return True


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
            and _meter(item) == _meter(row)
            and labels.get("engine_type") == "unified"
            and labels.get("model_name") == row.get("labels", {}).get("model_name")
        )

    def work(phase: Metrics, mode: str) -> float | None:
        matching = [
            r
            for r in _series(phase, "realtime_tokens")
            if r.get("endpoint_url") == row.get("endpoint_url")
            and r.get("labels", {}).get("mode") == mode
        ]
        if len(matching) != 1:
            return None
        # On a single unified endpoint, realtime_tokens alone can carry explicit rank zero.
        # Never discard a second worker in order to manufacture this correspondence.
        labels = matching[0].get("labels", {})
        base = row.get("labels", {})
        for key in _METER_LABELS:
            if labels.get(key) != base.get(key) and not (
                key.endswith("_rank") and key not in base and labels.get(key) == "0"
            ):
                return None
        # A matching total on a stale worker or an earlier export is not proof of carry.
        ref = row if phase is profile else prior
        buckets = matching[0].get("timeslices") or []
        reference = ref.get("timeslices") or []
        if not buckets or not reference or buckets[-1].get("end_ns") != reference[-1].get("end_ns"):
            return None
        if mode == "prefill_cache" and buckets[0].get("start_ns") != reference[0].get("start_ns"):
            return None
        return matching[0].get("stats", {}).get("total")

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
        "version": 2,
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
    try:
        comparable = _comparable(prompt_rows, cached, evidence.get("deducted_hits", 0))
    except (ValueError, TypeError, KeyError):
        comparable = False
    if not comparable:
        evidence["meter_conflict"] = True
    valid = (
        comparable
        and prompt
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
