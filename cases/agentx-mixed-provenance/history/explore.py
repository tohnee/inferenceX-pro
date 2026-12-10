"""Build the offline SQL timeline from checked evidence. No web assets."""

import argparse, json
from pathlib import Path
from check import step, run, HERE


def build(d):
    summary, _ = run(d)
    rows = []
    for meta in summary:
        r = json.loads((d / (meta["trial"] + ".json")).read_text())
        candidates = {
            v["role"]: {k: v[k] for k in ("raw_id", "bmk_id", "server_logs_id")}
            for v in r["candidates"]
        }
        data = dict(
            **meta,
            app=r["app_sha"],
            source=r["source_run"],
            candidates=candidates,
            events=[],
        )
        for e in r["events"]:
            v = e["new_state"]
            data["events"].append(
                dict(
                    seq=e["seq"],
                    tx=e["tx"],
                    op=e["op"],
                    title=step(e["query"]),
                    query=e["query"],
                    local=e["point_id"],
                    **{
                        k: v[k]
                        for k in [
                            "profile_source",
                            "metrics_source",
                            "log_source",
                            "completed",
                            "throughput",
                            "profile_rows",
                            "mixed",
                            "server_log_id",
                            "trace_replay_id",
                        ]
                    },
                )
            )
        rows.append(data)
    return (
        (HERE / "explore.template")
        .read_text()
        .replace(
            "/*DATASET*/",
            json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace(
                "<", "\\u003c"
            ),
        )
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("directory", type=Path, nargs="?", default=HERE)
    args = ap.parse_args()
    html = build(args.directory)
    out = args.directory / "explore.html"
    if args.check:
        assert out.read_text() == html
    else:
        out.write_text(html)
