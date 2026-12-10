"""Reproduce the independently captured public state after the isolated official ingests."""

import gzip, json, sys
import prepare as q

sys.path.insert(0, str(q.CASE / "inspection"))
from public import urls

PUBLIC = q.CASE / "inspection/public"
HTTP = q.r.load(PUBLIC / "http.json")
LOG = q.r.load(q.CASE / "seed/server-logs.json")


def get(path):
    h = HTTP[path]
    data = gzip.decompress((PUBLIC / (h["sha256"] + ".gz")).read_bytes())
    assert q.r.sha(data) == h["sha256"] and h["status"] == 200
    return json.loads(data)


def hydrate(bindings):
    source = {(b["point_id"], b["role"]): dict(b) for b in bindings}
    out = []
    for orig in bindings:
        b = orig.copy()
        p, role = b["point_id"], b["role"]
        key = str(p)
        bench, timeline, chart = urls(key)
        linked = source[p, role]
        if role == "original":
            pub = next(obj for obj in get(bench) if obj["id"] == key)
            current = json.loads(
                q.sql(f"select to_jsonb(br) from benchmark_results br where id={p}")
            )
            for k in (
                "conc",
                "isl",
                "osl",
                "recipe_fingerprint",
                "benchmark_type",
                "offload_mode",
                "image",
                "workers",
                "date",
            ):
                assert current[k] == pub[k], (p, k, current[k], pub[k])
            for k in (
                "median_ttft",
                "total_requests_completed",
                "tput_per_gpu",
                "duration_seconds",
                "total_prompt_tokens",
                "total_generation_tokens",
            ):
                assert current["metrics"][k] == pub["metrics"][k], (p, k)
            expected = get(timeline)
            matches = []
            for (id_, tag), s in source.items():
                if id_ != p:
                    continue
                tid = s["trace_replay_id"]
                t = json.loads(gzip.decompress(q.get_blob(tid, "request_timeline_gz")))
                if expected == t:
                    matches.append(s)
            [linked] = matches
            assert (linked["role"] == "replacement") == (p in (439242, 440062))
            # The public exactRun API may include later metric backfills. Restore the captured JSON, after proving primary aggregate identity.
            old = current["metrics"]
            new = pub["metrics"]
            b["reconstructed_metric_differences"] = sorted(
                k for k in old.keys() | new.keys() if old.get(k) != new.get(k)
            )
            b["public_benchmark_response_sha256"] = HTTP[bench]["sha256"]
            b["public_timeline_response_sha256"] = HTTP[timeline]["sha256"]
            b["public_chart_response_sha256"] = HTTP[chart]["sha256"]
            q.sql(f"""UPDATE benchmark_results SET metrics={q.as_json(new)},
                   power_audit={q.as_json(pub["power_audit"]) if pub["power_audit"] is not None else "NULL"},
                   trace_replay_id={linked["trace_replay_id"]},server_log_id={linked["server_log_id"]}
                   WHERE id={p}""")
            b["metrics_sha256"] = q.r.sha(
                q.r.encode(
                    json.loads(
                        q.sql(f"select metrics from benchmark_results where id={p}")
                    )
                )
            )
            q.sql(
                f"update lab.candidates set row_data=(select to_jsonb(br) from benchmark_results br where id={p}) where point_id={p} and role='original'"
            )
        b.update(
            aggregate_paired_profile_sha256=b["profile_member_sha256"],
            aggregate_paired_profile_requests=b["profile_requests"],
        )
        b.update(
            profile_artifact_id=linked["raw_artifact_id"],
            profile_zip_path=linked["raw_zip_path"],
            profile_zip_sha256=linked["raw_zip_sha256"],
            profile_source_role=linked["role"],
        )
        for k in (
            "profile_member_sha256",
            "profile_requests",
            "timeline_requests",
            "timeline_sha256",
            "trace_replay_id",
            "server_logs_artifact_id",
            "server_logs_artifact_name",
            "server_logs_zip_sha256",
            "server_logs_zip_path",
            "server_log_id",
        ):
            b[k] = linked[k]
        logsha = q.sql(
            f"select encode(sha256(convert_to(server_log,'UTF8')),'hex') from server_logs where id={b['server_log_id']}"
        ).decode()
        b["server_log_primary_sha256"] = logsha
        if role == "original":
            assert logsha == LOG[key]["sha256"]
        q.sql(
            f"update lab.candidates set binding={q.as_json(b)} where point_id={p} and role='{role}'"
        )
        out.append(b)
    return out
