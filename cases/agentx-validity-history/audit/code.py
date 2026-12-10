"""Locate validation and ingestion code at the revisions fixed by each August job."""

import json, subprocess, sys, re
from pathlib import Path
import os

O = Path(os.environ.get("AUDIT_OUT", Path(__file__).resolve().parent))
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
H = "agentx-harness"
I = "InferenceX"
A = "InferenceX-app"


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT / repo), *args], text=True
    ).rstrip("\n")


def find(repo, rev, path, marker, before, after):
    ident = rev + ":" + path
    b = git(repo, "rev-parse", ident)
    text = git(repo, "show", ident).splitlines()
    assert any(marker in l for l in text), (ident, marker)
    n = next(i for i, l in enumerate(text, 1) if marker in l)
    lo, hi = max(1, n - before), min(len(text), n + after)
    url = f"https://github.com/SemiAnalysisAI/{repo}/blob/{rev}/{path}#L{lo}-L{hi}"
    return dict(
        repo=repo,
        sha=rev,
        path=path,
        blob=b,
        url=url,
        first_line=lo,
        lines=text[lo - 1 : hi],
    )


w = ".github/workflows/benchmark-tmpl.yml"
checks = [
    (
        "时长阈值",
        H,
        "src/aiperf/common/scenario/inferencex_agentx_mvp.py",
        "minimum_profile_metric_coverage_ratio=0.9",
        4,
        2,
    ),
    ("覆盖率", H, "src/aiperf/metrics/accumulator.py", "def _coverage_ratio(", 2, 19),
    (
        "双指标",
        H,
        "src/aiperf/common/models/record_models.py",
        "self.ttft_ratio >= self.required_ratio",
        2,
        2,
    ),
    (
        "无效原因",
        H,
        "src/aiperf/records/records_manager.py",
        "insufficient_profile_metric_coverage",
        9,
        7,
    ),
    (
        "标记导出",
        H,
        "src/aiperf/exporters/metrics_json_exporter.py",
        "submission_valid, submission_invalid_reasons = compute_submission_outcome",
        0,
        20,
    ),
    (
        "请求错误率",
        I,
        "utils/agentic/validation/validate_agentic_result.py",
        "Validated aiperf request error rate",
        25,
        3,
    ),
    ("退出码", I, "benchmarks/benchmark_lib.sh", "agentic trace replay exited", 20, 4),
    (
        "再次校验",
        I,
        w,
        "python3 -m utils.agentic.validation.validate_agentic_result",
        3,
        4,
    ),
    ("上传", I, w, "- name: Upload agentic aggregated result", 0, 16),
    (
        "入库",
        A,
        "packages/db/src/ingest-ci-run.ts",
        "= await bulkIngestBenchmarkRows(",
        4,
        9,
    ),
]
res = []
table = ["|点 ID|源作业结果|代码与生产派发|时间匹配的接收端|", "|---|---|---|---|"]
for tr in json.loads((D / "trace.json").read_bytes()):
    v = next(iter(tr["points"].values()))
    if "--fetch" in sys.argv:
        git(
            I,
            "fetch",
            "--no-write-fetch-head",
            "--no-tags",
            "--no-recurse-submodules",
            "origin",
            v["head"] + ":refs/cases/agentx-history/" + v["head"],
        )
    tree = git(I, "merge-tree", "--write-tree", v["base"], v["head"])
    assert git(I, "rev-parse", tree + ":utils/aiperf") == v["harness"]
    (dp,) = tr["production_dispatches"]
    (app,) = dp["app_candidates"]
    assert app["conclusion"] == "success"
    pointids = list(tr["points"])
    out = dict(
        points=pointids,
        source=tr["source"]["id"],
        harness=v["harness"],
        tested=v["tested_sha"],
        parents=[v["base"], v["head"]],
        reconstructed_tree=tree,
        app_candidate=app["head_sha"],
        evidence={},
    )
    extras = (
        [("Slurm 启动", I, "runners/launch_mi355x-amds.sh", "if ls gpucore", 12, 5)]
        if "439555" in pointids
        else []
    )
    for label, repo, path, marker, lo, hi in checks + extras:
        version = {I: v["base"], H: v["harness"], A: app["head_sha"]}[repo]
        if repo == I:
            version = next(
                x
                for x in [v["base"], v["head"]]
                if git(I, "rev-parse", x + ":" + path)
                == git(I, "rev-parse", tree + ":" + path)
            )
        out["evidence"][label] = find(repo, version, path, marker, lo, hi)
    res.append(out)
    jobs = "、".join(
        "[" + x + "](" + v["job"]["html_url"] + ")" for x, v in tr["points"].items()
    )
    links = " · ".join(
        "[" + k + "](" + d["url"] + ")"
        for k, d in out["evidence"].items()
        if k in ("时长阈值", "无效原因", "请求错误率", "上传", "Slurm 启动")
    )
    table.append(
        f"|{jobs}|{v['job']['conclusion']}，attempt {v['attempt']}|{links} · [派发 {dp['merge']['id']}]({dp['merge']['html_url']})|[App {app['id']}]({app['html_url']}) · [入库代码]({out['evidence']['入库']['url']})|"
    )
(O / "code.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
(O / "links.md").write_text("\n".join(table) + "\n")
