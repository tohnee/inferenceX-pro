"""Destructive negative controls operate only in the isolated derived_controls clone."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from copy import deepcopy
import os
import json
import time
from session import DB, require
from run import transition, load, check_state, invoke


def digest(q):
    return q(
        """select ixfix.digest(jsonb_agg(ixfix.digest(to_jsonb(b)) order by b.id))
           from benchmark_results b"""
    )


def compete(db, first, second):
    """Do not release transaction 1 until PostgreSQL confirms a *waiting* lock."""

    def call():
        try:
            with db.tx() as q:
                return second(q)
        except ValueError as exc:
            return {"status": "refused", "error": str(exc).splitlines()[0]}

    with ThreadPoolExecutor(max_workers=1) as pool:
        with db.tx() as q:
            a = first(q)
            future = pool.submit(call)
            stop = time.monotonic() + 10
            while True:
                waiting = q(
                    """select relation::regclass::text from pg_locks
                    where not granted and pg_backend_pid()=any(pg_blocking_pids(pid))
                    limit 1"""
                )
                if waiting:
                    break
                require(
                    time.monotonic() < stop and not future.done(),
                    "no waiting competitor observed",
                )
                time.sleep(0.02)
        b = future.result(timeout=40)
    return dict(blocked_relation=waiting, first=a, second=b)


def run(db, plan):
    require(db.name == "derived_controls", "controls require copy")
    with db.tx(True) as q:
        require(load(q) is None, "clone lab immediately after dry-run")
        check_state(q, plan, "before")
        before = digest(q)
    log = []

    def refuse(name, job, message):
        try:
            job()
        except ValueError as exc:
            require(message in str(exc), f"unexpected error from {name}: {exc}")
            log.append(
                dict(name=name, status="refused", error=str(exc).splitlines()[0])
            )
        else:
            raise ValueError(name + " unexpectedly accepted")

    def trial(name, message, sql=None, cmd="rollback", proposal=None):
        def job():
            with db.tx() as q:
                if sql:
                    q(sql)
                transition(q, cmd, plan if proposal is None else proposal)

        refuse(name, job, message)

    with patch.dict(os.environ, PGHOST="production.invalid"):
        refuse("nonlocal_endpoint", DB, "not a disposable database")
    trial("rollback_without_apply", "rollback without applied plan")
    # Test the initial comparison against an independently rebuilt plan. This
    # is also an atomicity check on creating the journal in the first apply.
    bad = deepcopy(plan)
    bad["entries"][0]["fields"][0]["after"] = 999.0
    trial(
        "tampered_initial_plan", "unapproved or stale plan", cmd="apply", proposal=bad
    )
    apply = lambda q: transition(q, "apply", plan)
    rollback = lambda q: transition(q, "rollback", plan)
    tandem = compete(db, apply, apply)
    require(
        tandem["first"]["status"] == "changed" and tandem["second"]["status"] == "noop",
        "duplicate apply",
    )
    log.append(dict(name="two_concurrent_applies", **tandem))
    with db.tx(True) as q:
        after = digest(q)
        require(after != before, "no correction observed")
    trial("tampered_rollback_plan", "unapproved or stale plan", proposal=bad)
    for name, set_, cmd in [
        ("changed_source", "agentx_source_sha256=repeat('a',64)", "rollback"),
        ("missing_trace", "trace_replay_id=null", "rollback"),
        (
            "wrong_log",
            "server_log_id=(select server_log_id from benchmark_results where id=445010)",
            "rollback",
        ),
        (
            "unrelated_field_drift",
            "metrics=metrics||'{\"not_in_plan\":4}'::jsonb",
            "rollback",
        ),
        (
            "idempotent_apply_after_drift",
            "metrics=metrics-'server_gpu_cache_hit_rate'",
            "apply",
        ),
    ]:
        trial(
            name,
            "row drift",
            f"update benchmark_results set {set_} where id=439242",
            cmd,
        )
    trial(
        "linked_log_bytes_changed",
        "dependency drift",
        """update server_logs set server_log=server_log||'x'
             where id=(select server_log_id from benchmark_results where id=445010)""",
    )
    trial(
        "linked_profile_bytes_changed",
        "dependency drift",
        """update agentic_trace_replay set profile_export_jsonl_gz=decode('deadbeef','hex')
             where id=(select trace_replay_id from benchmark_results where id=440062)""",
    )
    trial(
        "second_row_update_failure",
        "probe failed on second row",
        """create temp sequence failure_at;
             create function pg_temp.fail_at_two() returns trigger language plpgsql as $$
             begin if nextval('pg_temp.failure_at')=2 then raise exception 'probe failed on second row';
             end if; return new;end $$;
             create trigger reject_second before update on benchmark_results
             for each row execute function pg_temp.fail_at_two()""",
    )
    # A separate application transaction wins the lock first and commits its
    # edit. The waiting rollback must see it after the lock is granted.
    race = compete(
        db,
        lambda q: q(
            """update benchmark_results
          set metrics=metrics||'{"_external_probe":1}'::jsonb where id=445010 returning 'external edit'"""
        ),
        rollback,
    )
    require(
        race["second"] == {"status": "refused", "error": "row drift at 445010"},
        "overwrote external edit",
    )
    with db.tx() as q:
        require(
            q(
                """select metrics->>'_external_probe' from benchmark_results where id=445010"""
            )
            == "1",
            "external edit not preserved",
        )
        q(
            "update benchmark_results set metrics=metrics-'_external_probe' where id=445010"
        )
        check_state(q, plan, "after")
        require(digest(q) == after, "failed operations changed benchmark rows")
        require(
            q("select string_agg(operation,',' order by n) from ixfix.events")
            == "apply",
            "unexpected audit",
        )
    log.append(dict(name="waiting_rollback_detects_committed_edit", **race))
    tandem = compete(db, rollback, rollback)
    require(
        tandem["first"]["status"] == "changed" and tandem["second"]["status"] == "noop",
        "duplicate rollback",
    )
    log.append(dict(name="two_concurrent_rollbacks", **tandem))
    with db.tx(True) as q:
        check_state(q, plan, "before")
        require(before == digest(q), "benchmark table not restored")
        require(
            q("select string_agg(operation,',' order by n) from ixfix.events")
            == "apply,rollback",
            "unexpected audit",
        )
    return dict(
        status="passed",
        trial_count=len(log),
        trials=log,
        all_benchmark_rows_restored=True,
        before_sha256=before,
        after_sha256=after,
        journal=invoke(db, "journal"),
    )
