"""Read-only census for relevant explicit and population-wide backfills, recent fingerprints."""

import argparse
import gzip
import io
import json
import re
import zipfile
from pathlib import Path

from collect import APP, JOBS, SOURCE_IDS, TARGETS, get, gh, pool, save, sha, slim


def aux(d):
    census = json.load(gzip.open(d / "census.json.gz"))["workflows"]

    def item(r):
        rid = r["id"]
        result = {**r}
        artifacts = get(f"actions/runs/{rid}/artifacts?per_page=100")["artifacts"]
        result["artifacts"] = [
            {
                k: a[k]
                for k in ("id", "name", "digest", "created_at", "expires_at", "expired")
            }
            for a in artifacts
            if a["name"].startswith("agentx-integrity")
        ]
        if any(x in r["display_title"] for x in SOURCE_IDS):
            logstatus, _ = gh(APP + f"actions/runs/{rid}/logs")
            result.update(
                log_http=logstatus,
                jobs=[
                    {**slim(j), "steps": j["steps"]}
                    for j in get(f"actions/runs/{rid}/jobs")["jobs"]
                ],
            )
        return result

    refs = [
        r
        for r in census["recompute"]["runs"]
        if "all (" in r["display_title"]
        or any(x in r["display_title"] for x in SOURCE_IDS)
    ]
    inv = pool(item, sorted(refs, key=lambda r: r["created_at"]))
    save(d / "backfills.json.gz", inv)

    def first_available():
        for r in inv:
            if any(not a["expired"] for a in r["artifacts"]):
                return r
        raise ValueError("No unexpired integrity artifact")

    selected = first_available()
    print("earliest remaining integrity", selected["id"], flush=True)

    def download(a):
        path = APP + f"actions/artifacts/{a['id']}/zip"
        status, raw = gh(path)
        assert status == 200, (status, path)
        assert "sha256:" + sha(raw) == a["digest"]
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            records = json.loads(z.read("agentx-integrity.json"))
        matches = {x["id"]: x for x in records["rows"] if x["id"] in TARGETS}
        if not matches:
            return {}
        (d / (str(a["id"]) + ".zip")).write_bytes(raw)
        return {p: {**a, "point": v} for p, v in matches.items()}

    matched = {}
    for hits in pool(download, selected["artifacts"]):
        matched.update(hits)
    assert set(matched) == set(TARGETS)
    save(d / "integrity.json", dict(run=slim(selected), rows=matched))
    # Orders at October ingestion, including the first successful trace link.
    job = JOBS[-1]
    status, raw = gh(APP + f"actions/jobs/{job}/logs")
    assert status == 200
    lines = raw.decode("utf-8-sig").splitlines()
    focused = []
    block = False
    for n, line in enumerate(lines, 1):
        if re.search(r"\[\d+/11\]", line):
            block = "conc24" in line or "results_bmk/agg_bmk" in line
        if "  finished " in line:
            block = False
        if (
            "  trace_replay " in line
            and "conc24" in line
            or (
                block
                and (
                    "  benchmark rows:" in line
                    or "  server_logs " in line
                    or re.search(r"\[\d+/11\]", line)
                )
            )
            or "Selected ingest target:" in line
            or "[445010]" in line
            or "Benchmark results: 9 new" in line
        ):
            focused.append({"line": n, "text": line})
    save(
        d / "october-steps.json",
        dict(job=job, total_lines=len(lines), source_sha256=sha(raw), excerpts=focused),
    )

    def source_artifact(src):
        path = f"actions/artifacts?name=power-publication-{src}&per_page=100"
        obj = get(path)
        return src, dict(
            path=APP + path,
            total=obj["total_count"],
            artifacts=[
                dict(
                    id=a["id"],
                    digest=a["digest"],
                    name=a["name"],
                    expired=a["expired"],
                    created_at=a["created_at"],
                    run=a["workflow_run"]["id"],
                )
                for a in obj["artifacts"]
            ],
        )

    save(d / "publication-artifacts.json", dict(pool(source_artifact, SOURCE_IDS)))

    def manual(r):
        rid = r["id"]
        path = APP + f"actions/runs/{rid}/logs"
        status, raw = gh(path)
        groups = {}
        if raw:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for name in z.namelist():
                    if "/" in name or not name.endswith(".txt"):
                        continue
                    lines = z.read(name).decode("utf8", errors="replace")
                    # Input IDs and public ingestion target only, never retain arbitrary environment lines.
                    fields = [
                        "SOURCE_RUN_ID",
                        "MERGE_RUN_ID",
                        "REQUESTED_DATABASE_TARGET",
                        "INGEST_DATABASE_TARGET",
                    ]
                    vals = {
                        k: sorted(
                            set(re.findall(k + r": (\d+|production|staging)\s", lines))
                        )
                        for k in fields
                    }
                    vals["target_sources_present"] = [
                        id for id in SOURCE_IDS if id in lines
                    ]
                    groups[name] = vals
        return dict(id=rid, status=status, groups=groups)

    save(
        d / "manual.json.gz",
        pool(manual, census["agentic"]["runs"] + census["ingest"]["runs"]),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    aux(p.parse_args().out)
