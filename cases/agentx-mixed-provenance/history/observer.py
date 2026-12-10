"""Read an observe.sql witness through a function sql(statement)->bytes or str."""

import gzip, hashlib, json, zipfile
from functools import lru_cache
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "agentx-current-replay"
PROVENANCE = json.loads((BASE / "pipeline/provenance.json").read_bytes())
ARCHIVES = [BASE / "pipeline/archives", BASE / "retry/archives"]
PROFILE = "aiperf_artifacts/profile_export.jsonl"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def txt(v):
    return (v.decode() if isinstance(v, bytes) else str(v)).strip()


@lru_cache(None)
def catalog(point_id):
    point = PROVENANCE[str(point_id)]
    inv = json.loads(
        (
            BASE
            / (
                "retry/inventory.json"
                if str(point_id) == "445010"
                else "pipeline/inventory.json"
            )
        ).read_text()
    )
    arts = inv[str(point["run"])]["artifacts"]
    out = []
    for c in point["candidates"]:
        raw, bmk = c["raw"], c["aggregate"]
        role = (
            "original"
            if raw["id"] == point["original_raw_id"]
            else "replacement"
            if raw["id"] == point["selected_raw_id"]
            else "other"
        )
        rawzip = BASE / raw["path"]
        aggzip = BASE / bmk["path"]
        assert (
            sha(rawzip.read_bytes()) == raw["sha256"]
            and sha(aggzip.read_bytes()) == bmk["sha256"]
        )
        with zipfile.ZipFile(rawzip) as z:
            profile = z.read(PROFILE) if PROFILE in z.namelist() else None
        with zipfile.ZipFile(aggzip) as z:
            val = json.loads(z.read(bmk["member"]))
            if isinstance(val, list):
                [val] = val
        logname = "server_logs_" + raw["name"].removeprefix("agentic_")
        log_art = min(
            [a for a in arts if a["name"] == logname],
            key=lambda a: abs(a["id"] - raw["id"]),
        )
        zpath = next(
            f for f in (d / f"{log_art['id']}.zip" for d in ARCHIVES) if f.is_file()
        )
        assert "sha256:" + sha(zpath.read_bytes()) == log_art["digest"]
        logs = {}
        with zipfile.ZipFile(zpath) as z:
            for n in z.namelist():
                if n.lower().endswith(".log"):
                    data = z.read(n)
                    logs[n] = sha(data.replace(b"\x00", b""))
        out.append(
            dict(
                role=role,
                raw_id=raw["id"],
                bmk_id=bmk["id"],
                server_logs_id=log_art["id"],
                bmk_name=bmk["name"],
                bmk_member=bmk["member"],
                bmk_sha256=bmk["member_sha256"],
                submission_valid=c["submission_valid"],
                completed=c["completed"],
                throughput=c["tput_per_gpu"],
                median_ttft=val.get("request_metrics", {})
                .get("latency", {})
                .get("ttft", {})
                .get("p50"),
                profile_sha256=sha(profile) if profile else None,
                profile_rows=len(profile.splitlines()) if profile else 0,
                server_logs=logs,
                attempt=c["producer_attempt"],
                invalid_reasons=c["invalid_reasons"],
            )
        )
    return out


def origin(candidates, predicate):
    result = [r["role"] for r in candidates if predicate(r)]
    return result[0] if len(result) == 1 else "other"


def extract(sql, point_id):
    """Call after ingestion, while the disposable DB is live. No writes."""
    point_id = str(point_id)
    refs = catalog(point_id)
    conc = int(PROVENANCE[point_id]["slot"]["conc"])
    sqlrows = sql(
        f"select coalesce(jsonb_agg(to_jsonb(e) order by seq),'[]'::jsonb) from ixobs.events e where conc={conc}"
    )
    events = json.loads(sqlrows)

    @lru_cache(None)
    def payload(key):
        assert len(key) == 64 and all(ch in "0123456789abcdef" for ch in key)
        buf = bytes.fromhex(
            txt(
                sql(
                    f"select encode(data,'hex') from ixobs.payloads where gz_sha='{key}'"
                )
            )
        )
        assert sha(buf) == key
        raw = gzip.decompress(buf)
        return sha(raw), len(raw.splitlines())

    def state(raw):
        if raw is None:
            return None
        raw = dict(raw)
        metrics = raw["metrics"]
        cnt = metrics.get("total_requests_completed")
        tp = metrics.get("tput_per_gpu")
        ttft = metrics.get("median_ttft")
        source = origin(
            refs,
            lambda r: (
                r["completed"] == cnt
                and r["throughput"] == tp
                and r["median_ttft"] == ttft
            ),
        )
        key = raw["profile_gz_sha256"]
        profile_sha, n = payload(key) if key else (None, None)
        ps = (
            origin(refs, lambda r: r["profile_sha256"] == profile_sha)
            if profile_sha
            else None
        )
        log = raw["server_log_sha256"]
        ls = origin(refs, lambda r: log in r["server_logs"].values()) if log else None
        raw.update(
            metrics_source=source,
            profile_source=ps,
            log_source=ls,
            profile_sha256=profile_sha,
            profile_rows=n,
            metrics_sha256=sha(encode(metrics)),
            completed=cnt,
            throughput=tp,
            median_ttft=ttft,
            mixed=(len({source, ps, ls} - {None, "other"}) > 1),
        )
        return raw

    for e in events:
        for k in ("old_state", "new_state"):
            e[k] = state(e[k])
    # Concurrency is used as a cheap SQL filter. Retain only primary IDs positively identified
    # with this point's aggregate in at least one step; other models may share concurrency.
    ids = {
        e["point_id"]
        for e in events
        if any(
            e[k] and e[k]["metrics_source"] in ("original", "replacement")
            for k in ("new_state", "old_state")
        )
    }
    if ids:
        events = [e for e in events if e["point_id"] in ids]
    first = next(
        (e for e in events if e["new_state"] and e["new_state"]["mixed"]), None
    )
    return dict(
        point_id=point_id,
        events=events,
        first_mixed=first,
        final=events[-1]["new_state"] if events else None,
        candidates=refs,
    )
