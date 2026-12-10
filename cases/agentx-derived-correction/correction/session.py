"""Unix-socket only, one psql session per transaction, standard library."""
from contextlib import contextmanager
import os, re, json, secrets, tempfile, subprocess
from pathlib import Path


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def lit(v):
    return "'" + str(v).replace("'", "''") + "'"


def expr(v):
    return lit(json.dumps(v, allow_nan=False, sort_keys=True)) + "::jsonb"


class DB:
    def __init__(self):
        w = Path(os.environ["WORK"])
        require(
            w.parent == Path("/tmp")
            and re.fullmatch(r"ixderived\.[A-Za-z0-9]{8}", w.name)
            and not w.is_symlink()
            and not (w / "pg").is_symlink(),
            "not a disposable WORK",
        )
        name = self.name = os.environ["PGDATABASE"]
        require(
            name in ("derived_lab", "derived_controls")
            and os.environ["PGUSER"] == "replay"
            and os.environ["PGHOST"] == str(w),
            "not a disposable database",
        )
        port = int(os.environ["PGPORT"])
        require(
            1024 <= port <= 65535 and (w / f".s.PGSQL.{port}").is_socket(),
            "not a local socket",
        )
        self.args = [
            "psql",
            "-XAtqw",
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            str(w),
            "-U",
            "replay",
            "-p",
            str(port),
            "-d",
            name,
        ]
        pg = w / "pg"
        self.guard = f"""set local timezone='UTC';set local standard_conforming_strings=on;
            set local search_path=pg_catalog,public;
            set local lock_timeout='15s'; set local statement_timeout='120s';
            select current_database()={lit(name)} and current_user='replay'
                and inet_server_addr() is null and current_setting('port')::int={port}
                and current_setting('data_directory') in ({lit(pg)},{lit(pg.resolve())})"""

    @contextmanager
    def tx(self, readonly=False):
        marker = ("end" + secrets.token_hex(20) + "\n").encode()
        with tempfile.TemporaryFile() as err:
            p = subprocess.Popen(
                self.args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=err,
                env={
                    "PATH": os.environ["PATH"],
                    "LC_ALL": "C",
                    "PGCLIENTENCODING": "UTF8",
                },
            )

            def q(sql):
                p.stdin.write(
                    sql.rstrip().rstrip(";").encode() + b";\n\\echo " + marker
                )
                p.stdin.flush()
                parts = []
                while True:
                    line = p.stdout.readline()
                    if line == marker:
                        return b"".join(parts).decode().rstrip("\n")
                    if not line:
                        p.wait()
                        err.seek(0)
                        raise ValueError(
                            err.read(700).decode(errors="replace").strip()
                            or "psql exited"
                        )
                    parts.append(line)

            try:
                q(
                    "begin isolation level repeatable read read only"
                    if readonly
                    else "begin"
                )
                require(q(self.guard) == "t", "connection outside disposable cluster")
                yield q
                q("commit")
            finally:
                # If an exception escaped, the still-open transaction aborts at EOF.
                p.stdin.close()
                p.stdout.close()
                p.wait(timeout=10)
