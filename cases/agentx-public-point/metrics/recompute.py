#!/usr/bin/env python3
"""AgentX point audit. Python 3.10+, standard library only.

Reads public artifacts. No network, DB, credentials, imports from the three
implementations, or edits to input files. Hashes cover exact input bytes.
"""
import argparse
from collections import Counter, defaultdict
import gzip
import zipfile
import io
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import statistics

PCTS = {
    "median": 0.5,
    "p75": 0.75,
    "p90": 0.90,
    "p95": 0.95,
    "p99": 0.99,
    "p99.9": 0.999,
}
REPORT_STATS = ("mean", *PCTS, "std")
UNITS = {
    "ms": 1e-3,
    "milliseconds": 1e-3,
    "millisecond": 1e-3,
    "s": 1,
    "seconds": 1,
    "second": 1,
    "sec": 1,
    "us": 1e-6,
    "µs": 1e-6,
    "microseconds": 1e-6,
    "microsecond": 1e-6,
    "ns": 1e-9,
    "nanoseconds": 1e-9,
    "nanosecond": 1e-9,
}


@contextmanager
def source(path, suffix=""):
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            targets = [k for k in z.namelist() if k.endswith(suffix)]
            if len(targets) != 1:
                raise ValueError(
                    f"Expected a unique member ending in {suffix}, got {len(targets)}"
                )
            with z.open(targets[0]) as f:
                with io.TextIOWrapper(f, encoding="utf8") as text:
                    yield text
        return
    with path.open("rb") as f:
        compressed = f.read(2) == b"\x1f\x8b"
    with (gzip.open if compressed else open)(path, "rt", encoding="utf-8") as f:
        yield f


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return {"name": path.name, "bytes": path.stat().st_size, "sha256": h.hexdigest()}


def doc(path, suffix=".json"):
    with source(path, suffix) as f:
        return json.load(f)


def get(o, key):
    v = o.get(key)
    return v.get("value") if isinstance(v, dict) else v


def num(v):
    if v is None:
        return None
    if isinstance(v, bool):
        raise ValueError(f"Boolean used in numeric field {v}")
    n = float(v)
    return n if math.isfinite(n) else None


def integer(v):
    if v is None:
        return None
    if isinstance(v, bool):
        raise ValueError("boolean integer")
    n = int(v)
    if isinstance(v, float) and (abs(v) > 2**53 or v != n):
        raise ValueError("expected an exact integer")
    return n


def in_seconds(m, k, units):
    v = num(get(m, k))
    if v is None:
        return None
    entry = m.get(k)
    unit = entry.get("unit") if isinstance(entry, dict) else None
    units[f'{k}:{unit or "implicit_ms"}'] += 1
    u = str(unit or "ms").lower()
    if u not in UNITS:
        raise ValueError(f"Unsupported unit {u} for {k}")
    return v * UNITS[u]


def describe(xs):
    values = sorted(xs)
    if not values:
        return {}
    n = len(values)

    def pct(q):
        rank = q * (n - 1)
        i = math.floor(rank)
        frac = rank - i
        return values[i] if frac == 0 else (1 - frac) * values[i] + frac * values[i + 1]

    return {
        "n": n,
        "min": values[0],
        "max": values[-1],
        "mean": math.fsum(xs) / n,
        "std": statistics.pstdev(xs),
        **{k: pct(q) for k, q in PCTS.items()},
    }


def pick_one(obj, point_id=None):
    if isinstance(obj, dict):
        for k in (
            "selected_point",
            "benchmark",
            "result",
            "row",
            "data",
            "results",
            "benchmarks",
            "rows",
        ):
            if isinstance(obj.get(k), (list, dict)):
                return pick_one(obj[k], point_id)
        if point_id is not None and str(obj.get("id")) != str(point_id):
            raise ValueError(
                f"Selected point id {obj.get('id')} differs from {point_id}"
            )
        return obj
    if not isinstance(obj, list):
        raise ValueError("Expected an object or list of objects")
    options = [
        row for row in obj if point_id is None or str(row.get("id")) == str(point_id)
    ]
    if len(options) != 1:
        raise ValueError(f"Expected 1 matching point, found {len(options)}")
    return pick_one(options[0], point_id)


def profile_rows(path):
    with source(path, "profile_export.jsonl") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                yield n, json.loads(line)


def timeline_rows(path):
    obj = doc(path)
    for k in ("timeline", "data"):
        if isinstance(obj.get(k), dict):
            obj = obj[k]
    for n, r in enumerate(obj["requests"], 1):
        yield n, {
            "metadata": {
                "benchmark_phase": r.get("phase"),
                "was_cancelled": r.get("cancelled"),
                "request_start_ns": r["start"],
                "request_end_ns": r["end"],
                "turn_index": r.get("ti"),
                "conversation_id": r.get("cid"),
                "agent_depth": r.get("ad"),
            },
            "metrics": {
                "time_to_first_token": r.get("ttftMs"),
                "inter_token_latency": r.get("tpotMs"),
                "input_sequence_length": r.get("isl"),
                "output_sequence_length": r.get("osl"),
            },
        }


def collect(rows, timeline=False):
    s = defaultdict(list)
    counts = Counter(
        {
            k: 0
            for k in (
                "all",
                "included",
                "nonprofiling",
                "errors",
                "nonprofiling_and_error",
                "dropped_union",
                "missing_phase",
                "retained_cancelled",
                "retained_subagent",
                "retained_osl_lt_2",
                "missing_start_or_end",
                "invalid_chronology",
                "missing_isl",
                "missing_osl",
                "duplicate_request_id",
            )
        }
    )
    phases = Counter()
    units = Counter()
    methods = Counter()
    seen = set()
    starts = []
    ends = []
    trace_ids = set()
    all_intervals = []
    errors = []
    content_ends = []
    arithmetic = defaultdict(list)
    examples = {}
    edge_rows = []
    for line, row in rows:
        md = row.get("metadata") or {}
        m = row.get("metrics") or {}
        phase = md.get("benchmark_phase")
        excluded = phase is not None and phase != "profiling"
        failed = bool(row.get("error"))
        phases[str(phase)] += 1
        counts.update(
            {
                "all": 1,
                "nonprofiling": int(excluded),
                "errors": int(failed),
                "missing_phase": int(phase is None),
                "nonprofiling_and_error": int(excluded and failed),
            }
        )
        ts0 = md.get("request_start_ns")
        ts1 = md.get("request_end_ns")
        if not excluded and ts0 is not None and ts1 is not None:
            all_intervals.append((ts0, ts1))
        if failed:
            errors.append(
                {
                    "line": line,
                    "phase": phase,
                    "id": md.get("x_request_id"),
                    "error": row["error"],
                    "start_ns": str(ts0),
                    "end_ns": str(ts1),
                    "error_isl": get(m, "error_isl"),
                }
            )
        if excluded or failed:
            counts["dropped_union"] += 1
            continue
        counts["included"] += 1
        counts["retained_cancelled"] += bool(md.get("was_cancelled"))
        counts["retained_subagent"] += (md.get("agent_depth") or 0) > 0
        if (rid := md.get("x_request_id")) is not None:
            counts["duplicate_request_id"] += rid in seen
            seen.add(rid)
        if tid := md.get("source_trace_id"):
            trace_ids.add(tid)
        start = integer(md.get("request_start_ns"))
        end = integer(md.get("request_end_ns"))
        if start is not None and (start or timeline):
            starts.append(start)
        if end is not None and (end or timeline):
            ends.append(end)
        duration = (
            (end - start) / 1e9 if start is not None and end is not None else None
        )
        if duration is None:
            counts["missing_start_or_end"] += 1
        elif duration < 0:
            counts["invalid_chronology"] += 1
        isl = integer(get(m, "input_sequence_length"))
        osl = integer(get(m, "output_sequence_length"))
        if isl is None:
            counts["missing_isl"] += 1
        else:
            s["input_tokens"].append(isl)
        if osl is None:
            counts["missing_osl"] += 1
        else:
            s["output_tokens_actual"].append(osl)

        def secs(k):
            return in_seconds(m, k, units)

        ttft = secs("time_to_first_token")
        last = secs("request_latency")
        itl = secs("inter_token_latency")
        full = secs("full_response_inter_token_latency")
        decode = secs("decode_duration")
        full_decode = secs("full_decode_duration")
        http = secs("http_req_duration")
        if osl is not None and osl < 2:
            counts["retained_osl_lt_2"] += 1
        enough = osl is not None and osl >= 2
        content_formula = (
            (last - ttft) / (osl - 1)
            if enough and last is not None and ttft is not None
            else None
        )
        full_formula = (
            full_decode / (osl - 1) if enough and full_decode is not None else None
        )
        via_end = (
            (duration - ttft) / (osl - 1)
            if enough and duration is not None and ttft is not None
            else None
        )
        via_http = (
            (http - ttft) / (osl - 1)
            if enough and http is not None and ttft is not None
            else None
        )
        ttft_alt = last - decode if last is not None and decode is not None else None
        if last is not None and start is not None:
            content_ends.append(start + round(last * 1e9))
        deltas = get(m, "inter_chunk_latency")
        ttft_icl = None
        if deltas and last is not None:
            v = m["inter_chunk_latency"]
            unit = v.get("unit", "ms") if isinstance(v, dict) else "ms"
            chunk_total = math.fsum(deltas) * UNITS[unit]
            ttft_icl = last - chunk_total
            if ttft is not None:
                arithmetic["ttft_vs_e2el_minus_sum_inter_chunk_latency"].append(
                    ttft - ttft_icl
                )
        # This exact precedence matters: an explicit nonpositive duration rejects
        # a sample; it does not fall through to another timing source.
        if full is not None and full > 0:
            chosen, which = full, "explicit"
        elif full_formula is not None:
            chosen, which = full_formula, "full_decode_duration"
        elif via_end is not None:
            chosen, which = via_end, "metadata"
        else:
            chosen, which = via_http, "http_req_duration"
        methods[which if chosen is not None and chosen > 0 else "unavailable"] += 1
        sample = {
            "ttft": ttft,
            "e2el": last,
            "itl": itl,
            "full_response_itl": full,
            "ttft_from_e2el_minus_decode": ttft_alt,
            "ttft_from_e2el_minus_sum_icl": ttft_icl,
            "content_formula_first_chunk_one": content_formula,
            "full_formula": full_formula,
            "metadata_itl": via_end,
            "http_itl": via_http,
            "app_backfill_itl": chosen,
        }
        for k, v in [("ttft", ttft), ("itl", itl), ("full_response_itl", full)]:
            if v is not None:
                s["harness_" + k].append(v)
        if itl and itl > 0 and full and full > 0:
            s["full_on_matched_positive"].append(full)
        if not itl or not full:
            edge_rows.append(dict(line=line, osl=osl, content_s=itl, full_s=full))
        for k, v in sample.items():
            if v is not None and v > 0:
                s[k].append(v)
        for name, obs, ref in [
            ("content_vs_osl_minus_one", itl, content_formula),
            ("full_vs_decode", full, full_formula),
            ("full_vs_metadata", full, via_end),
            ("ttft_vs_e2el_minus_decode", ttft, ttft_alt),
            ("full_minus_content", full, itl),
        ]:
            if obs is not None and ref is not None:
                arithmetic[name].append(obs - ref)
        if enough and itl and chosen:
            gap_s = abs(chosen - itl)
            if "first" not in examples or gap_s > examples["largest_gap"]["abs_gap_s"]:
                item = {
                    "line": line,
                    "request_id": md.get("x_request_id"),
                    "start_ns": str(start),
                    "end_ns": str(end),
                    "osl": osl,
                    "isl": isl,
                    "full_decode_s": full_decode,
                    "decode_s": decode,
                    "abs_gap_s": gap_s,
                    "timings_s": sample,
                }
                examples.setdefault("first", item)
                examples["largest_gap"] = item
    if not counts["included"] or not starts or not ends or max(ends) <= min(starts):
        raise ValueError("No usable profiling window")
    counts["unique_source_trace_ids"] = len(trace_ids)
    t0 = min(starts)
    t1 = max(ends)
    elapsed = (t1 - t0) / 1e9
    ti = sum(s["input_tokens"])
    to = sum(s["output_tokens_actual"])
    stats = {k: describe(v) for k, v in s.items()}
    cross = {
        k: {
            "n": len(v),
            "min_s": min(v),
            "max_s": max(v),
            "mean_s": math.fsum(v) / len(v),
            "max_abs_s": max(map(abs, v)),
            "abs_diff_over_1ns": sum(abs(z) > 1e-9 for z in v),
        }
        for k, v in arithmetic.items()
    }
    if timeline:
        counts["errors"] = counts["nonprofiling_and_error"] = None
    for e in errors:
        if e["phase"] == "profiling":
            x, y = int(e["start_ns"]), int(e["end_ns"])
            before = [b for a, b in all_intervals if b < x]
            after = [a for a, b in all_intervals if a > y]
            e.update(
                left_gap_s=(x - max(before)) / 1e9 if before else None,
                right_gap_s=(min(after) - y) / 1e9 if after else None,
                overlapping_requests=sum(a <= y and b >= x for a, b in all_intervals)
                - 1,
            )
    for key, label in [
        ("itl", "intvty"),
        ("full_response_itl", "full_response_intvty"),
    ]:
        if key in stats:
            dist = stats[key]
            stats[label] = {k: 1 / dist[k] for k in REPORT_STATS if k != "std"}
            stats[label]["std"] = statistics.pstdev([1 / v for v in s[key]])
    return {
        "nonpositive_or_missing_itl": edge_rows,
        "errors": errors,
        "source_level": "derived timeline, missing error field"
        if timeline
        else "profile_export.jsonl",
        "counts": dict(counts),
        "phases": dict(phases),
        "units": dict(units),
        "app_backfill_source": dict(methods),
        "samples": examples,
        "distribution": stats,
        "pairwise": cross,
        "window": {
            "content_span_s": (max(content_ends) - t0) / 1e9 if content_ends else None,
            "min_start_ns": str(t0),
            "max_end_ns": str(t1),
            "duration_seconds": elapsed,
            "input_sum": ti,
            "output_sum": to,
            "total_sum": ti + to,
        },
    }


def server_extract(path, errors, window):
    """Read the 475 MB *pretty-printed* source in bounded memory.

    Decode only top-level summary and the two series under profiling metrics.
    Fail on changed/missing schema. Consume the entire member for ZIP CRC.
    """
    names = {"sglang:prompt_tokens": "input", "sglang:generation_tokens": "output"}
    err = [e for e in errors if e["phase"] == "profiling"]
    blocks = {}
    match = {
        '  "summary": {': "summary",
        **{'    "' + n + '": {': key for n, key in names.items()},
    }
    mode = None
    with source(path, "server_metrics_export.json") as f:
        for line in f:
            if line.startswith('  "metrics":'):
                mode = "profiling"
            elif line.startswith('  "'):
                mode = None
            key = match.get(line.rstrip())
            if key is None or (key != "summary" and mode != "profiling"):
                continue
            if key in blocks:
                raise ValueError("Duplicate counter block")
            indent = " " * (len(line) - len(line.lstrip()))
            chunk = ["{"]
            for inside in f:
                if inside.startswith(indent + "}"):
                    chunk.append("}")
                    break
                chunk.append(inside)
            blocks[key] = json.loads("".join(chunk))
    phases = blocks["summary"]["phase_time_ranges"]
    a, b = (phases["profiling"][k] for k in ["start_ns", "end_ns"])
    out = {
        "profiling_start_ns": str(a),
        "profiling_end_ns": str(b),
        "phase_duration_s": (b - a) / 1e9,
    }
    for key in names.values():
        series = blocks[key]["series"]
        vals = [x["stats"]["total"] for x in series]
        delta = sum(vals) - window[key + "_sum"]
        aligned = []
        for e in err:
            t = int(e["start_ns"])
            slices = defaultdict(float)
            for series_row in series:
                for sl in series_row["timeslices"]:
                    if -2e9 <= sl["start_ns"] - t <= 2e9:
                        slices[sl["start_ns"]] += sl["total"]
            aligned.append(
                {
                    "error_line": e["line"],
                    "slice_totals_by_start_offset_s": {
                        str((k - t) / 1e9): v for k, v in sorted(slices.items())
                    },
                    "sum": sum(slices.values()),
                }
            )
        out[key] = {
            "series_totals": vals,
            "server_total": sum(vals),
            "difference_vs_client": delta,
            "error_neighborhood": aligned,
        }
    return out


def expected(calc, gpus):
    stats = calc["distribution"]
    flat = {}
    for tag in (
        "ttft",
        "itl",
        "intvty",
        "full_response_itl",
        "full_response_intvty",
        "e2el",
        "input_tokens",
        "output_tokens_actual",
    ):
        if tag not in stats:
            continue
        for k in ("mean", "median", "p75", "p90", "p95", "std"):
            flat[k + "_" + tag] = stats[tag][k]
    w = calc["window"]
    flat["duration_seconds"] = w["duration_seconds"]
    for tag in ("input", "output", "total"):
        rate = w[tag + "_sum"] / w["duration_seconds"]
        flat[tag + "_tput_tps"] = rate
        flat[("" if tag == "total" else tag + "_") + "tput_per_gpu"] = rate / gpus
    return flat


def flatten_agg(agg):
    if "request_metrics" not in agg:
        return {
            ("median_" + k[4:] if k.startswith("p50_") else k): v
            for k, v in agg.items()
        }
    m = agg["request_metrics"]
    flat = {}
    for name, block in {
        **m["latency"],
        "input_tokens": m["tokens"]["input"],
        "output_tokens_actual": m["tokens"]["output_actual"],
    }.items():
        for k, v in block.items():
            flat[("median" if k == "p50" else k) + "_" + name] = v
    throughput = m["throughput"]
    flat["duration_seconds"] = throughput["duration_seconds"]
    for t in ("input", "output", "total"):
        flat[t + "_tput_tps"] = throughput[t]["tokens_per_second"]
        flat[("" if t == "total" else t + "_") + "tput_per_gpu"] = throughput[
            "per_gpu"
        ][t + "_tput_tps"]
    return flat


def app_values(rounded):
    api = rounded.copy()
    for k in ("mean", "median", "p75", "p90", "p95", "std"):
        target = k + "_itl"
        explicit = k + "_full_response_itl"
        if explicit in rounded:
            api[target] = rounded[explicit]
            if k == "std":
                api["std_intvty"] = rounded["std_full_response_intvty"]
        if k != "std" and api.get(target, 0) > 0:
            api[k + "_intvty"] = 1 / api[target]
        if target in rounded:
            api[k + "_tpot"] = rounded[target]
    return api


def verify(expected, actual):
    missing = []
    different = {}
    for k, x in expected.items():
        if k not in actual:
            missing.append(k)
        elif actual[k] != x:
            different[k] = {"expected": x, "observed": actual[k]}
    return {
        "checked": len(expected),
        "exact_matches": len(expected) - len(missing) - len(different),
        "missing": missing,
        "different": different,
    }


def audit(raw, aggregate, point, gpus=8, point_id="448824", server=True):
    if gpus <= 0:
        raise ValueError("GPU count >0 required")
    agg = doc(aggregate)
    api = pick_one(doc(point), point_id)
    summary = doc(raw, "profile_export_aiperf.json")
    if agg.get("disagg") or api.get("disagg"):
        raise ValueError("This probe audits aggregated configurations only")
    result = collect(profile_rows(raw))
    result.update(
        source_files={
            k: digest(p)
            for k, p in [("raw", raw), ("aggregate", aggregate), ("point", point)]
        }
    )
    result["harness_metadata"] = summary.get("metadata")
    result["harness_version"] = summary.get("aiperf_version")
    result["gpu_count"] = gpus
    result["api_id"] = api["id"]
    checks = {}
    checks["identity"] = verify(
        {
            k: agg[k]
            for k in (
                "recipe_fingerprint",
                "image",
                "conc",
                "disagg",
                "precision",
                "framework",
            )
        },
        api,
    )
    checks["gpu_count"] = verify({"num_gpus": gpus}, agg)
    c = result["counts"]
    checks["accounting"] = verify(
        dict(
            records_total=c["all"],
            records_dropped_total=c["dropped_union"],
            records_profiled=c["included"],
            records_warmup_dropped=c["nonprofiling"],
            records_error_dropped=c["errors"],
        ),
        agg["request_accounting"],
    )
    # Input and output count summation is kept independent of the server counters.
    exp = expected(result, gpus)
    rounded = {k: round(v, 5) for k, v in exp.items()}
    observed = flatten_agg(agg)
    website = api["metrics"]
    checks["aggregate_round5"] = verify(rounded, observed)
    checks["app_exact"] = verify(app_values(rounded), website)
    result["fields"] = {
        k: dict(raw=v, producer=observed.get(k), api=website.get(k))
        for k, v in exp.items()
    }
    harness = {}
    for key, tag in [
        ("ttft", "time_to_first_token"),
        ("itl", "inter_token_latency"),
        ("full_response_itl", "full_response_inter_token_latency"),
    ]:
        vals = result["distribution"]["harness_" + key]
        # Only harness equality uses numeric tolerance, after conversion to seconds.
        h = summary[tag]
        deltas = {
            k: vals[k] - h[{"median": "p50", "mean": "avg"}.get(k, k)] / 1e3
            for k in ("mean", "median", "p75", "p90", "p95", "p99", "std")
        }
        harness[key] = {
            "count": h["count"],
            "max_abs_delta_s": max(map(abs, deltas.values())),
        }
    result["harness_latency_check"] = harness
    checks["harness_latency_maxerr_1ps"] = verify(
        {k: True for k in harness},
        {
            k: v["max_abs_delta_s"] < 1e-12
            and v["count"] == result["distribution"]["harness_" + k]["n"]
            for k, v in harness.items()
        },
    )
    keys = [
        "content_vs_osl_minus_one",
        "full_vs_decode",
        "ttft_vs_e2el_minus_decode",
        "ttft_vs_e2el_minus_sum_inter_chunk_latency",
    ]
    checks["arithmetic_maxerr_1ps"] = verify(
        {k: True for k in keys},
        {k: result["pairwise"][k]["max_abs_s"] < 1e-12 for k in keys},
    )
    d = result["distribution"]
    checks["arithmetic_full_coverage"] = verify(
        {
            "ttft": d["ttft"]["n"],
            "itl": d["itl"]["n"],
            "full": d["full_response_itl"]["n"],
        },
        {
            "ttft": d["ttft_from_e2el_minus_decode"]["n"],
            "itl": d["content_formula_first_chunk_one"]["n"],
            "full": d["full_formula"]["n"],
        },
    )
    if server:
        counters = server_extract(raw, result["errors"], result["window"])
        result["server"] = counters
        checks["server_sum_aggregate"] = verify(
            {
                "prompt_total": counters["input"]["server_total"],
                "generation_total": counters["output"]["server_total"],
            },
            agg["server_metrics"]["tokens"],
        )
        checks["server_sum_api"] = verify(
            {
                "total_prompt_tokens": counters["input"]["server_total"],
                "total_generation_tokens": counters["output"]["server_total"],
            },
            website,
        )
        phase = counters["phase_duration_s"]
        result["harness_window"] = {
            "phase_duration_s": phase,
            "output_over_phase_tps": result["window"]["output_sum"] / phase,
            "summary_output_tps": summary["output_token_throughput"]["avg"],
            "summary_benchmark_duration_s": summary["benchmark_duration"]["avg"],
        }
    d = result["distribution"]
    result["discriminator"] = {
        "rounded_itl_groups_identical": all(
            rounded[k + "_itl"] == rounded[k + "_full_response_itl"]
            for k in ("mean", "median", "p75", "p90", "p95", "std")
        ),
        "rounded_content_speed_std": rounded["std_intvty"],
        "rounded_full_speed_std": rounded["std_full_response_intvty"],
        "observed_api_speed_std": website["std_intvty"],
        "p90_content_minus_full_s": d["itl"]["p90"] - d["full_response_itl"]["p90"],
        "x_from_raw_full": 1 / d["full_response_itl"]["p90"],
        "x_from_rounded_full": 1 / rounded["p90_full_response_itl"],
        "x_from_rounded_content": 1 / rounded["p90_itl"],
        "x_api": website["p90_intvty"],
    }
    assert_fields = {
        k: v
        for k, v in [
            ("std_intvty", rounded["std_full_response_intvty"]),
            ("p90_itl", rounded["p90_full_response_itl"]),
            ("p90_tpot", rounded["p90_itl"]),
        ]
    }
    checks["full_response_selected"] = verify(assert_fields, website)
    if str(point_id) == "448827":
        checks["contrast_excludes_content"] = verify(
            {"p90": True}, {"p90": website["p90_itl"] != rounded["p90_itl"]}
        )
    if str(point_id) == "448824" and server:
        err = [e for e in result["errors"] if e["phase"] == "profiling"]
        if len(err) != 1:
            raise ValueError("Expected one profiling error for main point")
        e = err[0]
        checks["server_deltas"] = verify(
            {
                "input_delta": e["error_isl"],
                "output_delta": 1,
                "overlap": 0,
                "input_slice_sum": e["error_isl"],
                "output_slice_sum": 1,
                "tps": result["harness_window"]["summary_output_tps"],
            },
            {
                "input_delta": counters["input"]["difference_vs_client"],
                "output_delta": counters["output"]["difference_vs_client"],
                "overlap": e["overlapping_requests"],
                "input_slice_sum": counters["input"]["error_neighborhood"][0]["sum"],
                "output_slice_sum": counters["output"]["error_neighborhood"][0]["sum"],
                "tps": result["harness_window"]["output_over_phase_tps"],
            },
        )
    result["checks"] = checks
    result["ok"] = all(v["exact_matches"] == v["checked"] for v in checks.values())
    return result


def main():
    here = Path(__file__).resolve().parent
    ev = here.parent / "evidence"
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=ev / "archives/15774731626.zip")
    p.add_argument("--aggregate", type=Path, default=ev / "archives/15776675691.zip")
    p.add_argument("--point", type=Path, default=ev / "point.json")
    p.add_argument("--point-id", default="448824")
    p.add_argument("--gpus", type=int, default=8)
    p.add_argument("--skip-server", action="store_true")
    p.add_argument(
        "--timeline-only",
        type=Path,
        help="Only derive approximate metrics from a v6 timeline, without checks",
    )
    opts = p.parse_args()
    if opts.timeline_only:
        result = collect(timeline_rows(opts.timeline_only), True)
    else:
        result = audit(
            opts.raw,
            opts.aggregate,
            opts.point,
            opts.gpus,
            opts.point_id,
            not opts.skip_server,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    if not result.get("ok", True):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
