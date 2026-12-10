"""Generate a conservative run-level download plan for all visible raw artifacts.

python3 matching/plan.py --source gcs (or github, or both).
Stdout is one numeric artifact id per line. See --help for JSONL output.
"""
import argparse
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = re.compile(
    r"https?://github\.com/([^/]+/[^/]+)/actions/runs/(\d+)(?:/attempts/(\d+))?/?(?:[?#].*)?$",
    re.I,
)


def ident(row):
    m = URL.match(row.get("run_url") or "")
    if not m:
        return None, None, None
    return m[1].lower(), int(m[2]), int(m[3]) if m[3] else None


def rows(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rb") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def population(filename=ROOT / "population/points.jsonl"):
    p = list(rows(filename))
    if len({r["id"] for r in p}) != len(p):
        raise ValueError("Duplicate point id")
    return p


def inventory(source="both", root=ROOT):
    if source in ("both", "gcs") and (p := root / "backup/artifacts.jsonl.gz").exists():
        yield from rows(p)
    if source in ("both", "github"):
        for path in sorted((root / "acquisition/runs").glob("*.json.gz")):
            run = int(path.name.split(".")[0])
            for a in json.loads(gzip.decompress(path.read_bytes())):
                if not a["name"].startswith(
                    ("agentic_", "bmk_agentic_", "multinode_server_logs_")
                ):
                    continue
                yield dict(
                    run_id=run,
                    artifact_id=int(a["id"]),
                    artifact_name=a["name"],
                    size=a["size_in_bytes"],
                    source="github",
                    url=a["archive_download_url"],
                    expired=a.get("expired"),
                    digest=a.get("digest"),
                    created_at=a.get("created_at"),
                )


def candidate_sets(points):
    per_run = defaultdict(list)
    for p in points:
        rid = ident(p)[1]
        if rid is not None:
            per_run[rid].append(p)
    return per_run


def plan(points, artifacts, conc=False):
    per_run = candidate_sets(points)
    for a in artifacts:
        rid = int(a["run_id"])
        name = a["artifact_name"]
        if not name.startswith("agentic_") or a.get("expired") or rid not in per_run:
            continue
        if conc and not any(p.get("is_multinode") for p in per_run[rid]):
            ns = set(map(int, re.findall(r"(?:(?<=_)|^)conc(\d+)(?=_|$)", name)))
            if ns and not ns.intersection(p["conc"] for p in per_run[rid]):
                continue
        yield a


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", choices=["github", "gcs", "both"], default="both")
    ap.add_argument(
        "--conc",
        action="store_true",
        help="Optional first pass narrows single-node names with explicit conc, omit for exhaustive role scan",
    )
    ap.add_argument(
        "--jsonl",
        action="store_true",
        help="Retain artifact metadata instead of outputting ids only",
    )
    args = ap.parse_args()
    seen = set()
    points = population()
    for art in plan(points, inventory(args.source), args.conc):
        key = art["artifact_id"]
        if key in seen:
            continue
        seen.add(key)
        print(json.dumps(art, separators=(",", ":")) if args.jsonl else key)
