import unittest

from test_flow import call


class ControlTests(unittest.TestCase):
    def test_preserves_seed_when_every_negative_trial_is_refused(self):
        result = call("controls")
        cases = {r["name"]: r["status"] for r in result["trials"]}
        for name in (
            "plan_tampered",
            "current_metrics_changed",
            "replacement_trace_changed",
            "abort_after_delete",
            "repeat_drift",
            "rollback_drift",
            "withdrawn_slot_reused",
        ):
            self.assertEqual(cases.get(name), "refused", name)
        self.assertEqual(result["before"], result["after"])


if __name__ == "__main__":
    unittest.main()
