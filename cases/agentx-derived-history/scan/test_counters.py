"""Offline invariants for CSV screening and the historical latency reader."""

import gzip
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from model import CPU, GPU, totals


class Counters(unittest.TestCase):
    def test_host_counts_once_and_zero_is_measured(self):
        for device, host in [(0, 30), (50, 30), (20, 0)]:
            result = totals([
                {"Metric": "sglang:prompt_tokens", "total": 100},
                {"Metric": "sglang:cached_tokens", "cache_source": "device", "total": device},
                {"Metric": "sglang:cached_tokens", "cache_source": "host", "total": host},
            ])
            self.assertEqual(result["rates"], {GPU: device / 100, CPU: host / 100})

    def test_sglang_csv_requires_consistent_sources_when_screening(self):
        p = dict(Metric="sglang:prompt_tokens", Endpoint="a", total=100, start_ns=10, end_ns=11)
        h = dict(p, Metric="sglang:cached_tokens", cache_source="device", total=80)
        self.assertEqual(totals([p,h])["rates"], {GPU: 0.8})
        for change in [dict(Endpoint="b"), dict(start_ns=20,end_ns=21), dict(total=101)]:
            self.assertEqual(totals([p,dict(h, **change)])["rates"], {})
        self.assertEqual(totals([p,dict(h,Endpoint="b")], snapshot_v1=True)["rates"], {GPU: 0.8})
        self.assertEqual(totals([p,h,dict(p,Endpoint="b"),dict(h,Endpoint="b",total=101)])["rates"], {})

    def test_trt_misses_need_measured_sum_and_same_endpoint(self):
        hits = {"Metric": "trtllm_prompt_cached_tokens", "Endpoint": "a", "total": 10}
        for endpoint, value, expected in [
            ("a", "", {}), ("a", None, {}), ("a", -1, {}), ("b", 10, {}),
            ("a", 0, {GPU: 1}), ("a", 90, {GPU: 0.1}),
        ]:
            miss = {"Metric": "trtllm_prefill_batch_tokens", "Endpoint": endpoint, "sum": value}
            self.assertEqual(totals([hits, miss])["rates"], expected)

    def test_latency_units_and_missing_values(self):
        script = Path(__file__).resolve().parents[1] / "sources/measure.ts"
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "42.gz"
            with gzip.open(file, "wt") as stream:
                for latency in (10, {"value": 10}, {"unit": "MS", "value": 10},
                                {"unit": "us", "value": 10000}, {"unit": "µs", "value": 10000},
                                {"unit": "ns", "value": 10000000}, {"unit": "s", "value": 0.01},
                                {"unit": "unknown", "value": 10}, None):
                    row = {"metrics": {"full_response_inter_token_latency": latency}}
                    stream.write(json.dumps(row) + "\n")
            subprocess.run(["bun", "--no-install", script, tmp, file], check=True)
            result = json.loads((Path(tmp) / "42.json").read_text())
            self.assertEqual((result["samples"], result["unknownUnits"], result["missing"]), (8, 1, 1))
            self.assertAlmostEqual(result["stats"]["mean"], 0.01)
            self.assertEqual(result["stats"]["std"], 0)


if __name__ == "__main__":
    unittest.main()
