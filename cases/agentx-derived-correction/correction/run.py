"""Repair a pinned 37-field delta on exactly three rows of a disposable PG cluster."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from session import DB, require, expr, lit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
PRIOR = HERE.parents[1] / "agentx-ingest-idempotence"
GPU = "server_gpu_cache_hit_rate"
CACHE = {GPU, "server_cpu_cache_hit_rate"}
FAMILY = {
    s + "_" + k
    for s in ("mean", "median", "p75", "p90", "p95", "p99", "p99.9", "std")
    for k in ("full_response_itl", "full_response_intvty", "itl", "intvty")
}
SCOPE = {"439242": FAMILY | CACHE, "440062": {GPU}, "445010": CACHE}
LOCK = """lock table ixfix.batch,ixfix.events,benchmark_results,benchmark_result_gpu_metrics,
  configs,workflow_runs,agentic_trace_replay,agentic_trace_profile_chunks,
  server_logs,server_log_files,server_log_blocks,server_log_block_files,
  gpu_metric_series,gpu_metric_samples,gpu_metric_sample_blobs in share row exclusive mode"""
IDS = ",".join(sorted(SCOPE))


def check_fields(fields):
    require(fields.keys() == SCOPE.keys(), "point scope changed")
    for point, wanted in SCOPE.items():
        require(set(fields[point]) == wanted, "field scope changed at " + point)
        require(
            all(
                type(v) in (int, float) and math.isfinite(v)
                for v in fields[point].values()
            ),
            "invalid numeric value at " + point,
        )


def identity(q):
    from identity.db import verify

    return verify(q, local_ids={p: int(p) for p in SCOPE})


def build(q):
    evidence = identity(q)
    check_fields({p: item["fields"] for p, item in evidence.items()})
    entries = []
    for p in sorted(SCOPE):
        item = evidence[p]
        prior = json.loads((PRIOR / "replay/before" / f"{p}-repeat.json").read_text())[
            "stages"
        ]
        target = prior[0]["row"]["metrics"]
        old = prior[1]["row"]["metrics"]
        fields = item["fields"]
        require(
            {**old, **fields} == target
            and all(k not in old or v != old[k] for k, v in fields.items()),
            "recomputed delta disagrees with earlier complete measurements at " + p,
        )
        binding = {
            k: item[k]
            for k in (
                "local_id",
                "source_sha256",
                "profile_sha256",
                "server_metrics_sha256",
                "primary_log_sha256",
                "trace_replay_id",
                "server_log_id",
                "raw_artifact_id",
                "aggregate_artifact_id",
                "log_artifact_id",
                "timeline_sha256",
                "server_csv_sha256",
            )
        }
        require(
            int(item["local_id"]) == int(p)
            and item["source_sha256"] == prior[1]["row"]["agentx_source_sha256"],
            "identity mismatch at " + p,
        )
        raw = q(
            f"""select jsonb_build_object(
             'point_id',br.id, 'binding',{expr(binding)},
             'before_row_sha256',ixfix.digest(to_jsonb(br)),
             'after_row_sha256',ixfix.digest(jsonb_set(to_jsonb(br),'{{metrics}}',br.metrics||{expr(fields)})),
             'dependency_sha256',ixfix.attachment_hash(to_jsonb(br)),
             'fields',(select jsonb_agg(jsonb_build_object('field',key,
                 'before_present',br.metrics ? key,'before',br.metrics->key,
                 'after_present',true,'after',value) order by key collate "C")
                 from jsonb_each({expr(fields)}))
          ) from benchmark_results br where br.id={p}
          and br.benchmark_type='agentic_traces' and br.metrics={expr(old)}
          and br.agentx_source_sha256={lit(item['source_sha256'])}
          and br.trace_replay_id={int(item['trace_replay_id'])} and br.server_log_id={int(item['server_log_id'])}"""
        )
        require(bool(raw), "unexpected degraded row at " + p)
        entries.append(json.loads(raw))
    return dict(version=1, point_count=3, field_count=37, entries=entries)


def check_state(q, plan, state):
    states = json.loads(
        q(
            f"""select coalesce(jsonb_object_agg(br.id,jsonb_build_array(
               ixfix.digest(to_jsonb(br)),ixfix.attachment_hash(to_jsonb(br)))),'{{}}')
            from benchmark_results br where id in ({IDS})"""
        )
    )
    for entry in plan["entries"]:
        pid = str(entry["point_id"])
        got = states.get(pid)
        require(
            got is not None and got[0] == entry[state + "_row_sha256"],
            "row drift at " + pid,
        )
        require(got[1] == entry["dependency_sha256"], "dependency drift at " + pid)


def load(q):
    s = q("select jsonb_build_object('plan',approved,'state',state) from ixfix.batch")
    return json.loads(s) if s else None


def match(got, expected):
    # Check values, types, presence and order, not file indentation or object key order.
    require(text(got) == text(expected), "unapproved or stale plan")


def transition(q, cmd, proposed):
    require(cmd in {"apply", "rollback"}, "invalid command")
    q(LOCK)
    target = "after" if cmd == "apply" else "before"
    batch = load(q)
    if batch is None:
        require(cmd == "apply", "rollback without applied plan")
        plan = build(q)
        match(proposed, plan)
        q(f"insert into ixfix.batch values (true,{expr(plan)},'before')")
        state = "before"
    else:
        state = batch["state"]
        plan = batch["plan"]
        match(proposed, plan)
    check_state(q, plan, state)
    digest = q("select ixfix.digest(approved) from ixfix.batch")
    result = dict(
        command=cmd, state=target, plan_sha256=digest, changed_rows=0, changed_fields=0
    )
    if state == target:
        return dict(result, status="noop")
    ids = q(
        f"""with desired as (
      select (e->>'point_id')::bigint id, array_agg(f->>'field') keys,
             coalesce(jsonb_object_agg(f->>'field',f->'{target}')
                 filter (where (f->>'{target}_present')::bool),'{{}}') delta
      from ixfix.batch b, jsonb_array_elements(b.approved->'entries') e,
           jsonb_array_elements(e->'fields') f group by 1
    ), updated as (
      update benchmark_results br set metrics=(br.metrics-d.keys)||d.delta
      from desired d where br.id=d.id and br.id in ({IDS}) returning br.id
    ) select jsonb_agg(id order by id) from updated"""
    )
    require(
        ids and json.loads(ids) == [int(p) for p in sorted(SCOPE)],
        "unexpected updated IDs",
    )
    check_state(q, plan, target)
    q(
        f"""update ixfix.batch set state={lit(target)};
      insert into ixfix.events(n,operation,digest,changed_rows,changed_fields)
      select coalesce(max(n),0)+1,{lit(cmd)},{lit(digest)},3,37 from ixfix.events"""
    )
    result.update(changed_rows=3, changed_fields=37, status="changed")
    return result


def text(obj):
    return json.dumps(
        obj, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False
    )


def save(path, obj):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        f.write(text(obj) + "\n")
    os.replace(f.name, path)


def invoke(db, cmd):
    if cmd == "init":
        with db.tx() as q:
            q((HERE / "install.sql").read_text())
        return dict(status="initialized")
    path = Path(os.environ["OUTPUT"]) / "plan.json"
    if cmd == "dry-run":
        with db.tx(readonly=True) as q:
            batch = load(q)
            require(not batch or batch["state"] == "before", "already corrected")
            plan = build(q)
            if batch:
                match(plan, batch["plan"])
        save(path, plan)
        return plan
    if cmd == "journal":
        with db.tx(readonly=True) as q:
            return json.loads(
                q(
                    """select jsonb_build_object('state',(select state from ixfix.batch),
                'plan_sha256',(select ixfix.digest(approved) from ixfix.batch),
                'events',(select coalesce(jsonb_agg(to_jsonb(e) order by n),'[]') from ixfix.events e))"""
                )
            )
    plan = json.loads(path.read_text())
    if cmd == "controls":
        require(
            db.name == "derived_controls", "controls require a separate database copy"
        )
        from controls import run

        return run(db, plan)
    with db.tx() as q:
        return transition(q, cmd, plan)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "cmd", choices=["init", "dry-run", "apply", "rollback", "journal", "controls"]
    )
    print(text(invoke(DB(), parser.parse_args().cmd)))
