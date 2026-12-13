"""Physical sampling boundaries must match before combining SGLang counters."""

import pytest

from infx.results.agentic.server_metrics import compute_server_metrics


def _series(endpoint, counts, start=10, **labels):
    return {
        "endpoint_url": endpoint,
        "labels": {"model_name": "m", "engine_type": "unified", **labels},
        "stats": {"total": sum(counts)},
        "timeslices": [
            {
                "start_ns": (start + i) * 10**9,
                "end_ns": (start + i + 1) * 10**9,
                "total": n,
                "rate": n,
            }
            for i, n in enumerate(counts)
        ],
    }


def _rates(prompts, hits):
    profile = {
        "sglang:prompt_tokens": {"series": prompts},
        "sglang:cached_tokens": {"series": hits},
    }
    flat, nested, _ = compute_server_metrics({"metrics": profile}, framework="sglang", records=[])
    window = nested["cache_window"]
    if flat["server_gpu_cache_hit_rate"] is None:
        assert window["status"] == "unresolved"
        for tier in ("cpu", "external", "overall"):
            assert flat[f"server_{tier}_cache_hit_rate"] is None
    return flat["server_gpu_cache_hit_rate"]


@pytest.mark.parametrize(
    "other",
    [
        _series("b", [100, 100]),
        _series("b", [100, 100], 20),
        _series("a", [100, 100], 20),
        _series("a", [100, 100], 11),
        _series("a", [100, 100], model_name="other"),
        _series("a", [100, 100], engine_type="decode"),
        _series("a", [100, 100], dp_rank="1"),
        _series("a", [100, 100, 0]),
    ],
)
def test_reject_incompatible_meters(other):
    assert _rates([other], [_series("a", [80, 80], cache_source="device")]) is None


def test_validate_every_meter_before_reducing():
    prompts = [_series("a", [100]), _series("b", [200])]
    device = _series("a", [80], cache_source="device")
    second = _series("b", [100], cache_source="device")
    assert _rates(prompts, [second, device]) == 0.6
    assert _rates(prompts, [device]) is None
    assert _rates(prompts, [device, second, _series("c", [5], cache_source="host")]) is None
    assert _rates(prompts, [_series("a", [101], cache_source="device"), second]) is None


def test_reject_gaps_partial_host_and_mixed_stats():
    prompt = _series("a", [100, 100, 100])
    device = _series("a", [50, 50, 50], cache_source="device")
    host = _series("a", [10], cache_source="host")
    assert _rates([prompt], [device, host]) is None
    del device["timeslices"][1]
    assert _rates([prompt], [device]) is None
    del device["timeslices"]
    assert _rates([prompt], [device]) is None


def test_control_and_counter_discontinuities():
    prompt = _series("a", [100, 100])
    device = _series("a", [80, 80], cache_source="device")
    assert _rates([prompt], [device]) == 0.8
    assert _rates([prompt], [device, device]) is None
    assert _rates([prompt], [_series("a", [80, -2], cache_source="device")]) is None
    device["timeslices"][1]["start_ns"] -= 1
    assert _rates([prompt], [device]) is None
