"""Check raw and staged identities against a disposable database. No DML or credentials."""

import gzip
import io
import json
import sys

if __package__:
    from .logs import verify as verify_logs
    from .recompute import (
        EXPECTED,
        HERE,
        SLOTS,
        canonical,
        catalog,
        load,
        require,
        sha_stream,
    )
else:
    from logs import verify as verify_logs
    from recompute import (
        EXPECTED,
        HERE,
        SLOTS,
        canonical,
        catalog,
        load,
        require,
        sha_stream,
    )


def text(x):
    return x.decode().strip() if isinstance(x, bytes) else x.strip()


def verify(sql, local_ids=None, expected=None):
    expected = catalog() if expected is None else expected
    require(expected == load(EXPECTED), "unapproved expected catalog")
    local_ids = local_ids if local_ids is not None else {s: int(s) for s in SLOTS}
    local_ids = {str(k): int(v) for k, v in local_ids.items()}
    require(
        local_ids.keys() == expected.keys() and len(set(local_ids.values())) == 3,
        "local id set mismatch",
    )
    result = {}
    for p, e in expected.items():
        id_ = local_ids[p]
        row = sql(f"""SELECT jsonb_build_object('br',to_jsonb(br)-'metrics','config',to_jsonb(c)-'id',
                 'source_run_id',w.github_run_id,'run_attempt',w.run_attempt,'csv',encode(sha256(a.server_metrics_csv),'hex'),
                 'requests',a.request_count,'psize',a.profile_export_uncompressed_size,
                 'ssize',a.server_metrics_json_uncompressed_size,
                 'logname',l.file_name,'logsha',encode(sha256(convert_to(l.server_log,'UTF8')),'hex'),
                 'logs',(select coalesce(jsonb_object_agg(file_name,encode(sha256(convert_to(log_text,'UTF8')),'hex')),'{{}}'::jsonb) from server_log_files where server_log_id=l.id),
                 'timeline_hash_valid',a.request_timeline_sha256=sha256(a.request_timeline_gz))
                 FROM benchmark_results br JOIN configs c ON c.id=br.config_id
                 JOIN workflow_runs w ON w.id=br.workflow_run_id
                 JOIN agentic_trace_replay a ON a.id=br.trace_replay_id
                 JOIN server_logs l ON l.id=br.server_log_id
                 WHERE br.id={id_}""")
        require(bool(row), p + ": missing point or attachment")
        raw = json.loads(row)
        br = raw["br"]
        tid = int(br["trace_replay_id"])
        require(
            br["agentx_source_sha256"] == e["source_sha256"],
            p + ": source fingerprint mismatch",
        )
        require(raw["config"] == e["config"], p + ": config mismatch")
        require(
            raw["source_run_id"] == e["source_run_id"]
            and raw["run_attempt"] == e["run_attempt"],
            p + ": run mismatch",
        )
        require(all(br[k] == v for k, v in e["slot"].items()), p + ": slot mismatch")
        require(
            raw["logname"] == e["primary_log_name"]
            and raw["logsha"] == e["primary_log_sha256"],
            p + ": primary log mismatch",
        )
        require(
            raw["csv"] == e["server_csv_sha256"], p + ": server metrics CSV mismatch"
        )
        require(
            raw["requests"] == e["profile_count"] and raw["timeline_hash_valid"],
            p + ": timeline count/digest mismatch",
        )
        require(
            raw["psize"] == e["profile_bytes"]
            and raw["ssize"] == e["server_metrics_bytes"],
            p + ": attachment size mismatch",
        )

        def blob(expr):
            data = bytes.fromhex(
                text(
                    sql(
                        f"SELECT encode({expr},'hex') FROM agentic_trace_replay WHERE id={tid}"
                    )
                )
            )
            require(bool(data), p + ": missing " + expr)
            return data

        def digest(expr):
            with gzip.GzipFile(fileobj=io.BytesIO(blob(expr))) as f:
                return sha_stream(f)

        actual = digest(
            f"coalesce(profile_export_jsonl_gz,(select string_agg(data,''::bytea order by part) from agentic_trace_profile_chunks where trace_replay_id={tid}))"
        )
        require(actual == e["profile_sha256"], p + ": profile mismatch")
        require(
            digest("server_metrics_json_gz") == e["server_metrics_sha256"],
            p + ": server metrics JSON mismatch",
        )
        require(
            canonical(json.loads(gzip.decompress(blob("request_timeline_gz"))))
            == e["timeline_sha256"],
            p + ": timeline content mismatch",
        )
        verify_logs(
            sql, p, br["server_log_id"], {raw["logname"]: raw["logsha"], **raw["logs"]}
        )
        result[p] = {
            s: e[s]
            for s in (
                "source_sha256",
                "profile_sha256",
                "server_metrics_sha256",
                "primary_log_sha256",
                "raw_artifact_id",
                "aggregate_artifact_id",
                "log_artifact_id",
                "timeline_sha256",
                "server_csv_sha256",
                "fields",
            )
        }
        result[p].update(
            local_id=id_, trace_replay_id=tid, server_log_id=br["server_log_id"]
        )
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent))
    from correction.session import DB

    expected = catalog()
    with DB().tx(readonly=True) as q:
        print(json.dumps(verify(q, expected=expected), indent=2, sort_keys=True))
