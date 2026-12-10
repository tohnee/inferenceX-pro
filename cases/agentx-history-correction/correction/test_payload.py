"""Check real ZIP-backed payload validation before preparing an approval file."""

import base64
import gzip
import json
import unittest
import zipfile

from identity import OLD, verify_payload

HERE = OLD.parent / "agentx-history-correction"
E = next(
    e
    for e in json.loads((HERE / "seed/expected.json").read_text())
    if e["point_id"] == 445010 and e["role"] == "original"
)


class PayloadTest(unittest.TestCase):
    def sample(self):
        with zipfile.ZipFile(HERE / E["profile_zip_path"]) as archive:
            raw = archive.read(E["profile_member"])
        return {
            "binding": E,
            "profile": base64.b64encode(gzip.compress(raw)).decode(),
            "timeline_sha256": E["timeline_sha256"],
            "metrics": {},
        }

    def test_rejects_wrong_metric_payload(self):
        with self.assertRaisesRegex(ValueError, "metrics"):
            verify_payload(self.sample(), E)

    def test_rejects_wrong_profile_payload(self):
        data = self.sample()
        data["profile"] = base64.b64encode(gzip.compress(b"{}")).decode()
        with self.assertRaisesRegex(ValueError, "profile"):
            verify_payload(data, E)


if __name__ == "__main__":
    unittest.main()
