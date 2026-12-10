"""Recalculate the case from exported JSON/JSONL, without importing any of the three projects."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from heapq import nlargest
import csv
import gzip
import hashlib
import json
import math
import mmap
from pathlib import Path
import re
from statistics import median

from inputs import CASE, MANIFEST

NAMES = ["cached_tokens", "prompt_tokens", "num_requests", "realtime_tokens", "prompt_tokens_histogram",
         "uncached_prompt_tokens_histogram", "num_retracted_reqs"]
# SGLang keys used to determine the grid origin in App 3ea11c8a.
CHART = {"token_usage", "cached_tokens", "prompt_tokens", "generation_tokens", "num_running_reqs",
         "num_queue_reqs", "realtime_tokens", "hicache_host_used_tokens", "hicache_host_total_tokens"}

def read_server(path):
    """Use the known pretty-printed AIPerf 1.1 layout to skip unrelated large histograms."""
    with path.open("rb") as fd, mmap.mmap(fd.fileno(), 0, access=mmap.ACCESS_READ) as doc:
        header = json.loads(doc[:doc.find(b'  "metrics_phase"')].rstrip(b',\n ') + b'}')
        phases = {}
        j = doc.find(b'  "warmup_metrics": {')
        assert header["schema_version"] == "1.1" and j > 0
        first, gaps = [], []
        for phase, lo, hi in (("profiling", 0, j), ("warmup", j, len(doc))):
            rows = {}
            headings = list(re.finditer(rb'\n    "(sglang:[^"\n]+)": \{', doc[lo:hi]))
            for idx, m in enumerate(headings):
                name = m[1].decode().split(":", 1)[1]
                if name not in CHART and name not in NAMES:
                    continue
                a = lo + m.end() - 1
                end = lo + headings[idx+1].start() if idx+1 < len(headings) else hi
                end = doc.find(b'\n    }', a, end) + 6
                series = json.loads(doc[a:end])["series"]
                if name in NAMES:
                    rows[name] = series
                if name in CHART:
                    for s in series:
                        ts = s.get("timeslices", [])
                        if not ts:
                            continue
                        first.append(ts[0]["start_ns"])
                        if len(ts) > len(gaps)+1:
                            gaps = [float(v["start_ns"]) - float(u["start_ns"]) for u, v in zip(ts, ts[1:])]
            phases[phase] = rows
        assert median(gaps) == 1e9
        return header, phases, min(first)

def old_grid(phases, name, origin):
    # Old chart merged phase arrays, keyed coincident scrapes by endpoint and labels, then sampled
    # the last observed rate on a common floating-point seconds grid. one logical endpoint here.
    components = defaultdict(lambda: defaultdict(list))
    for records in phases.values():
        for s in records[name]:
            labels = tuple(sorted(s["labels"].items()))
            component = components[(s["endpoint_url"], labels)]
            for v in s["timeslices"]:
                component[(float(v["start_ns"]) - float(origin))/1e9].append(v["rate"])
    lines = []
    for values in components.values():
        times = sorted(values)
        hold = 5 * median([b-a for a,b in zip(times,times[1:])])
        lines.append((times, {t: sum(v)/len(v) for t,v in values.items()}, hold))
    total, ticks = 0.0, 0
    start = math.ceil(min(t[0] for t,_,_ in lines)-1e-6)
    end = math.floor(max(t[-1] for t,_,_ in lines)+1e-6)
    for t in range(start, end+1):
        contributions = []
        for times, vals, hold in lines:
            i = bisect_right(times, t)-1
            if i >= 0 and t <= times[-1] and t-times[i] <= hold:
                contributions.append(vals[times[i]])
        if contributions:
            total += sum(contributions)
            ticks += 1
    return total, ticks

def requests_by_phase(path, ranges):
    ids = set()
    by_phase = defaultdict(Counter)
    start_end = defaultdict(list)
    for line in path.open():
        r = json.loads(line)
        m, metrics = r["metadata"], r["metrics"]
        phase = m["benchmark_phase"]
        uid = m["x_request_id"]
        assert uid not in ids
        ids.add(uid)
        assert not r.get("error") and not m.get("was_cancelled") and not m.get("context_overflow_skip")
        start, end = m["request_start_ns"], m["request_end_ns"]
        assert ranges[phase]["start_ns"] <= start <= end <= ranges[phase]["end_ns"]
        pr = metrics["usage_prompt_tokens"]["value"]
        field = metrics.get("usage_prompt_cache_read_tokens")
        hit = field["value"] if field is not None else 0
        assert 0 <= hit <= pr and int(hit)==hit and int(pr)==pr
        by_phase[phase].update(requests=1, prompt=pr, observed_hits=hit, cache_field_absent=int(field is None),
                              input_sequence_length=metrics["input_sequence_length"]["value"],
                              completion=metrics["usage_completion_tokens"]["value"])
        start_end[phase].append((start, end, uid, pr, hit))
    for phase, pairs in start_end.items():
        by_phase[phase].update(first_request_ns=min(p[0] for p in pairs),last_response_ns=max(p[1] for p in pairs))
        by_phase[phase]["last_four_completions"] = [dict(request_id=a[2], end_ns=a[1], prompt=a[3], observed_hit=a[4])
                                                   for a in nlargest(4,pairs,key=lambda a:a[1])]
    return {p: dict(d) for p,d in by_phase.items()}

def csv_totals(path):
    # Each metric type is its own CSV section with a different header.
    sums = Counter()
    for row in csv.reader(path.open()):
        if row and row[0].lower() == "endpoint":
            continue
        if len(row)>5 and row[1]=="counter" and row[2] in ("sglang:cached_tokens","sglang:prompt_tokens"):
            sums[row[2]] += int(float(row[4]))
    return dict(sums)

def investigate(point, work, public):
    d = work / point
    header, phases, origin = read_server(d/"server_metrics_export.json")
    ranges = header["summary"]["phase_time_ranges"]
    req = requests_by_phase(d/"profile_export.jsonl", ranges)
    agg = json.loads((d/"aggregate.json").read_text())
    assert agg["recipe_fingerprint"] == public["recipe_fingerprint"] and agg["image"]==public["image"]
    assert agg["conc"]==public["conc"] and public["offload_mode"]=="off"
    assert header["benchmark_id"] in (d/"server_metrics_export.csv").read_text().splitlines()[3]
    summary = json.loads((d/"profile_export_aiperf.json").read_text())
    assert header["benchmark_id"] == summary["benchmark_id"]
    per = []
    reset = [line for line in (d/"aiperf.log").read_text().splitlines() if "counter reset(s)" in line]
    for phase, rows in phases.items():
        for key, series in rows.items():
            for s in series:
                ts = s["timeslices"]
                field = "sum" if "histogram" in key else "total"
                if not ts or field not in ts[0]:
                    continue
                active = [v for v in ts if v[field]>0]
                bound = ranges["profiling"]["start_ns"]
                between = [v for v in ts if v["start_ns"] <= bound < v["end_ns"]]
                per.append(dict(phase=phase,metric=key,endpoint=s["endpoint_url"],labels=s["labels"],
                                stats_total=s["stats"][field],stats_count=s["stats"].get("count"),
                                slice_total=sum(x[field] for x in ts),slice_count=sum(x.get("count",0) for x in ts),
                                first_slice_ns=ts[0]["start_ns"],last_slice_end_ns=ts[-1]["end_ns"],
                                before_profile=sum(v[field] for v in ts if v["end_ns"] <= bound),
                                boundary=[{k:v.get(k) for k in ("start_ns","end_ns",field)} for v in between],
                                first_positive=active[0] if (active and "histogram" not in key) else None,
                                negative_slices=sum(x[field]<0 for x in ts)))
    def count(phase, key, field, **labels):
        return int(sum(r[field] for r in per if r["phase"]==phase and r["metric"]==key
                       and all(r["labels"].get(k)==v for k,v in labels.items())))
    p, w = "profiling", "warmup"
    h,prompt = [count(p,k,"slice_total") for k in ("cached_tokens","prompt_tokens")]
    csv_sums = csv_totals(d/"server_metrics_export.csv")
    stat_h,stat_p = [count(p,k,"stats_total") for k in ("cached_tokens","prompt_tokens")]
    assert [stat_h,stat_p] == [csv_sums["sglang:cached_tokens"],csv_sums["sglang:prompt_tokens"]]
    assert agg["server_metrics"]["tokens"]["prompt_total"]==stat_p
    assert agg["server_metrics"]["cache"]["cached_tokens_by_source"]=={"device":stat_h}
    aggregate = round(stat_h/stat_p,5)
    assert aggregate == agg["server_metrics"]["cache"]["gpu_cache_hit_rate"]
    old_h,hticks = old_grid(phases,"cached_tokens",origin)
    old_p,pticks = old_grid(phases,"prompt_tokens",origin)
    # Independent server conservation check. Histograms contain both phases in these exports.
    hist = {}
    for phase in (w,p):
        hist[phase] = {k:count(phase,k,"stats_total") for k in ("prompt_tokens_histogram","uncached_prompt_tokens_histogram")}
        hist[phase]["observations"]=count(phase,"prompt_tokens_histogram","stats_count")
        assert hist[phase]["observations"]==count(phase,"uncached_prompt_tokens_histogram","stats_count")
    hp = hist[p]["prompt_tokens_histogram"] - hist[w]["prompt_tokens_histogram"]
    miss = hist[p]["uncached_prompt_tokens_histogram"] - hist[w]["uncached_prompt_tokens_histogram"]
    justified = (hp == prompt == req[p]["prompt"] and hp-miss==req[p]["observed_hits"]
                 and hist[p]["observations"]-hist[w]["observations"]==req[p]["requests"]
                 and hist[w]["observations"]==req[w]["requests"]
                 and hist[w]["prompt_tokens_histogram"]==req[w]["prompt"]
                 and hist[w]["prompt_tokens_histogram"]-hist[w]["uncached_prompt_tokens_histogram"]==req[w]["observed_hits"]
                 and req[w]["observed_hits"]>0 and h in (req[p]["observed_hits"],req[w]["observed_hits"]+req[p]["observed_hits"]))
    value = (hp-miss)/hp if justified else None
    if value is not None:
        assert math.isclose(summary["overall_usage_prompt_cache_read_pct"]["avg"]/100,value,abs_tol=1e-14)
    return dict(point=int(point),concurrency=public["conc"],image=public["image"],recipe=public["recipe_fingerprint"],
                benchmark_id=header["benchmark_id"],harness=header["aiperf_version"],endpoint_info=header["summary"]["endpoint_info"],
                ranges=ranges,requests=req,series=per,device_reset_warnings=[x for x in reset if "'cache_source': 'device'" in x],
                all_counter_reset_warnings=len(reset),csv=csv_sums,producer_ratio=stat_h/stat_p,aggregate=aggregate,
                historical=dict(grid_origin_ns=origin,hits=old_h,hit_ticks=hticks,prompt=old_p,prompt_ticks=pticks,rate=old_h/old_p),
                current=dict(hits=h,prompt=prompt,overflow=h-prompt,rate=h/prompt if h<=prompt else None),
                histograms=hist,profiling_misses=miss,recovered=value,device_only=True,
                public_gpu_rate=public["metrics"].get("server_gpu_cache_hit_rate"),
                usage_summary_pct=summary["overall_usage_prompt_cache_read_pct"]["avg"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    public={str(r["id"]):r for r in json.load(gzip.open(CASE/"evidence/public-benchmarks.json.gz"))}
    results={i:investigate(i,args.work,public[i]) for i in MANIFEST}
    args.out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n")
    for i,r in results.items():
        print(i,r["aggregate"],r["historical"]["rate"],r["current"]["rate"],r["recovered"])
