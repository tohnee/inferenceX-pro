"""Shared pinned input helpers for the AgentX replay."""
import base64
import gzip
import hashlib
import json
import os
import subprocess
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = HERE.parents[1] / "agentx-validity-history"
SIBLINGS = OLD / "matching/siblings"
IX = "86b4838bee9107d22b839914aee3bf01a3b823d7"
HARNESS = "18015a2d77a6077bee9750c6929a889d52c7df54"
CASES = json.loads((SIBLINGS / "manifest.json").read_bytes())
IDS = {c["raw"]["artifact_id"] for c in CASES}
with gzip.open(OLD / "backup/artifacts.jsonl.gz") as f:
    INVENTORY = {
        x["artifact_id"]: x for x in map(json.loads, f) if x["artifact_id"] in IDS
    }
JOBS = {
    p: j
    for run in json.loads((OLD / "audit/trace.json").read_bytes())
    for p, j in run["points"].items()
}
BASE = "aiperf_artifacts/"
SUMMARY = BASE + "profile_export_aiperf.json"
LOG = BASE + "profile_export.jsonl"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def save(path, obj):
    path.write_text(dump(obj), encoding="utf8")


def check_repo(repo, commit):
    d = Path(os.getenv(repo.upper().replace("-", "_") + "_REPO", ROOT / repo)).resolve()
    active = subprocess.check_output(
        ["git", "-C", str(d), "rev-parse", "HEAD"], text=True
    ).strip()
    if active != commit:
        raise ValueError(
            f"{repo}: expected {commit}, got {active}. Use a detached worktree."
        )
    subprocess.run(["git", "-C", str(d), "diff", "--quiet", "HEAD"], check=True)
    return d


def archive(case):
    p = case["id"]
    id = case["raw"]["artifact_id"]
    return (
        OLD / "publication" / p if p in {"439242", "445010"} else HERE / "archives"
    ) / f"{id}.zip"


def check_archive(case, path):
    x = INVENTORY[case["raw"]["artifact_id"]]
    b = path.read_bytes()
    assert len(b) == x["size"]
    assert base64.b64encode(hashlib.md5(b).digest()).decode() == x["md5Hash"]
    with ZipFile(path) as z:
        j = z.read(SUMMARY)
        l = z.read(LOG)
        assert j == (SIBLINGS / case["raw"]["file"]).read_bytes()
        assert sha(j) == case["raw"]["member_sha256"]
        old = OLD / "audit/requests" / (case["id"] + ".jsonl.gz")
        if old.exists():
            assert l == gzip.decompress(old.read_bytes())
    return dict(
        zip_sha256=sha(b),
        zip_md5_base64=x["md5Hash"],
        url=case["raw"]["url"],
        generation=x["generation"],
        size=len(b),
        summary_sha256=sha(j),
        requests_sha256=sha(l),
    )


def historical(c):
    with ZipFile(SIBLINGS / (str(c["sibling"]["artifact_id"]) + ".zip")) as z:
        b = z.read(c["sibling"]["member"])
        assert sha(b) == c["sibling"]["member_sha256"]
    return json.loads(b)
