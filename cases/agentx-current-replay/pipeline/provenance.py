"""Independently identify the measurements retained by replay using immutable archived ZIPs.
Usage: python3 pipeline/provenance.py [--pipeline DIR] [--out CASE_DIR] [--partial].
Outputs CASE_DIR/pipeline/provenance.json and CASE_DIR/results.csv. No network, no database.
"""

import argparse, csv, gzip, hashlib, json, os, re, zipfile
from pathlib import Path
from functools import lru_cache

P = Path(__file__).resolve().parent
D = P.parent
O = D.parent / "agentx-validity-history"
J = P / "job-evidence"
LOG = O / "audit/inputs"
STATES = ("false", "true", "missing")


def load(p):
    return json.loads(p.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rel(p):
    return os.path.relpath(p, D)


def flag(x):
    return json.dumps(x)


def slot(x):
    return {
        k: x.get(k)
        for k in [
            "infmax_model_prefix",
            "model",
            "hw",
            "precision",
            "framework",
            "tp",
            "ep",
            "dp_attention",
            "pp",
            "dcp_size",
            "pcp_size",
            "disagg",
            "is_multinode",
            "kv_offloading",
            "kv_offload_backend",
            "spec_decoding",
            "conc",
            "recipe_fingerprint",
        ]
    }


def dbslot(x):
    return [
        x.get(k)
        for k in "model hardware precision framework prefill_tp prefill_ep prefill_dp_attention prefill_num_workers decode_tp decode_ep decode_dp_attention decode_num_workers num_prefill_gpu num_decode_gpu disagg is_multinode offload_mode spec_method conc recipe_fingerprint".split()
    ]


def jobs(rid, attempt):
    if rid == 38451594384:
        path = O / "publication/445010/jobs.json"
        records = load(path)
    else:
        path = J / f"{rid}-{attempt}.json"
        if path.exists():
            records = load(path)["jobs"]
        else:
            url = f"repos/SemiAnalysisAI/InferenceX/actions/runs/{rid}/attempts/{attempt}/jobs?per_page=100"
            path = LOG / ("gh-" + digest(url.encode())[:18] + ".json.gz")
            records = json.loads(gzip.decompress(path.read_bytes()))["data"]["jobs"]
    return records, path


@lru_cache(None)
def uploads(rid):
    def entries():
        if rid == 38451594384:
            path = J / f"{rid}.json"
            for s in load(path):
                yield s["attempt"], rel(path), s["path"], s["lines"]
        else:
            for path in sorted(LOG.glob(str(rid) + "-logs_attempt_*.zip")):
                with zipfile.ZipFile(path) as z:
                    for k in z.namelist():
                        if "/" in k or not k.endswith(".txt"):
                            continue
                        lines = re.sub(
                            r"\x1b\[[0-9;]*m", "", z.read(k).decode()
                        ).splitlines()
                        yield (
                            int(path.stem.split("_")[-1]),
                            rel(path),
                            k,
                            list(enumerate(lines, 1)),
                        )

    out = {}
    for attempt, path, member, lines in entries():
        name = next(
            (
                s.split("Complete job name: ")[1].strip()
                for n, s in lines
                if "Complete job name: " in s
            ),
            None,
        )
        if not name:
            continue
        for n, s in lines:
            hit = re.search(r"Artifact ID (\d+)\b", s)
            if not hit:
                continue
            aid = int(hit[1])
            if aid not in out:
                records, where = jobs(rid, attempt)
                j = [
                    v
                    for v in records
                    if v["name"].strip() == name
                    and v.get("run_attempt", attempt) == attempt
                ]
                if len(j) != 1:
                    continue
                job = j[0]
                out[aid] = dict(
                    attempt=attempt,
                    job_id=job["id"],
                    job_url=job["html_url"],
                    conclusion=job["conclusion"],
                    job_metadata=rel(where),
                    log_archive=path,
                    log_member=member,
                    line=n,
                    excerpt=s.strip(),
                )
    return out


def archive(a):
    for folder in (
        P / "archives",
        D / "retry/archives",
        D / "upstream/archives",
        O / "matching/siblings",
        O / "publication/439242",
        O / "publication/445010",
    ):
        f = folder / (str(a["id"]) + ".zip")
        if f.exists():
            assert "sha256:" + digest(f.read_bytes()) == a["digest"], f
            return f
    raise FileNotFoundError(a["id"])


def unpack(a, raw=False):
    f = archive(a)
    with zipfile.ZipFile(f) as z:
        paths = [
            s
            for s in z.namelist()
            if s.endswith("profile_export_aiperf.json" if raw else ".json")
        ]
        if not paths and raw:
            return {}, dict(
                id=a["id"],
                name=a["name"],
                created_at=a["created_at"],
                sha256=a["digest"][7:],
                path=rel(f),
                member=None,
                member_sha256=None,
            )
        assert len(paths) == 1, (a["id"], paths)
        body = z.read(paths[0])
        v = json.loads(body)
        return v, dict(
            id=a["id"],
            name=a["name"],
            created_at=a["created_at"],
            sha256=a["digest"][7:],
            path=rel(f),
            member=paths[0],
            member_sha256=digest(body),
        )


def stats(raw, agg):
    out = {}
    for tag, group, key, name, div in [
        ("time_to_first_token", "latency", "ttft", "ttft", 1000),
        ("request_latency", "latency", "e2el", "e2el", 1000),
        ("input_sequence_length", "tokens", "input", "input_tokens", 1),
        (
            "output_sequence_length",
            "tokens",
            "output_actual",
            "output_tokens_actual",
            1,
        ),
    ]:
        if tag not in raw:
            continue
        src = raw[tag]
        if div == 1000:
            assert src["unit"] == "ms"
        values = agg["request_metrics"][group][key]
        for stat in ("mean", "p50", "p75", "p90", "p95"):
            if div == 1000 and stat == "mean":
                continue
            r = src["avg" if stat == "mean" else stat] / div
            a = values[stat]
            assert abs(r - a) <= 0.000005001, (r, a)
            out[("median" if stat == "p50" else stat) + "_" + name] = a
    assert len(out) in (8, 18)
    return out


def identify(rid, old_id, inventory):
    arts = inventory[str(rid)]["artifacts"]
    target, _ = unpack(next(a for a in arts if a["id"] == old_id))
    shared = slot(target)
    found = []
    for b in arts:
        if not b["name"].startswith("bmk_agentic_"):
            continue
        agg, bmk = unpack(b)
        if slot(agg) != shared:
            continue
        raws = [
            a
            for a in arts
            if a["name"] == b["name"][4:]
            and uploads(rid).get(a["id"], {}).get("job_id")
            == uploads(rid)[b["id"]]["job_id"]
        ]
        assert len(raws) == 1, raws
        raw, src = unpack(raws[0], True)
        logs = uploads(rid)
        for a in [src, bmk]:
            a["upload"] = logs[a["id"]]
        assert src["upload"]["job_id"] == bmk["upload"]["job_id"]
        fingerprint = stats(raw, agg) if raw else {}
        count = agg["num_requests_successful"]
        assert count == (raw["request_count"]["avg"] if raw else 0)
        v = raw["metadata"]["submission_valid"] if raw else None
        assert type(v) == bool or not raw
        tput = (
            agg["request_metrics"]["throughput"]["per_gpu"]["total_tput_tps"]
            if raw
            else None
        )
        found.append(
            dict(
                raw=src,
                aggregate=bmk,
                can_identify=bool(fingerprint),
                submission_valid=v,
                invalid_reasons=raw.get("metadata", {}).get(
                    "submission_invalid_reasons", []
                ),
                producer_attempt=src["upload"]["attempt"],
                producer_job=src["upload"]["job_id"],
                row_run_attempt=agg.get("run_attempt"),
                stats=fingerprint,
                completed=count,
                tput_per_gpu=tput,
            )
        )
    assert all(x["row_run_attempt"] is None for x in found)
    found.sort(key=lambda x: (x["aggregate"]["created_at"], x["aggregate"]["id"]))
    return shared, found


def match(row, choices):
    m = row["metrics"]
    result = [
        c
        for c in choices
        if c["can_identify"]
        and all(m.get(k) == v for k, v in c["stats"].items())
        and c["completed"] == m.get("total_requests_completed")
        and c["tput_per_gpu"] == m.get("tput_per_gpu")
    ]
    assert len(result) == 1, (
        row["id"],
        m.get("total_requests_completed"),
        [(x["completed"], x["tput_per_gpu"]) for x in choices],
    )
    return result[0]


def main(opt):
    manifest = load(O / "matching/siblings/manifest.json")
    inventory = {**load(P / "inventory.json"), **load(D / "retry/inventory.json")}
    cases = {
        s["id"]: s
        for s in map(json.loads, (O / "population/points.jsonl").open())
        if s["id"] in {m["id"] for m in manifest}
    }
    replay = {
        mode: load(opt.pipeline / (mode + ".json"))
        for mode in ["database", "regenerated", "selected"]
    }
    harness = load(opt.harness)
    report = {}
    sheet = []
    for c in manifest:
        id = c["id"]
        rid = int(c["source_run"])
        old = cases[id]
        if opt.partial and any(
            not all(state in rows.get(id, {}) for state in STATES)
            for rows in replay.values()
        ):
            continue
        shared, found = identify(rid, c["sibling"]["artifact_id"], inventory)
        orig = match(old, found)
        assert (
            orig["raw"]["id"] == c["raw"]["artifact_id"]
            and orig["aggregate"]["id"] == c["sibling"]["artifact_id"]
            and orig["submission_valid"] is False
        )
        results = {}
        for mode, rows in replay.items():
            results[mode] = {}
            for s in STATES:
                row = rows[id][s]
                assert dbslot(row) == dbslot(old), (mode, id)
                m = match(row, found)
                results[mode][s] = dict(
                    raw_id=m["raw"]["id"],
                    aggregate_id=m["aggregate"]["id"],
                    matched=len(m["stats"]),
                    original=m == orig,
                    stored_metric_sha256=digest(
                        json.dumps(
                            row["metrics"], sort_keys=True, separators=(",", ":")
                        ).encode()
                    ),
                )
            assert (
                results[mode]["false"]
                == results[mode]["true"]
                == results[mode]["missing"]
            )
            if mode != "selected":
                assert m == orig
        selected = m
        assert selected == found[-1]
        current = harness[id]["validity_from_current_predicates"]
        report[id] = dict(
            run=rid,
            source_job_aggregate_count=sum(
                a["name"].startswith("bmk_agentic_")
                for a in inventory[str(rid)]["artifacts"]
            ),
            workflow_run_attempt=inventory[str(rid)]["metadata"]["run_attempt"],
            slot=shared,
            order="ascending aggregate.created_at, then aggregate.id; embedded run_attempt absent",
            original_raw_id=orig["raw"]["id"],
            selected_raw_id=selected["raw"]["id"],
            latest_harness_on_original=current,
            candidates=found,
            states=results,
        )
        row = {
            "历史点ID": id,
            "模型": old["model"],
            "硬件": old["hardware"],
            "框架": old["framework"],
            "精度": old["precision"],
            "TP": old["prefill_tp"],
            "并发": old["conc"],
            "来源运行": rid,
            "来源运行最新attempt": report[id]["workflow_run_attempt"],
            "当前harness原测量有效": flag(current["submission_valid"]),
            "当前harness原因": ",".join(current.get("submission_invalid_reasons", [])),
            "候选数": len(found),
        }
        for mode, label in [
            ("database", "固定旧件"),
            ("regenerated", "重新聚合"),
            ("selected", "整批重选"),
        ]:
            for s in STATES:
                row[label + "_" + s] = (
                    "原测量入库" if results[mode][s]["original"] else "重试入库"
                )
        for k, m in [("原测量", orig), ("整批入选", selected)]:
            row.update(
                {
                    k + "原始件ID": m["raw"]["id"],
                    k + "聚合件ID": m["aggregate"]["id"],
                    k + "工件原标记": flag(m["submission_valid"]),
                    k + "生成attempt": m["producer_attempt"],
                    k + "jobID": m["producer_job"],
                    k + "聚合上传UTC": m["aggregate"]["created_at"],
                    k + "完成请求": m["completed"],
                    k + "P90_TTFT_秒": m["stats"]["p90_ttft"],
                    k + "每芯片总吞吐": m["tput_per_gpu"],
                }
            )
        sheet.append(row)
        print(
            id,
            len(found),
            selected["producer_attempt"],
            selected["producer_job"],
            selected["raw"]["id"],
            selected["aggregate"]["id"],
            selected["submission_valid"],
            flush=True,
        )
    if not opt.partial:
        assert len(sheet) == 7
    (opt.out / "pipeline").mkdir(parents=True, exist_ok=True)
    (opt.out / "pipeline/provenance.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    with (opt.out / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sheet[0])
        w.writeheader()
        w.writerows(sheet)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipeline", "--input", type=Path, default=P)
    ap.add_argument("--out", type=Path, default=D)
    ap.add_argument("--harness", type=Path, default=D / "upstream/harness.json")
    ap.add_argument("--partial", action="store_true")
    main(ap.parse_args())
