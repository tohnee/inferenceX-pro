"""Recompute the November 23 production profile fingerprints from archived raw ZIPs."""

import argparse
import gzip
import hashlib
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

from collect import HERE, TARGETS, save, sha

D = HERE / "evidence"
PREV = HERE.parents[1] / "agentx-history-correction"
SOURCE = HERE.parents[1] / "agentx-current-replay"


def read(p):
    path = Path(p)
    return json.loads(
        gzip.decompress(path.read_bytes())
        if path.suffix == ".gz"
        else path.read_bytes()
    )


def compare(out, actual, write):
    if write:
        save(out, actual)
    else:
        assert read(out) == actual, f"mismatch {out}"


def compressed(z, member):
    bun = os.environ.get("BUN_FOR_PRODUCTION", "bun")
    with z.open(member) as inp, tempfile.NamedTemporaryFile() as tmp:
        total = 0
        digest = hashlib.sha256()
        for chunk in iter(lambda: inp.read(1024 * 1024), b""):
            digest.update(chunk)
            tmp.write(chunk)
            total += len(chunk)
        tmp.flush()
        vals = json.loads(
            subprocess.check_output(
                [bun, "--no-install", str(HERE / "gzip-hash.ts"), tmp.name]
            )
        )
    return dict(
        member=member, member_bytes=total, member_sha256=digest.hexdigest(), **vals
    )


def show(full=False, write=False):
    source = read(SOURCE / "pipeline/provenance.json")
    evidence = read(D / "integrity.json")
    info = {str(b["local_id"]): b for b in read(PREV / "seed/expected.json")}
    assert evidence["run"]["id"] == 45241134760
    assert evidence["run"]["conclusion"] == "success"
    matching = {}
    server = {}
    for id in TARGETS:
        a = evidence["rows"][id]
        raw = D / (str(a["id"]) + ".zip")
        assert "sha256:" + sha(raw.read_bytes()) == a["digest"]
        with zipfile.ZipFile(raw) as z:
            saved = json.loads(z.read("agentx-integrity.json"))["rows"]
            [point] = [p for p in saved if p["id"] == id]
        assert a["point"] == point
        choices = []
        for c in source[id]["candidates"]:
            aid = c["raw"]["id"]
            path = SOURCE / c["raw"]["path"]
            assert sha(path.read_bytes()) == c["raw"]["sha256"]
            with zipfile.ZipFile(path) as z:
                f = "aiperf_artifacts/profile_export.jsonl"
                actual = compressed(z, f) if f in z.namelist() else {}
                number = len(z.read(f).splitlines()) if actual else None
                matches = actual.get("linux_gzip_md5") == point["profile_hash"]
                choices.append(
                    dict(
                        raw_id=aid,
                        aggregate_id=c["aggregate"]["id"],
                        attempt=c["producer_attempt"],
                        submission_valid=c["submission_valid"],
                        rows=number,
                        matches=matches,
                        **actual,
                    )
                )
                if matches:
                    assert aid == info[id]["profile_artifact_id"]
                    assert actual["member_sha256"] == info[id]["profile_member_sha256"]
                    assert number == point["timeline_requests"]
                    if full:
                        s = compressed(z, "aiperf_artifacts/server_metrics_export.json")
                        assert s["linux_gzip_md5"] == point["server_hash"], (
                            id,
                            s["linux_gzip_md5"],
                            point["server_hash"],
                        )
                        server[id] = dict(raw_id=aid, **s)
        [found] = [v for v in choices if v["matches"]]
        matching[id] = dict(
            candidates=choices,
            matched_artifact=found["raw_id"],
            integrity_artifact=a["id"],
            trace_id=point["trace_id"],
            timeline_rows=point["timeline_requests"],
        )
        print(
            id,
            "trace",
            point["trace_id"],
            "profile artifact",
            found["raw_id"],
            "requests",
            point["timeline_requests"],
            flush=True,
        )
    compare(D / "profile-matches.json", matching, write)
    if full:
        compare(D / "server-metrics.json", server, write)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--full", action="store_true")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    show(a.full, a.write)
