"""Only operates on a guarded disposable history_lab instance made by lab.sh."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from identity import require, verify_payload, verify_plan

HERE = Path(__file__).resolve().parent


def literal(s):
    return "'" + str(s).replace("'", "''") + "'"


def expr(obj):
    return literal(json.dumps(obj, ensure_ascii=True, allow_nan=False)) + "::jsonb"


def text(obj):
    return json.dumps(
        obj, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False
    )


def write(path, obj):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        f.write(text(obj) + "\n")
    os.replace(f.name, path)


class Lab:
    def __init__(self):
        env = os.environ
        work = Path(env["WORK"])
        require(
            work.parent == Path("/tmp")
            and re.fullmatch(r"ixhist\.[a-zA-Z0-9]{8}", work.name)
            and not work.is_symlink(),
            "bad WORK",
        )
        require(
            env["PGHOST"] == str(work)
            and env["PGUSER"] == "replay"
            and env["PGDATABASE"] == "history_lab",
            "arguments outside disposable lab",
        )
        port = int(env["PGPORT"])
        require(
            1024 <= port <= 65535 and (work / f".s.PGSQL.{port}").is_socket(),
            "missing local socket",
        )
        tokenfile = work / "run-token"
        require(
            not tokenfile.is_symlink() and not (work / "pg").is_symlink(),
            "bad cluster paths",
        )
        self.token = tokenfile.read_text()
        require(re.fullmatch("[0-9a-f]{48}", self.token), "bad guard")
        self.out = Path(env["OUTPUT"])
        require(
            self.out.is_dir() and self.out.resolve().is_relative_to(work.resolve()),
            "bad output path",
        )
        self.path = self.out / "plan.json"
        self.cmd = [
            "psql",
            "-XqAtw",
            "-h",
            str(work),
            "-p",
            str(port),
            "-U",
            "replay",
            "-d",
            "history_lab",
            "-v",
            "ON_ERROR_STOP=1",
        ]
        dirs = ",".join(map(literal, [work / "pg", (work / "pg").resolve()]))
        self.guard = f"""
          set local lab.instance_token={literal(self.token)};
          set local timezone='UTC';
          set local standard_conforming_strings=on;
          set local search_path=pg_catalog,public;
          set local lock_timeout='5s';
          set local statement_timeout='90s';
          do $$ begin
            if current_database() <> 'history_lab' or current_user <> 'replay'
               or inet_server_addr() is not null or current_setting('port')::int <> {port}
               or current_setting('data_directory') not in ({dirs})
               or (select token from lab.guard) is distinct from {literal(self.token)}
            then raise exception 'refusing non-lab connection'; end if;
          end $$;
        """

    def tx(self, sql, read=False, abort=False):
        pre = "begin isolation level repeatable read read only;" if read else "begin;"
        db = subprocess.run(
            self.cmd,
            input=pre
            + self.guard
            + "\n"
            + sql
            + "\n"
            + ("rollback;" if abort else "commit;"),
            text=True,
            capture_output=True,
            env={"PATH": os.environ["PATH"], "LC_ALL": "C", "PGCLIENTENCODING": "UTF8"},
        )
        if db.returncode:
            raise ValueError(db.stderr[:1000].replace(self.token, "[guard]"))
        lines = db.stdout.strip().splitlines()
        if not lines:
            return None
        return json.loads(lines[-1])

    def approved(self):
        require(not self.path.is_symlink(), "bad plan path")
        plan = json.loads(self.path.read_text())
        require(plan["candidate_count"] == 10, "expected ten candidates")
        verify_plan(plan)
        return plan

    def preview(self):
        snapshot = self.tx(
            """select lab.assert_state('before');
          select jsonb_build_object('plan',lab.current_plan(),'checks',(
            select jsonb_agg(jsonb_build_object('binding',c.binding,'metrics',c.row_data->'metrics',
              'profile',encode(t.profile_export_jsonl_gz,'base64'),
              'timeline_sha256',encode(sha256(t.request_timeline_gz),'hex')))
            from lab.candidates c join agentic_trace_replay t on t.id=(c.row_data->>'trace_replay_id')::bigint));""",
            read=True,
        )
        plan = snapshot["plan"]
        expected = json.loads((HERE.parent / "seed" / "expected.json").read_text())
        pinned = {(x["point_id"], x["role"]): x for x in expected}
        for sample in snapshot["checks"]:
            binding = sample["binding"]
            verify_payload(sample, pinned.pop((binding["point_id"], binding["role"])))
        require(not pinned, "missing trace payload")
        require(plan["candidate_count"] == 10, "expected ten candidates")
        verify_plan(plan)
        write(self.path, plan)
        return plan

    def invoke(self, cmd):
        if cmd == "init":
            self.tx((HERE / "install.sql").read_text())
            return {"status": "initialized"}
        if cmd == "dry-run":
            return self.preview()
        plan = self.approved()
        if cmd == "controls":
            import controls

            return controls.run(self, plan)
        if cmd == "journal":
            return self.tx(
                "select jsonb_build_object('plan_sha256',lab.digest(plan),'state',state,'events',(select jsonb_agg(to_jsonb(e) order by event) from lab.correction_events e),'mapping',plan->'entries') from lab.correction_batch;",
                read=True,
            )
        return self.tx(f"select lab.transition({expr(plan)},{literal(cmd)});")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "command",
        choices=("init", "dry-run", "apply", "rollback", "controls", "journal"),
    )
    try:
        print(text(Lab().invoke(p.parse_args().command)))
    except (KeyError, ValueError, OSError, TypeError) as ex:
        sys.exit(str(ex))
