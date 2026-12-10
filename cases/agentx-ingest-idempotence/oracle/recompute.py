"""Independent raw-request and server-counter audit for three original valid retries. Stdlib."""

import argparse
import bisect
import collections
import hashlib
import json
import math
import re
import statistics
import zipfile
from pathlib import Path

import counters

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parents[1] / "agentx-history-correction"
PINNED = PRIOR / "seed/expected.json"
SAMPLES = {"median": 0.5, "p75": 0.75, "p90": 0.9, "p95": 0.95}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load(f):
    return json.loads(f.read_bytes())


def encode(data):
    return (
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False)
        + "\n"
    ).encode()


def seqmean(xs):
    total = 0.0
    for x in xs:
        total += x
    return total / len(xs)


def seqstd(xs):
    mean = seqmean(xs)
    return math.sqrt(seqmean([(x - mean) * (x - mean) for x in xs]))


def stats(xs, app=False):
    if not xs:
        return {}
    sort = sorted(xs)
    res = {
        "mean": seqmean(sort) if app else statistics.mean(xs),
        "std": seqstd(xs) if app else statistics.pstdev(xs),
    }
    qs = {**SAMPLES, **({"p99": 0.99, "p99.9": 0.999} if app else {})}
    for key, q in qs.items():
        pos = q * (len(sort) - 1)
        a = sort[math.floor(pos)]
        res[key] = a + (sort[math.ceil(pos)] - a) * (pos - math.floor(pos))
    return res


def family(xs, app):
    d = stats(xs, app)
    r = [1 / x for x in xs]
    inv = {k: 1 / v for k, v in d.items() if k != "std"}
    if r:
        inv["std"] = seqstd(r) if app else statistics.pstdev(r)
    return d, inv


def sample(req, name):
    obj = req["metrics"].get(name)
    if not obj:
        return None
    n = obj["value"]
    if n is None:
        return None
    assert obj["unit"] in ("ms", "tokens")
    return n / 1000 if obj["unit"] == "ms" else n


def measure(b):
    p = str(b["point_id"])
    raw = PRIOR / b["raw_zip_path"]
    bm = PRIOR / b["bmk_zip_path"]
    assert (
        sha(raw.read_bytes()) == b["raw_zip_sha256"]
        and sha(bm.read_bytes()) == b["bmk_zip_sha256"]
    )
    with zipfile.ZipFile(raw) as z:
        profile = z.read(b["profile_member"])
        summary = z.read(b["raw_member"])
        server_sha, server = counters.read(z)
    assert (
        sha(profile) == b["profile_member_sha256"]
        and sha(summary) == b["raw_member_sha256"]
    )
    summary = json.loads(summary)
    assert summary["metadata"]["submission_valid"] is True
    with zipfile.ZipFile(bm) as z:
        agg_bytes = z.read(b["bmk_member"])
    assert sha(agg_bytes) == b["bmk_member_sha256"]
    agg = json.loads(agg_bytes)
    records = list(map(json.loads, profile.splitlines()))
    good = [
        r
        for r in records
        if r["metadata"]["benchmark_phase"] == "profiling" and not r.get("error")
    ]
    counts = collections.Counter(
        r["metadata"]["benchmark_phase"] + ("_error" if r.get("error") else "_ok")
        for r in records
    )
    full = []
    exact = []
    explicit = []
    for req in good:
        f = sample(req, "full_response_inter_token_latency")
        if f and f > 0:
            full.append(f)
            exact.append(f)
            explicit.append(f)
            continue
        osl = sample(req, "output_sequence_length")
        if osl is None or osl < 2:
            continue
        ttft = sample(req, "time_to_first_token")
        md = req["metadata"]
        s = md["request_start_ns"]
        e = md["request_end_ns"]
        assert sample(req, "full_decode_duration") is None
        calc = ((float(e) - float(s)) / 1e9 - ttft) / (osl - 1)
        ideal = ((e - s) / 1e9 - ttft) / (osl - 1)
        if calc > 0:
            assert ideal > 0
            full.append(calc)
            exact.append(ideal)
    vals = {}

    def write(k, raw, policy, value=None):
        vals[k] = dict(
            raw=raw,
            policy=policy,
            value=value
            if value is not None
            else round(raw, 5)
            if policy.endswith("round5")
            else raw,
        )

    inputs = []
    outputs = []
    content = []
    for key, field in [
        ("ttft", "time_to_first_token"),
        ("e2el", "request_latency"),
        ("tpot", "inter_token_latency"),
        ("input_tokens", "input_sequence_length"),
        ("output_tokens_actual", "output_sequence_length"),
    ]:
        xs = [
            v
            for r in good
            if (v := sample(r, field)) is not None and (v > 0 or "tokens" in key)
        ]
        if key == "input_tokens":
            inputs = xs
        if key == "output_tokens_actual":
            outputs = xs
        if key == "tpot":
            content = xs
        for stat, v in stats(xs).items():
            write(stat + "_" + key, v, "request_round5")
    fallback = not bool(explicit)
    assert fallback == (p == "439242")
    latency, inv = family(full if fallback else explicit, fallback)
    ideal_l, ideal_i = family(exact, fallback)
    for key, rawdata, ideals in [("itl", latency, ideal_l), ("intvty", inv, ideal_i)]:
        for stat, v in rawdata.items():
            raw_val = ideals[stat]
            for pref in ("full_response_", ""):
                name = stat + "_" + pref + key
                if fallback:
                    write(name, raw_val, "profile_binary64", v)
                elif pref == "" and key == "intvty" and stat != "std":
                    write(
                        name,
                        raw_val,
                        "inverse_rounded_itl",
                        1 / round(latency[stat], 5),
                    )
                else:
                    write(name, raw_val, "explicit_round5")
    ends = sorted(r["metadata"]["request_end_ns"] for r in good)
    start = min(r["metadata"]["request_start_ns"] for r in good)
    dur = (max(ends) - start) / 1e9
    dist = [
        bisect.bisect_left(ends, t + 10**9) - bisect.bisect_left(ends, t)
        for t in range(ends[0], ends[-1] - 10**9 + 1, 10**9)
    ]
    for stat, v in stats(dist).items():
        write(stat + "_qps", v, "request_round5")
    write("duration_seconds", dur, "request_round5")
    write("total_requests_completed", len(good), "request_count")
    for k, n in [
        ("input", sum(inputs)),
        ("output", sum(outputs)),
        ("total", sum(inputs) + sum(outputs)),
    ]:
        write(k + "_tput_tps", n / dur, "request_round5")
        write(
            (k + "_" if k != "total" else "") + "tput_per_gpu",
            n / dur / agg["tp"],
            "request_round5",
        )
    # All three samples are single-endpoint, one series for each queried label set.
    eng = agg["framework"]

    def count(name, **labels):
        [s] = [
            s
            for s in server[eng + ":" + name]
            if not s["warmup"]
            and all(s["labels"].get(k) == v for k, v in labels.items())
        ]
        assert s["slices"] == s["unique_times"] and s["stats_total"] == s["slice_total"]
        return int(s["slice_total"])

    prompt = count("prompt_tokens")
    if eng + ":generation_tokens" in server:
        write("total_generation_tokens", count("generation_tokens"), "server_count")
    write("total_prompt_tokens", prompt, "server_count")
    denominator = prompt
    if eng == "sglang":
        gpu = count("cached_tokens", cache_source="device")
        cpu = count("cached_tokens", cache_source="host")
    elif eng == "atom":
        gpu = count("prefix_cache_cached_tokens")
        cpu = count("lmcache_loaded_tokens")
        denominator = count("prefix_cache_full_tokens")
    else:
        gpu = count("prompt_tokens_by_source", source="local_cache_hit")
        cpu = count("prompt_tokens_by_source", source="external_kv_transfer")
    write("server_gpu_cache_hit_rate", gpu / prompt, "server_profile")
    write(
        "server_cpu_cache_hit_rate",
        cpu / denominator,
        "server_aggregate_round5" if eng == "atom" else "server_profile",
    )
    write(
        "server_external_cache_hit_rate", cpu / denominator, "server_aggregate_round5"
    )
    write(
        "theoretical_cache_hit_rate",
        summary["theoretical_prefix_cache_hit"]["avg"] / 100,
        "summary_round5",
    )

    def g(name):
        return max(s["max"] for s in server[eng + ":" + name])

    if eng == "sglang":
        write("gpu_kv_cache_usage_pct", g("token_usage"), "server_gauge_round5")
        write("kv_cache_pool_tokens", int(g("max_total_num_tokens")), "server_gauge")
    elif eng == "atom":
        write(
            "gpu_kv_cache_usage_pct", g("kv_cache_usage_ratio"), "server_gauge_round5"
        )
        log = PRIOR / b["server_logs_zip_path"]
        assert sha(log.read_bytes()) == b["server_logs_zip_sha256"]
        with zipfile.ZipFile(log) as z:
            lines = z.read("results/server.log").decode().splitlines()
        [scale] = set(
            int(re.search(r"block_size=(\d+)", v)[1])
            * int((re.search(r"dcp=(\d+)", v) or (None, 1))[1])
            for v in lines
            if "Concurrent capacity vs context length" in v
        )
        [blocks] = set(
            x
            for s in server["atom:kv_cache_blocks_total"]
            for x in s["slice_avg_values"]
            if x > 0
        )
        write("kv_cache_pool_tokens", int(blocks * scale), "server_log_and_gauge")
    else:
        write("gpu_kv_cache_usage_pct", g("kv_cache_usage_perc"), "server_gauge_round5")
        norm = [
            sample(r, "request_latency") / sample(r, "output_sequence_length")
            for r in good
            if sample(r, "output_sequence_length") and sample(r, "request_latency")
        ]
        _, iv = family(norm, False)
        for k, v in iv.items():
            write(k + "_e2e_norm_intvty", v, "request_round5")
    info = dict(
        id=p,
        profile_sha256=sha(profile),
        aggregate_sha256=sha(agg_bytes),
        server_sha256=server_sha,
        raw_artifact_id=b["raw_artifact_id"],
        aggregate_artifact_id=b["bmk_artifact_id"],
        counts=counts,
        content_samples=len(content),
        app_full_samples=len(full),
        explicit_full_samples=len(explicit),
        inverse_ideal=ideal_i,
        content_inverse=family(content, False)[1],
        theoretical_full=ideal_l,
        content=stats(content),
        explicit=stats(explicit),
        max_error_from_binary64_timestamp=max(abs(a - b) for a, b in zip(full, exact)),
        duration=dur,
        request_inputs=sum(inputs),
        request_outputs=sum(outputs),
        gpus=agg["tp"],
        qps_windows=len(dist),
        prompt=prompt,
        gpu=gpu,
        cpu=cpu,
        aggregate_denominator=denominator,
        series=server,
    )
    return vals, info


def run():
    values = {}
    inputs = {}
    for b in load(PINNED):
        if b["role"] != "replacement":
            continue
        p = str(b["point_id"])
        values[p], inputs[p] = measure(b)
    return {"values": values, "inputs": inputs}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--check", action="store_true")
    opts = ap.parse_args()
    result = run()
    opts.out.mkdir(parents=True, exist_ok=True)
    for key, v in result.items():
        path = opts.out / (key + ".json")
        if opts.check:
            assert load(path) == v
        else:
            path.write_bytes(encode(v))
