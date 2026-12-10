"""Verify exact raw summary bytes and aggregate siblings for false dashboard hits.

Default offline. --download re-fetches missing files using the generation-pinned
GCS URLs in backup/artifacts.jsonl.gz. Does not write into upstream repositories.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from match import FIELDS, PRIMARY, load_runs, read_summaries, reported, score
from plan import ROOT, inventory, population

DIR = ROOT / "matching/siblings"


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def raw_file(raw):
    return DIR / f"{raw['artifact_id']}.profile_export_aiperf.json"


def zip_file(sibling):
    return DIR / f"{sibling['artifact_id']}.zip"


def by_name(catalog):
    out = defaultdict(dict)
    for a in catalog:
        opts = out[int(a["run_id"]), a["artifact_name"]]
        if a["artifact_id"] not in opts or a["source"] == "gcs":
            opts[a["artifact_id"]] = a
    return out


def candidates():
    pts = population()
    load_runs(pts)
    per = defaultdict(list)
    for p in pts:
        per[p["github_run_id"]].append(p)
    inv = by_name(inventory())
    avail, _ = read_summaries(PRIMARY)
    seen = set()
    result = []
    for run, l in avail.items():
        for a in l:
            if reported(a["metadata"]) != "false":
                continue
            if a["member_sha256"] in seen:
                continue
            seen.add(a["member_sha256"])
            # Retrieve every plausible candidate even for sparse metrics. Sparse
            # candidates will only be accepted after sibling confirmation.
            cand = [p for p in per[run] if (v := score(p, a))[0] == v[1] and v[0] >= 8]
            if not cand:
                continue
            if len(cand) > 1:
                raise ValueError("An invalid summary has multiple candidate points")
            opts = list(inv[run, "bmk_" + a["artifact_name"]].values())
            if len(opts) != 1:
                raise ValueError(f"Ambiguous benchmark sibling {a['artifact_id']}")
            result.append((cand[0], a, opts[0]))
    return sorted(result, key=lambda x: int(x[0]["id"]))


def fetch(buf):
    point, raw, sibling = buf
    import downloader

    f = raw_file(raw)
    if not f.exists():
        assert raw["source"] == "gcs"
        mem = [
            (m, o) for m, o in downloader.central(raw) if m.filename == raw["member"]
        ]
        assert len(mem) == 1
        b = downloader.get_member(raw, *mem[0])
        assert sha(b) == raw["member_sha256"]
        f.write_bytes(b)
    z = zip_file(sibling)
    if not z.exists():
        assert sibling["source"] == "gcs"
        b = downloader.get(sibling["url"]).content
        assert (
            len(b) == sibling["size"]
            and base64.b64encode(hashlib.md5(b).digest()).decode() == sibling["md5Hash"]
        )
        z.write_bytes(b)


def read_aggregate(path, conc):
    matches = []
    with zipfile.ZipFile(path) as z:
        for m in z.infolist():
            if not m.filename.endswith(".json"):
                continue
            b = z.read(m)
            obj = json.loads(b)
            for item in [obj] if isinstance(obj, dict) else obj:
                c = item.get("users") or item.get("conc")
                if c == conc:
                    matches.append((m.filename, sha(b), item))
    if len(matches) != 1:
        raise ValueError(
            f"{path.name} has {len(matches)} candidate rows at conc={conc}"
        )
    return matches[0]


def reconcile(bundle):
    p, raw, sibling = bundle
    rawbuf = raw_file(raw).read_bytes()
    assert sha(rawbuf) == raw["member_sha256"]
    j = json.loads(rawbuf)
    assert (
        j["metadata"] == raw["metadata"] and j["metadata"]["submission_valid"] is False
    )
    zipbuf = zip_file(sibling).read_bytes()
    assert len(zipbuf) == sibling["size"]
    assert base64.b64encode(hashlib.md5(zipbuf).digest()).decode() == sibling["md5Hash"]
    mname, msha, agg = read_aggregate(zip_file(sibling), p["conc"])
    metrics = agg["request_metrics"]
    confirmed = {}
    for k, ak in [
        ("model", "infmax_model_prefix"),
        ("framework", "framework"),
        ("precision", "precision"),
        ("conc", "conc"),
        ("disagg", "disagg"),
        ("image", "image"),
        ("recipe_fingerprint", "recipe_fingerprint"),
    ]:
        assert agg.get(ak) == p.get(k), (k, agg.get(ak), p.get(k))
        if agg.get(ak) != None:
            confirmed[k] = agg[ak]
    assert (
        agg["num_requests_successful"]
        == p["metrics"]["total_requests_completed"]
        == j["request_count"]["avg"]
    )
    confirmed["num_requests_successful"] = agg["num_requests_successful"]
    assert metrics["throughput"]["duration_seconds"] == p["metrics"]["duration_seconds"]
    confirmed["duration_seconds"] = p["metrics"]["duration_seconds"]
    for kind in ["input", "output", "total"]:
        k = kind + "_tput_tps"
        assert metrics["throughput"][kind]["tokens_per_second"] == p["metrics"][k]
        confirmed[k] = p["metrics"][k]
    metric_links = {}
    for tag, st, key, div in FIELDS:
        family = {
            "time_to_first_token": "ttft",
            "request_latency": "e2el",
            "input_sequence_length": "input",
            "output_sequence_length": "output_actual",
        }[tag]
        src = metrics["latency" if div == 1000 else "tokens"][family]
        av = src.get("mean" if st == "avg" else st)
        pv = p["metrics"].get(key)
        hv = j.get(tag, {}).get(st)
        assert av == pv, (key, av, pv)
        if hv is None:
            assert pv is None
        else:
            assert abs(hv / div - pv) <= 0.000005001, (key, hv, pv)
            metric_links[key] = {
                "summary": hv,
                "divisor": div,
                "aggregate": av,
                "api": pv,
            }
    if len(metric_links) < 18:
        assert len(metric_links) >= 8 and confirmed.get("recipe_fingerprint")
    links = {
        k: raw.get(k)
        for k in (
            "run_id",
            "artifact_id",
            "artifact_name",
            "member",
            "member_sha256",
            "url",
            "member_size",
            "source",
        )
    }
    links.update(file=raw_file(raw).name, metadata=j["metadata"])
    return {
        "id": str(p["id"]),
        "source_run": p["github_run_id"],
        "run_url": p["run_url"],
        "raw": links,
        "sibling": dict(
            sibling,
            file=zip_file(sibling).name,
            archive_sha256=sha(zipbuf),
            member=mname,
            member_sha256=msha,
        ),
        "confirmed": confirmed,
        "matched_statistics": len(metric_links),
        "statistics": metric_links,
        "aggregation_flag_present": (
            "submission_valid" in agg
            or "submission_valid" in (agg.get("metadata") or {})
        ),
        "ok": True,
    }


def proof():
    return [reconcile(b) for b in candidates()]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--out", type=Path, default=DIR / "manifest.json")
    args = ap.parse_args()
    cand = candidates()
    if args.download:
        DIR.mkdir(exist_ok=True, parents=True)
        sys.path.insert(0, str(ROOT / "backup"))
        with ThreadPoolExecutor(3) as ex:
            list(ex.map(fetch, cand))
    data = [reconcile(bundle) for bundle in cand]
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print("Verified", len(data), "raw/bmk pairs with API matches")


if __name__ == "__main__":
    main()
