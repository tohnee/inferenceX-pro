"""Compare the three rounds field by field and assert the observed SQL transition."""
import argparse
import csv
import io
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRIFT = {"439242": 34, "440062": 1, "445010": 2}
SCENARIOS = ("repeat", "missing-trace", "missing-log", "missing-both", "cross-source", "upgrade-drift")
MISSING = "<absent>"


def load(path):
    return json.loads(path.read_bytes())


def changed(first, second):
    return sorted(k for k in first.keys() | second.keys()
                  if first.get(k, MISSING) != second.get(k, MISSING))


def metrics(stage):
    return stage["row"]["metrics"]


def check_cases(folder, point, version, reference):
    scenarios = []
    for name in SCENARIOS:
        trial = load(folder / f"{point}-{name}.json")
        one, two, three = trial["stages"]
        assert trial["aggregate_ref"] == reference["aggregate_ref"]
        assert trial["aggregate"] == reference["aggregate"]
        assert metrics(one) == metrics(reference["stages"][0])
        fingerprint = reference["stages"][0]["row"]["agentx_source_sha256"]
        assert len(fingerprint) == 64
        for step in trial["stages"]:
            assert step["row"]["agentx_source_sha256"] == fingerprint
            assert step["row"]["id"] == one["row"]["id"]
            assert step["counts"]["benchmark_results"] == 1
            assert step["state"]["sources"] == ["B","B","B"]
            if step["input"] == "B":
                receipt, = step["receipt"]["agenticSubmissions"]
                assert receipt["agentx_source_sha256"] == fingerprint
                assert receipt["submission_valid"] is True and receipt["decision"] == "written"
                assert set(step["prepared_aggregate_sha256"]) == {reference["aggregate_ref"]["member_sha256"]}
                assert receipt["sha256"] == reference["aggregate_ref"]["member_sha256"]
                assert not any(step["exit_codes"].values())
            if step["events"]:
                assert step["events"][-1]["new_state"]["metrics"] == metrics(step)
        first_diff = changed(metrics(one), metrics(two))
        last_diff = changed(metrics(one), metrics(three))
        if name.startswith("missing"):
            cleared = trial["intervention"]["row"]
            for kind,key in (("trace","trace_replay_id"),("log","server_log_id")):
                missing = name in ("missing-both", "missing-" + kind)
                assert (cleared[key] is None) == missing
                assert (one["row"][key] != two["row"][key]) == missing
                assert two["row"][key] == three["row"][key]
            assert two["counts"] == three["counts"]
        if name == "cross-source":
            decision, = two["receipt"]["agenticSubmissions"]
            assert decision["decision"] == "source_conflict"
            assert decision["agentx_source_sha256"] != fingerprint
            assert two["receipt"]["warnings"]
            assert three["receipt"]["agenticSubmissions"][0]["submission_valid"] is False
            assert not two["events"] and not three["events"]
            assert one["row"] == two["row"] == three["row"]
            assert one["xmin"] == two["xmin"] == three["xmin"]
        elif name == "upgrade-drift":
            assert len(first_diff) == DRIFT[point]
            assert metrics(two) == metrics(three)
        elif version == "after":
            assert not first_diff and not last_diff
            assert two["row"] == three["row"]
            if name == "repeat":
                assert one["row"] == two["row"]
            for step in (two, three):
                assert all(e["new_state"]["metrics"] == metrics(one) for e in step["events"])
        elif name == "repeat":
            assert len(first_diff) == DRIFT[point]
            assert changed(one["row"], two["row"]) == ["metrics"]
            assert two["row"] == three["row"]
            event, = two["events"]
            assert "on conflict" in event["query"].lower() and event["op"] == "UPDATE"
            assert event["old_state"]["metrics"] == metrics(one)
            assert event["new_state"]["metrics"] == metrics(two)
            assert event["seq"] == (5 if point == "445010" else 6)
        if name == "repeat":
            assert one["counts"] == two["counts"] == three["counts"]
        scenarios.append(dict(point=point, version=version, scenario=name,
                              changed_1_2=len(first_diff), changed_1_3=len(last_diff),
                              events_2=len(two["events"]),events_3=len(three["events"]),
                              trace_ids="/".join(str(s["row"]["trace_replay_id"]) for s in trial["stages"]),
                              log_ids="/".join(str(s["row"]["server_log_id"]) for s in trial["stages"])))
    return scenarios


def aggregate_lookup(aggregate):
    """Lookup source paths for scalar DB columns before the mapper applies preferences."""
    values = {}
    def add(key, path):
        val = aggregate
        for part in path:
            if not isinstance(val, dict) or part not in val:
                return
            val = val[part]
        values[key] = ("/" + "/".join(path), val)
    for key in aggregate:
        add(key,[key])
    req = aggregate["request_metrics"]
    for group,blocks in (("latency",req["latency"]),("tokens",req["tokens"]),("",{"qps":req["qps"]})):
        for name, vals in blocks.items():
            if not isinstance(vals,dict):
                continue
            suffix = {"input":"input_tokens","output_actual":"output_tokens_actual",
                      "output_expected":"output_tokens_expected"}.get(name,name)
            for stat in vals:
                key = ("median" if stat=="p50" else stat) + "_" + suffix
                add(key,["request_metrics"]+([group] if group else [])+[name,stat])
    for kind in ("input","output","total"):
        key = kind + "_tput_tps"
        add(key,["request_metrics","throughput",kind,"tokens_per_second"])
        add(("" if kind=="total" else kind+"_")+"tput_per_gpu",["request_metrics","throughput","per_gpu",key])
    for kind in ("gpu","cpu","external"):
        add("server_"+kind+"_cache_hit_rate",["server_metrics","cache",kind+"_cache_hit_rate"])
    for key,path in {
        "duration_seconds":"request_metrics/throughput/duration_seconds",
        "theoretical_cache_hit_rate":"request_metrics/cache/theoretical_cache_hit_rate",
        "gpu_kv_cache_usage_pct":"server_metrics/kv_cache/gpu_usage_pct",
        "total_prompt_tokens":"server_metrics/tokens/prompt_total",
        "total_generation_tokens":"server_metrics/tokens/generation_total",
        "total_requests_completed":"server_metrics/tokens/requests_completed",
        "kv_offload_backend_version":"kv_offload_backend/version",
        "offload_mode":"kv_offloading",
    }.items():
        add(key,path.split("/"))
    return values


def fields(point, before, after, oracle):
    stages = before["stages"] + after["stages"]
    source = aggregate_lookup(before["aggregate"])
    mapped = stages[0]["events"][0]["new_state"]["metrics"]
    rows = []
    for key in sorted(set().union(*(metrics(s) for s in stages), mapped)):
        vals = [metrics(s).get(key, MISSING) for s in stages]
        ref = oracle.get(key, {})
        drift = vals[0] != vals[1]
        if drift:
            expected = ref["value"]
            assert vals[0] == expected,(point,key,expected,vals[0])
            assert vals[1] == MISSING or not math.isclose(vals[1],expected,rel_tol=1e-10,abs_tol=1e-12)
        path, val = source.get(key, ("", MISSING))
        row = dict(point=point,field=key,aggregate_path=path,aggregate=json.dumps(val) if isinstance(val,dict) else val,
                   first_sql=mapped.get(key,MISSING),oracle=ref.get("value",""),policy=ref.get("policy",""),
                   drift=drift,first_regression_seq=stages[1]["events"][0]["seq"] if drift else "")
        row.update(zip(("before_1","before_2","before_3","after_1","after_2","after_3"),vals))
        rows.append(row)
    return rows


def check(root):
    cases, rows, events = [], [], []
    oracle = load(HERE.parent / "oracle/values.json")
    for point in DRIFT:
        before,after = [load(root / folder / f"{point}-repeat.json") for folder in ("before","after")]
        rows.extend(fields(point,before,after,oracle[point]))
        for version,trial in (("before",before),("after",after)):
            cases.extend(check_cases(root/version,point,version,before))
            for i,stage in enumerate(trial["stages"],1):
                for event in stage["events"]:
                    prev = (event["old_state"] or {}).get("metrics",{})
                    now = event["new_state"]["metrics"]
                    events.append(dict(point=point,version=version,round=i,seq=event["seq"],op=event["op"],
                                       keys=len(now),changed=len(changed(prev,now)),
                                       fields=" ".join(changed(prev,now)),query=event["query"]))
    for folder, idx in (("before",1),("after",0)):
        race = load(root/folder/"race.json")
        assert "insert into benchmark_results" in race["blocked_statement"].lower()
        stages = load(root/folder/"439242-repeat.json")["stages"]
        assert race["final"]["metrics_sha256"] == stages[idx]["state"]["metrics_sha256"]
        assert race["final"]["sources"]==["B","B","B"]
        for writer in race["writers"]:
            assert not any(writer["exit_codes"].values())
    print(f"Verified {len(cases)} trials, {len(rows)} fields, 37 drifts and two competing-writer tests.")
    return {"fields":rows,"scenarios":cases,"events":events}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    parser.add_argument("--compare",type=Path)
    args=parser.parse_args()
    tables=check(HERE)
    if args.compare:
        assert check(args.compare)==tables
    for name,rows in tables.items():
        buf=io.StringIO()
        writer=csv.DictWriter(buf,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        path=HERE/(name+".csv")
        if args.write:
            path.write_bytes(buf.getvalue().encode())
        else:
            assert path.read_bytes()==buf.getvalue().encode()


if __name__=="__main__":
    main()
