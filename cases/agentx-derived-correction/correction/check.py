"""Check saved evidence without starting PostgreSQL. The plan contains ASCII keys."""
from pathlib import Path
import argparse
import json
from decimal import Decimal
from hashlib import sha256
from session import require

CASE = Path(__file__).resolve().parent.parent


def jsonb_text(x):
    """Reproduce PostgreSQL jsonb::text for this plan's ASCII strings and numeric values."""
    if isinstance(x, dict):
        return (
            "{"
            + ", ".join(
                jsonb_text(k) + ": " + jsonb_text(x[k])
                for k in sorted(x, key=lambda k: (len(k.encode()), k.encode()))
            )
            + "}"
        )
    if isinstance(x, list):
        return "[" + ", ".join(map(jsonb_text, x)) + "]"
    if isinstance(x, Decimal):
        return format(x, "f")
    return json.dumps(x, ensure_ascii=False, allow_nan=False)


def digest(path):
    data = json.loads(path.read_bytes(), parse_float=Decimal)
    return sha256(jsonb_text(data).encode()).hexdigest()


def verify(out):
    result = json.loads((out / "controls.json").read_bytes())
    require(
        result["status"] == "passed" and result["all_benchmark_rows_restored"],
        "failed controls",
    )
    require(result["before_sha256"] != result["after_sha256"], "no observed changes")
    trials = {v["name"]: v for v in result["trials"]}
    require(
        len(trials) == len(result["trials"]) == result["trial_count"] == 15,
        "wrong trial count",
    )
    for name in (
        "nonlocal_endpoint",
        "rollback_without_apply",
        "tampered_initial_plan",
        "tampered_rollback_plan",
        "changed_source",
        "missing_trace",
        "wrong_log",
        "unrelated_field_drift",
        "idempotent_apply_after_drift",
        "linked_log_bytes_changed",
        "linked_profile_bytes_changed",
        "second_row_update_failure",
    ):
        require(trials[name]["status"] == "refused" and trials[name]["error"], name)
    conflict = trials["waiting_rollback_detects_committed_edit"]
    require(
        conflict["blocked_relation"] == "benchmark_results"
        and conflict["second"] == {"status": "refused", "error": "row drift at 445010"},
        "waiting rollback",
    )
    h = digest(out / "plan.json")
    for name in ("two_concurrent_applies", "two_concurrent_rollbacks"):
        row = trials[name]
        require(row["blocked_relation"] == "ixfix.batch", name)
        for who, status, n in (("first", "changed", 1), ("second", "noop", 0)):
            t = row[who]
            require(
                t["status"] == status
                and t["changed_rows"] == n * 3
                and t["changed_fields"] == n * 37
                and t["plan_sha256"] == h,
                name,
            )
    for j in (json.loads((out / "journal.json").read_bytes()), result["journal"]):
        require(
            j["state"] == "before" and j["plan_sha256"] == h, "journal digest/state"
        )
        require(
            j["events"]
            == [
                dict(n=n, operation=op, changed_rows=3, changed_fields=37, digest=h)
                for n, op in enumerate(["apply", "rollback"], 1)
            ],
            "journal events",
        )
    return h


if __name__ == "__main__":
    arg = argparse.ArgumentParser()
    arg.add_argument("directory", nargs="?", type=Path, default=CASE / "evidence")
    print(
        "15 controls and both journals match the dry-run plan",
        verify(arg.parse_args().directory),
    )
