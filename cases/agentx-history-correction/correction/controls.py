"""Fault injections happen in outer transactions that are never committed."""

import copy
import os
from unittest.mock import patch

from identity import require, verify_plan
from run import Lab, expr


def state(lab):
    return lab.tx(
        """select jsonb_build_object(
      'benchmark_rows_sha256',(select lab.digest(jsonb_agg(encode(sha256(record_send(x)),'hex') order by id)) from benchmark_results x),
      'plan_sha256',lab.digest(lab.current_plan()),'candidates',lab.digest(lab.snapshot()),
      'batch',(select lab.digest(to_jsonb(x)) from lab.correction_batch x),
      'events',(select lab.digest(jsonb_agg(to_jsonb(x) order by event)) from lab.correction_events x)
    );""",
        read=True,
    )


def run(lab, plan):
    lab.tx("select lab.assert_state('before');", read=True)
    before = state(lab)
    trials = []

    def rejected(name, func, error):
        try:
            func()
        except ValueError as x:
            msg = str(x).splitlines()[0].strip()
            require(error in msg, f"{name} failed for an unexpected reason: {msg}")
            trials.append(dict(name=name, status="refused", error=msg))
        else:
            raise ValueError(name + " not rejected")

    def trial(name, sql, error):
        rejected(name, lambda: lab.tx(sql, abort=True), error)

    q = expr(plan)
    apply = f"select lab.transition({q},'apply');"
    rollback = f"select lab.transition({q},'rollback');"
    invalid = "plan or dependencies drift"
    drift = "live row or GPU links drift"
    with patch.dict(os.environ, PGHOST="example.invalid"):
        rejected("non_lab_host", Lab, "arguments outside disposable lab")
    tampered = copy.deepcopy(plan)
    tampered["entries"][0]["original"]["binding"]["raw_artifact_id"] = 0
    rejected(
        "artifact_binding_changed", lambda: verify_plan(tampered), "bad raw artifact ID"
    )
    trial(
        "plan_tampered",
        f"select lab.transition({q} || '{{\"extra\":42}}'::jsonb,'apply');",
        invalid,
    )
    trial(
        "candidate_tampered",
        "update lab.candidates set binding=binding || '{\"x\":1}' where point_id=439301;"
        + apply,
        invalid,
    )
    trial(
        "current_metrics_changed",
        "update benchmark_results set metrics=metrics || '{\"extra\":42}' where id=439301;"
        + apply,
        drift,
    )
    trial(
        "original_missing",
        "delete from benchmark_results where id=439301;" + apply,
        drift,
    )
    trial(
        "original_trace_relinked",
        "update benchmark_results set trace_replay_id=null where id=445010;" + apply,
        drift,
    )
    trial(
        "replacement_trace_changed",
        """update agentic_trace_replay set request_count=request_count+1 where id=(
        select (row_data->>'trace_replay_id')::bigint from lab.candidates where point_id=445010 and role='replacement');"""
        + apply,
        invalid,
    )
    trial(
        "replacement_id_taken",
        """insert into benchmark_results select (jsonb_populate_record(null::benchmark_results,
       row_data || '{"conc":90001,"id":9445010}')).* from lab.candidates where point_id=445010 and role='original';"""
        + apply,
        "unexpected active ID",
    )
    trigger = """create function pg_temp.reject_insert() returns trigger language plpgsql as $$
       begin
         if exists(select 1 from benchmark_results b join lab.candidates c on (c.row_data->>'id')::bigint=b.id) then
           raise exception 'delete never reached'; end if;
         raise exception 'intentional fault after deleting active points'; end $$;
       create trigger lab_abort before insert on benchmark_results for each statement execute function pg_temp.reject_insert();"""
    trial("abort_after_delete", trigger + apply, "intentional fault")
    modify = "update benchmark_results set metrics=metrics || '{\"extra\":42}' where id=9445010;"
    trial("repeat_drift", apply + modify + apply, drift)
    trial("rollback_drift", apply + modify + rollback, drift)
    trial(
        "journal_drift",
        apply + "update lab.correction_batch set snapshot='[]';" + rollback,
        "journal mismatch",
    )
    trial(
        "withdrawn_slot_reused",
        apply
        + """insert into benchmark_results select (jsonb_populate_record(null::benchmark_results,
      row_data || '{"id":9999991}')).* from lab.candidates where point_id=439301 and role='original';"""
        + rollback,
        "target slot",
    )
    trial(
        "rollback_abort_after_delete", apply + trigger + rollback, "intentional fault"
    )
    after = state(lab)
    require(before == after, "negative trial mutated database")
    return dict(trials=trials, before=before, after=after, passed=len(trials))
