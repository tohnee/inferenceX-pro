"""Run only in the disposable, seeded lab created by lab.sh."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def call(cmd):
    return json.loads(
        subprocess.check_output([sys.executable, str(HERE / "run.py"), cmd])
    )


class LabTest(unittest.TestCase):
    def test_cycle(self):
        call("init")
        plan = call("dry-run")
        self.assertEqual(len(plan["entries"]), 7)
        self.assertEqual(
            [e["point_id"] for e in plan["entries"] if e["replacement"]],
            [439242, 440062, 445010],
        )
        self.assertEqual(call("apply")["changed"], 7)
        self.assertEqual(call("apply")["changed"], 0)
        self.assertEqual(call("rollback")["changed"], 7)
        self.assertEqual(call("rollback")["changed"], 0)
        self.assertEqual(call("dry-run"), plan)


if __name__ == "__main__":
    unittest.main()
