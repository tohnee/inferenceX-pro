"""Negative tests use real archive identities from the previous audit."""

import json
import unittest
from pathlib import Path

from identity import verify_candidate

OLD = Path(__file__).resolve().parents[2] / "agentx-current-replay"
POINT = json.loads((OLD / "pipeline/provenance.json").read_text())["445010"]


def entry():
    c = next(c for c in POINT["candidates"] if c["raw"]["id"] == 11868038479)
    b = dict(
        source_run_id=38451594384,
        submission_valid=False,
        submission_invalid_reasons=["run_cancelled"],
    )
    for tag, k in [("raw", "raw"), ("bmk", "aggregate")]:
        b[tag + "_artifact_id"] = c[k]["id"]
        b[tag + "_zip_sha256"] = c[k]["sha256"]
        b[tag + "_member_sha256"] = c[k]["member_sha256"]
    return dict(
        id=445010,
        github_run_id=38451594384,
        run_attempt=3,
        binding=b,
        completed=1,
        tput=0,
        median_ttft=0.86684,
        slot={"conc": 24, "recipe_fingerprint": POINT["slot"]["recipe_fingerprint"]},
    )


class TestIdentity(unittest.TestCase):
    def test_true_archive_binding(self):
        verify_candidate(445010, "original", entry())

    def test_same_slot_different_attempt(self):
        e = entry()
        e["binding"]["raw_artifact_id"] = 11874120780
        with self.assertRaises(ValueError):
            verify_candidate(445010, "original", e)

    def test_invalid_flag_numeric(self):
        e = entry()
        e["binding"]["submission_valid"] = 0
        with self.assertRaises(ValueError):
            verify_candidate(445010, "original", e)

    def test_member_drift(self):
        e = entry()
        e["binding"]["bmk_member_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            verify_candidate(445010, "original", e)

    def test_request_count_drift(self):
        e = entry()
        e["completed"] = 2543
        with self.assertRaises(ValueError):
            verify_candidate(445010, "original", e)

    def test_cannot_invent_replacement(self):
        with self.assertRaises(ValueError):
            verify_candidate(439301, "replacement", entry())


if __name__ == "__main__":
    unittest.main()
