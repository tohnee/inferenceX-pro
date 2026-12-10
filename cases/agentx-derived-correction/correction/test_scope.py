import unittest
import copy
import csv
import json
from pathlib import Path
from run import check_fields


class Scope(unittest.TestCase):
    def setUp(self):
        path = (
            Path(__file__).resolve().parents[2]
            / "agentx-ingest-idempotence/oracle/drift.csv"
        )
        self.accepted = {}
        with path.open() as f:
            for row in csv.DictReader(f):
                self.accepted.setdefault(row["point"], {})[row["field"]] = json.loads(
                    row["expected"]
                )

    def test_scope(self):
        check_fields(self.accepted)

    def test_reject_scope(self):
        for x in ("point", "unexpected", "missing", "type", "nonfinite"):
            with self.subTest(x=x):
                f = copy.deepcopy(self.accepted)
                if x == "point":
                    f["12"] = f.pop("440062")
                elif x == "unexpected":
                    f["445010"]["tput_per_gpu"] = 100
                elif x == "missing":
                    del f["439242"]["p99.9_itl"]
                else:
                    f["440062"]["server_gpu_cache_hit_rate"] = (
                        True if x == "type" else float("nan")
                    )
                with self.assertRaises(ValueError):
                    check_fields(f)


if __name__ == "__main__":
    unittest.main()
