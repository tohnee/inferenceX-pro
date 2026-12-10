"""Independent Python mirror of timeline v6 for the ten valid JSONL profiles."""

import json


def build(profile_bytes):
    parsed = list(map(json.loads, profile_bytes.splitlines()))
    kept = []
    parents = {}
    roots = {}
    # In the JS parser, wall-clock ns are Numbers so subtraction uses IEEE doubles.
    for i, rec in enumerate(parsed, 1):
        m = rec["metadata"]
        c = m.get("credit_issued_ns", m.get("request_start_ns"))
        e = m.get("request_end_ns")
        if c is None or e is None:
            continue
        kept.append((i, rec, float(c), float(e)))
        s = m.get("x_correlation_id")
        r = m.get("root_correlation_id")
        p = m.get("parent_correlation_id")
        if s and r:
            roots[s] = r
        if s and p:
            parents[s] = p

    def key(m):
        if m.get("root_correlation_id"):
            return m["root_correlation_id"]
        first = s = m.get("x_correlation_id")
        seen = set()
        while s not in seen:
            if s in roots:
                return roots[s]
            if s not in parents:
                return s
            seen.add(s)
            s = parents[s]
        return first

    origin = min(x[2] for x in kept)
    final = max(x[3] for x in kept)
    starts = {}
    for _, rec, c, e in kept:
        k = key(rec["metadata"])
        if k is not None:
            starts[k] = min(starts.get(k, c), c)
    ranks = {k: i for i, k in enumerate(sorted(starts, key=lambda k: (starts[k], k)))}

    def offset(v):
        return int(float(v) - origin) if v is not None else None

    def val(obj, k):
        v = obj.get(k)
        return v.get("value") if isinstance(v, dict) else v

    requests = []
    for i, rec, c, e in kept:
        m = rec["metadata"]
        metrics = rec["metrics"]
        tpot = val(metrics, "time_per_output_token")
        row = dict(
            cid=m.get("conversation_id", "unknown"),
            ti=m.get("turn_index", 0),
            wid=m.get("worker_id", "unknown"),
            ad=m.get("agent_depth", 0),
            phase=m.get("benchmark_phase", "unknown"),
            credit=offset(c),
            start=offset(m.get("request_start_ns", c)),
            ack=offset(m.get("request_ack_ns")),
            end=offset(e),
            ttftMs=val(metrics, "time_to_first_token"),
            tpotMs=val(metrics, "inter_token_latency") if tpot is None else tpot,
            isl=val(metrics, "input_sequence_length"),
            osl=val(metrics, "output_sequence_length"),
            cancelled=m.get("was_cancelled") is True,
        )
        k = key(m)
        if k in ranks:
            row["ri"] = ranks[k]
        for out, field in [
            ("srcTrace", "source_trace_id"),
            ("srcOuter", "source_outer_idx"),
            ("srcInner", "source_inner_idx"),
            ("srcKind", "source_kind"),
        ]:
            if m.get(field) is not None:
                row[out] = m[field]
        requests.append((i, row))
    requests.sort(key=lambda ir: ir[1]["start"])
    # JSON.stringify in JS prints the shortest round-tripping decimal for the supplied double.
    from decimal import Decimal

    def ns(n):
        return int(Decimal(repr(n)))

    return dict(
        version=6,
        startNs=ns(origin),
        endNs=ns(final),
        durationS=max(final - origin, 0) / 1e9,
        requests=[r for i, r in requests],
    ), [i for i, r in requests]
