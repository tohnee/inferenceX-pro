"""Negative and boundary checks on the point-to-artifact join."""
from copy import deepcopy
from unittest import TestCase

from match import FIELDS, compact, equal, member_conc, record, reported
from plan import ident


def pair(metadata=None):
    p = {
        "id": "100",
        "github_run_id": 10000000000,
        "workflow_run_id": "90001",
        "source_repo": "SemiAnalysisAI/InferenceX",
        "conc": 4,
        "metrics": {"total_requests_completed": 10},
    }
    s = {
        "request_count": {"avg": 10},
        "metadata": metadata if metadata is not None else {"submission_valid": True},
    }
    for i, (tag, key, metric, divisor) in enumerate(FIELDS, 1):
        v = 1.23456789 * i
        p["metrics"][metric] = round(v, 5)
        s.setdefault(tag, {})[key] = v * divisor
    row = {
        "run_id": 10000000000,
        "artifact_id": 9000000000,
        "artifact_name": "agentic_config_conc4_a1_pool",
        "source": "gcs",
        "member": "aiperf_artifacts/profile_export_aiperf.json",
        "member_sha256": "a" * 64,
        "summary": s,
        "status": "ok",
    }
    return p, compact(row, "fixture")


def check(p, available, proof=None):
    return record(
        p, available, available, {a["artifact_id"]: {"ok"} for a in available}, proof
    )


class TestJoin(TestCase):
    def test_state_exact_bool(self):
        self.assertEqual(reported({}), "field_missing")
        self.assertEqual(reported({"submission_valid": True}), "true")
        self.assertEqual(reported({"submission_valid": False}), "false")
        for x in [0, 1, "False", None]:
            with self.assertRaises(ValueError):
                reported({"submission_valid": x})

    def test_missing_member_and_missing_field_different(self):
        p, a = pair({})
        self.assertEqual(check(p, [a])["category"], "field_missing")
        missing = record(p, [], [a], {a["artifact_id"]: {"member_missing"}})
        self.assertEqual(
            (missing["category"], missing["reason"]),
            ("artifact_unavailable", "summary_member_missing"),
        )

    def test_reload_repeated_raw_sha(self):
        p, a = pair()
        b = deepcopy(a)
        b["source"] = "github"
        out = check(p, [a, b])
        self.assertEqual(out["category"], "true")
        self.assertEqual(out["metric_matches"], 18)
        self.assertEqual(out["same_bytes_locations"], 2)

    def test_newer_retry_not_automatically_used(self):
        p, a = pair()
        b = deepcopy(a)
        b.update(
            member_sha256="b" * 64,
            artifact_id=9000000001,
            artifact_name="agentic_config_conc4_a2_pool",
            metadata={"submission_valid": False},
        )
        b["values"][0] += 0.0001
        out = check(p, [b, a])
        self.assertEqual(
            (out["category"], out["artifact_id"]), ("true", a["artifact_id"])
        )
        self.assertEqual(out["second_best_matches"], 17)

    def test_tied_measurements_ambiguous(self):
        p, a = pair()
        b = deepcopy(a)
        b.update(member_sha256="b" * 64, metadata={"submission_valid": False})
        self.assertEqual(check(p, [a, b])["reason"], "ambiguous_multiple_summaries")

    def test_request_count_conflict(self):
        p, a = pair()
        a["count"] = 11
        self.assertEqual(check(p, [a])["reason"], "count_conflict")

    def test_multi_conc_uses_member_conc(self):
        p, a = pair()
        a["artifact_name"] = "agentic_model_conc2x4_pool"
        a["member"] = "conc_2/" + a["member"]
        self.assertEqual(member_conc(a), 2)
        self.assertEqual(check(p, [a])["reason"], "conc_conflict")

    def test_not_accept_name_only_or_one_field_off(self):
        p, a = pair()
        a["values"][-1] += 0.001
        self.assertEqual(check(p, [a])["category"], "artifact_unavailable")
        a["values"] = [None] * 18
        self.assertEqual(check(p, [a])["category"], "artifact_unavailable")

    def test_sparse_requires_verified_sibling(self):
        p, a = pair({"submission_valid": False})
        a["values"][8:] = [None] * 10
        self.assertEqual(check(p, [a])["category"], "artifact_unavailable")

    def test_round5_margin(self):
        self.assertTrue(equal(0.1, 0.10000499))
        self.assertFalse(equal(0.1, 0.1000051))
        self.assertFalse(equal(None, 0))

    def test_extract_run_not_internal_id_or_curve(self):
        row = {
            "workflow_run_id": "7",
            "curve_workflow_run_id": "8",
            "run_url": "https://github.com/SemiAnalysisAI/InferenceX/actions/runs/10000000000/attempts/3",
        }
        self.assertEqual(ident(row), ("semianalysisai/inferencex", 10000000000, 3))

    def test_false_confirmation_required(self):
        p, a = pair({"submission_valid": False})
        with self.assertRaises(ValueError):
            check(p, [a])
