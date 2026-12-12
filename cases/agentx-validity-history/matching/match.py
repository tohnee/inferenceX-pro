"""Join published point ids to public AgentX summaries using the source run and measured statistics.

Run offline from any directory. See ../matching.md for definitions.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import tempfile
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from plan import ROOT, ident, inventory, population, rows

PRIMARY = [ROOT / x / "summaries.jsonl.gz" for x in ["backup", "acquisition"]]
DEFAULT_OUT = ROOT / "matching" / "recomputed"
MAP = [
    ("time_to_first_token", "ttft", 1000),
    ("request_latency", "e2el", 1000),
    ("input_sequence_length", "input_tokens", 1),
    ("output_sequence_length", "output_tokens_actual", 1),
]
STATS = [
    ("avg", "mean"),
    ("p50", "median"),
    ("p75", "p75"),
    ("p90", "p90"),
    ("p95", "p95"),
]
FIELDS = [
    (tag, st, f"{stat}_{key}", divisor)
    for tag, key, divisor in MAP
    for st, stat in STATS
    if not (divisor == 1000 and st == "avg")
]
CATEGORIES = ["true", "false", "field_missing", "artifact_unavailable"]


def load_runs(points):
    f = ROOT / "population/runs.jsonl"
    lookup = {str(r["workflow_run_id"]): r for r in rows(f)} if f.exists() else {}
    for p in points:
        repo, rid, attempt = ident(p)
        run = lookup.get(str(p["workflow_run_id"]), {})
        if rid and run.get("github_run_id") and int(run["github_run_id"]) != rid:
            raise ValueError(f'conflicting run ids for point {p["id"]}')
        p.update(
            source_repo=run.get("source_repo") or repo,
            github_run_id=rid or run.get("github_run_id"),
            run_attempt=attempt or run.get("run_attempt"),
        )


def compact(row, src):
    a = row.copy()
    s = a.pop("summary", {}) or {}
    a["run_id"] = int(a["run_id"])
    a["source_file"] = src
    a["artifact_id"] = int(a["artifact_id"])
    vals = []
    for tag, st, key, divisor in FIELDS:
        metric = s.get(tag) or {}
        value = metric.get(st)
        if divisor == 1000 and metric.get("unit", "ms") != "ms":
            raise ValueError(f'Unexpected unit in {tag} for {a["artifact_id"]}')
        vals.append(float(value) / divisor if value is not None else None)
    a["values"] = vals
    a["metadata"] = s.get("metadata") or {}
    a["version"] = s.get("aiperf_version")
    a["benchmark_id"] = s.get("benchmark_id")
    a["count"] = (s.get("request_count") or {}).get("avg")
    a["count_error"] = (s.get("error_request_count") or {}).get("avg")
    a["start"] = s.get("start_time")
    a["end"] = s.get("end_time")
    a["was_cancelled"] = s.get("was_cancelled")
    assert a["status"] != "ok" or (s and a.get("member") and a.get("member_sha256"))
    return a


def read_summaries(files):
    avail = defaultdict(list)
    statuses = defaultdict(set)
    for path in files:
        if not path.is_file():
            raise FileNotFoundError(path)
        nonempty = False
        src = (
            path.relative_to(ROOT).as_posix()
            if path.is_relative_to(ROOT)
            else path.name
        )
        for row in rows(path):
            nonempty = True
            key = int(row["artifact_id"])
            statuses[key].add(row["status"])
            if row["status"] == "ok":
                a = compact(row, src)
                avail[a["run_id"]].append(a)
        if not nonempty:
            raise ValueError(f"Empty summary input: {path}")
    return avail, statuses


def equal(a, b):
    # Inputs may have been serialized unrounded. Allow half of the least-significant
    # printed digit in the usual 5-decimal producer, plus 1 ns of numeric slack for
    # binary/decimal boundary discrepancies; we compare across 18 fields.
    return a is not None and b is not None and abs(a - b) <= 0.000005001


def score(point, candidate):
    p = point["metrics"]
    counts = [0, 0, 0, 0]
    matches = [0, 0, 0, 0]
    for (tag, st, key, div), x in zip(FIELDS, candidate["values"]):
        y = p.get(key)
        j = (
            0
            if key.endswith("ttft")
            else 1
            if key.endswith("e2el")
            else 2
            if key.endswith("input_tokens")
            else 3
        )
        if x is not None and y is not None:
            counts[j] += 1
            matches[j] += equal(x, y)
    return sum(matches), sum(counts), matches, counts


def reported(metadata):
    if "submission_valid" not in metadata:
        return "field_missing"
    v = metadata["submission_valid"]
    if type(v) is not bool:
        raise ValueError(f"non-boolean submission_valid: {v!r}")
    return "true" if v else "false"


def member_conc(a):
    if m := re.search(r"(?:^|/)conc_(\d+)(?:/|$)", a["member"]):
        return int(m[1])
    nums = set(map(int, re.findall(r"(?:^|_)conc(\d+)(?=_|$)", a["artifact_name"])))
    return next(iter(nums)) if len(nums) == 1 else None


def record(p, avail, artifacts, statuses, proofs=None):
    out = {
        k: p.get(k)
        for k in (
            "id",
            "date",
            "workflow_run_id",
            "run_url",
            "source_repo",
            "github_run_id",
            "run_attempt",
            "model",
            "hardware",
            "framework",
            "precision",
            "spec_method",
            "disagg",
            "offload_mode",
            "conc",
            "recipe_fingerprint",
        )
    }
    out.update(
        category="artifact_unavailable", reason=None, method=None, confidence=None
    )
    raw_ids = {
        int(a["artifact_id"])
        for a in artifacts
        if a["artifact_name"].startswith("agentic_")
    }
    usable_ids = {
        int(a["artifact_id"])
        for a in artifacts
        if a["artifact_name"].startswith("agentic_") and not a.get("expired")
    }
    out.update(
        inventory=len(raw_ids),
        not_read=sum(k not in statuses for k in usable_ids),
        download_error=sum(statuses.get(k) == {"error"} for k in usable_ids),
        member_missing=sum("member_missing" in statuses.get(k, ()) for k in usable_ids),
    )
    if not p["github_run_id"] or int(p["github_run_id"]) < 0:
        out["reason"] = "no_positive_source_run"
        return out
    if not avail:
        if p["source_repo"] is None:
            out["reason"] = "source_repository_unknown"
            return out
        if p["source_repo"].lower() != "semianalysisai/inferencex":
            out["reason"] = "source_outside_public_inferencex"
            return out
        if not raw_ids:
            out["reason"] = "raw_inventory_empty"
        elif not usable_ids:
            out["reason"] = "expired"
        elif out["not_read"]:
            out["reason"] = "inventory_pending"
        elif out["download_error"]:
            out["reason"] = "download_error"
        else:
            out["reason"] = "summary_member_missing"
        return out
    candidates = defaultdict(list)
    for a in avail:
        candidates[a["member_sha256"]].append(a)
    ranked = sorted(
        [(score(p, v[0]), digest) for digest, v in candidates.items()], reverse=True
    )
    (ok, total, matched, comparable), sha = ranked[0]
    out.update(
        metric_matches=ok,
        comparable=total,
        best_candidate_artifact_id=candidates[sha][0]["artifact_id"],
        second_best_matches=ranked[1][0][0] if len(ranked) > 1 else None,
        unique_candidate_summaries=len(candidates),
    )
    paired = (proofs or {}).get(str(p["id"]))
    if paired and paired["raw"]["member_sha256"] != sha:
        raise ValueError("Inconsistent raw sibling and best candidate identity")
    if ok != 18 and not (paired and ok == total and ok >= 8):
        out["reason"] = (
            "inventory_pending" if out["not_read"] else "no_identical_measurement"
        )
        return out
    if len(ranked) > 1 and ranked[1][0][0] == ok:
        out["reason"] = "ambiguous_multiple_summaries"
        return out
    a = sorted(
        candidates[sha],
        key=lambda x: (x["source"] != "gcs", x["artifact_id"], x["member"]),
    )[0]
    m = a["metadata"]
    count = p["metrics"].get("total_requests_completed")
    if count is not None and a["count"] is not None and count != a["count"]:
        out["reason"] = "count_conflict"
        return out
    conc = member_conc(a)
    if conc is not None and conc != p["conc"]:
        out["reason"] = "conc_conflict"
        return out
    if paired:
        out["sibling_artifact_id"] = paired["sibling"]["artifact_id"]
        out["sibling_member_sha256"] = paired["sibling"]["member_sha256"]
    if reported(m) == "false" and not paired:
        raise ValueError("Unconfirmed false sibling")
    out.update(
        category=reported(m),
        method="run_18_metrics" if ok == 18 else "run_8_latency_metrics_and_sibling",
        confidence="high",
        source=a["source"],
        artifact_id=a["artifact_id"],
        artifact_name=a["artifact_name"],
        url=a.get("url"),
        source_file=a["source_file"],
        member=a["member"],
        member_sha256=sha,
        same_bytes_locations=len(candidates[sha]),
        aiperf_version=a.get("version"),
        benchmark_id=a.get("benchmark_id"),
        scenario=m.get("scenario"),
        submission_valid=m.get("submission_valid"),
        submission_invalid_reasons=m.get("submission_invalid_reasons"),
        metric_duration_coverage=m.get("metric_duration_coverage"),
        request_count=a.get("count"),
        api_request_count=p["metrics"].get("total_requests_completed"),
        artifact_conc=member_conc(a),
    )
    return out


def summary(points):
    count = Counter(p["category"] for p in points)
    by_run = defaultdict(set)
    by_date = defaultdict(Counter)
    by_repo = defaultdict(Counter)
    by_model = defaultdict(Counter)
    reasons = Counter()
    seen = {}
    duplicates = []
    for p in points:
        if p.get("member_sha256"):
            if p["member_sha256"] in seen:
                duplicates.append([seen[p["member_sha256"]], p["id"]])
            seen[p["member_sha256"]] = p["id"]
        by_run[p["category"]].add(p["github_run_id"])
        by_date[str(p["date"])[:7]][p["category"]] += 1
        by_model[p["model"]][p["category"]] += 1
        by_repo[p["source_repo"] or "unknown"][p["category"]] += 1
        if p["category"] == "false":
            reasons["|".join(p.get("submission_invalid_reasons") or ["unknown"])] += 1
    return {
        "total": len(points),
        "categories": {k: count[k] for k in CATEGORIES},
        "by_month": by_date,
        "by_model": by_model,
        "by_source_repo": by_repo,
        "false_reasons": reasons,
        "runs_per_category": {k: len(v) for k, v in by_run.items()},
        "unavailable_reasons": Counter(p["reason"] for p in points if p["reason"]),
        "methods": Counter(p["method"] for p in points if p["method"]),
        "point_sha_duplicates": duplicates,
        "unique_summary_sha": len(seen),
        "count_disagreement": [
            p["id"]
            for p in points
            if p.get("artifact_id")
            and p.get("request_count") is not None
            and p.get("api_request_count") is not None
            and p["api_request_count"] != p["request_count"]
        ],
        "conc_disagreement": [
            p["id"]
            for p in points
            if p.get("artifact_conc") is not None and p["artifact_conc"] != p["conc"]
        ],
    }


def csv_write(path, values):
    if not values:
        raise ValueError("Refusing to export empty CSV")
    fields = list(dict.fromkeys(k for p in values for k in p))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for p in values:
            w.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                    if isinstance(v, (list, dict, bool))
                    else v
                    for k, v in p.items()
                }
            )


def false_artifacts(path, points, outputs, avail):
    hits = {p["member_sha256"]: p for p in outputs if p["category"] == "false"}
    vals = defaultdict(list)
    by_run = defaultdict(list)
    for p in points:
        by_run[p["github_run_id"]].append(p)
    for l in avail.values():
        for a in l:
            if reported(a["metadata"]) == "false":
                vals[
                    (a["run_id"], a["artifact_id"], a["member"], a["member_sha256"])
                ].append(a)
    out = []
    for key in sorted(vals):
        a = vals[key][0]
        hit = hits.get(a["member_sha256"])
        group = by_run[a["run_id"]]
        n = max((score(p, a)[0] for p in group), default=0)
        reason = (
            "matched_sibling_and_measurements"
            if hit
            else "no_points_from_run_in_population"
            if not group
            else "no_matching_measurement_in_population"
        )
        out.append(
            {
                **{
                    k: a[k]
                    for k in (
                        "run_id",
                        "artifact_id",
                        "artifact_name",
                        "source",
                        "url",
                        "member",
                        "member_sha256",
                        "metadata",
                    )
                },
                "population_points_in_same_run": len(group),
                "best_measurements_matched": n,
                "hit": bool(hit),
                "point_id": hit["id"] if hit else None,
                "reason": reason,
                "artifact_conc": member_conc(a),
            }
        )
    with path.open("w", encoding="utf-8") as f:
        for row in out:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    return out


def write(out, points):
    if not points:
        raise ValueError("Empty population")
    res = summary(points)
    if res["point_sha_duplicates"]:
        raise ValueError("Same run summary matched multiple points")
    out.mkdir(exist_ok=True, parents=True)
    for name, k in [
        ("points", None),
        ("false", "false"),
        ("unavailable", "artifact_unavailable"),
    ]:
        dest = out / (name + ".jsonl.gz")
        tmp = dest.with_suffix(".tmp")
        vals = (p for p in points if k is None or p["category"] == k)
        with tmp.open("wb") as f, gzip.GzipFile(
            filename="", fileobj=f, mode="wb", mtime=0, compresslevel=6
        ) as z:
            for item in vals:
                z.write(
                    json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode()
                    + b"\n"
                )
        tmp.replace(dest)
    csv_write(out / "points.csv", points)
    text = json.dumps(res, ensure_ascii=False, indent=2) + "\n"
    tmp = out / "counts.tmp"
    tmp.write_text(text)
    tmp.replace(out / "counts.json")
    print(res["categories"], res["unavailable_reasons"])
    print(
        "count/conc mismatch",
        len(res["count_disagreement"]),
        len(res["conc_disagreement"]),
    )


def checked_sources(files, allow_partial):
    pinned = {name: digest for digest, name in
              (line.split("  ", 1) for line in (ROOT / "SHA256SUMS").read_text().splitlines())}
    present, missing, hashes = [], [], {}
    paths = set()
    for path in files:
        resolved = path.resolve()
        if resolved in paths:
            raise ValueError(f"Duplicate summary input: {path}")
        paths.add(resolved)
        if not path.is_file():
            if not allow_partial or path not in PRIMARY:
                raise FileNotFoundError(f"Missing summary input {path}. Restore the complete Release before matching.")
            missing.append(path.relative_to(ROOT).as_posix())
            continue
        name = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        with path.open("rb") as f:
            digest = hashlib.sha256()
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        if path in PRIMARY and pinned.get(name) != digest.hexdigest():
            raise ValueError(f"Summary checksum mismatch: {name}")
        present.append(path)
        hashes[name] = digest.hexdigest()
    if not present:
        raise ValueError("No readable summary inputs")
    return present, {"partial": bool(missing), "missing": missing, "sha256": hashes}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--summaries",
        action="append",
        type=Path,
        help="Extra JSONL or JSONL.gz summary file",
    )
    ap.add_argument("--out", type=Path)
    ap.add_argument("--allow-partial", action="store_true",
                    help="Allow missing primary files only with a fresh, explicit output directory")
    args = ap.parse_args()
    if args.allow_partial and (not args.out or args.out.exists()):
        ap.error("--allow-partial requires --out pointing to a new directory")
    destination = args.out or DEFAULT_OUT
    try:
        sources, provenance = checked_sources(PRIMARY + (args.summaries or []), args.allow_partial)
        avail, statuses = read_summaries(sources)
        if not avail:
            raise ValueError("No readable summary members")
    except (OSError, ValueError) as error:
        ap.error(str(error))
    if destination.is_dir() and any((destination / name).exists() for name in
            ("counts.json", "points.csv", "inventory-counts.json", "points.jsonl.gz",
             "false.jsonl.gz", "unavailable.jsonl.gz", "false-artifacts.jsonl", "sources.json")):
        ap.error("Refusing to overwrite previous results. Use a new --out directory.")
    destination.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        out = Path(staging) / "result"
        match_all(out, avail, statuses)
        (out / "sources.json").write_text(json.dumps(provenance, indent=2) + "\n")
        if provenance["partial"]:
            for name in ("counts.json", "inventory-counts.json"):
                data = json.loads((out / name).read_text())
                data.update(partial=True, missing_inputs=provenance["missing"])
                (out / name).write_text(json.dumps(data, indent=2) + "\n")
        if not destination.exists():
            out.rename(destination)
        else:
            for item in out.iterdir():
                item.rename(destination / item.name)


def match_all(out, avail, statuses):
    points = population()
    load_runs(points)
    by_run = defaultdict(list)
    for a in inventory():
        by_run[int(a["run_id"])].append(a)
    import counterexamples

    proofs = {str(p["id"]): p for p in counterexamples.proof()}
    records = [
        record(
            p, avail[p["github_run_id"]], by_run[p["github_run_id"]], statuses, proofs
        )
        for p in points
    ]
    write(out, records)
    exceptions = false_artifacts(
        out / "false-artifacts.jsonl", points, records, avail
    )
    members = [a for lst in avail.values() for a in lst]
    unique = {(a["artifact_id"], a["member"], a["member_sha256"]): a for a in members}
    stats = {
        "total_unique_readable_raw_members": len(unique),
        "total_member_locations": len(members),
        "member_flags": Counter(reported(x["metadata"]) for x in unique.values()),
        "false_member_disposition": Counter(x["reason"] for x in exceptions),
        "read_outcomes_by_artifact": Counter(
            "ok"
            if "ok" in states
            else "member_missing"
            if "member_missing" in states
            else "error"
            for states in statuses.values()
        ),
        "matched_points_by_source": Counter(
            x["source"] for x in records if x.get("source")
        ),
        "unique_fingerprints_used": len(
            {x["member_sha256"] for x in records if x.get("member_sha256")}
        ),
        "counts_checked": sum(
            x.get("api_request_count") is not None
            and x.get("request_count") is not None
            for x in records
        ),
        "conc_checked": sum(x.get("artifact_conc") is not None for x in records),
    }
    (out / "inventory-counts.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
