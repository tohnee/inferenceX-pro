"""Read public PR and source metadata to replay today's reuse decision. No user permission lookup."""

import json, subprocess, urllib.parse, re, concurrent.futures
from pathlib import Path

D = Path(__file__).resolve().parent
base = "repos/SemiAnalysisAI/InferenceX"


def get(path):
    p = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", base + path], capture_output=True
    )
    if p.returncode:
        raise RuntimeError(p.stderr)
    return json.loads(p.stdout)


def slim(x, keys):
    return {k: x[k] for k in keys.split() if k in x}


def read(n):
    p = get("/pulls/" + str(n))[0]
    pr = {
        **slim(p, "number merged_at merge_commit_sha html_url"),
        "labels": [{"name": l["name"]} for l in p["labels"]],
        "head": slim(p["head"], "ref sha"),
    }
    commits = [
        slim(c, "sha") for page in get(f"/pulls/{n}/commits?per_page=100") for c in page
    ]
    comments = [
        slim(c, "id body created_at updated_at html_url")
        for page in get(f"/issues/{n}/comments?per_page=100")
        for c in page
        if c["created_at"] <= p["merged_at"]
        and re.match(r"^/(use|reuse-sweep-run)\b", c["body"])
    ]
    assert len(comments) == 1, comments
    params = urllib.parse.urlencode(
        {
            "event": "pull_request",
            "branch": pr["head"]["ref"],
            "status": "completed",
            "per_page": 100,
        }
    )
    runs = [
        slim(
            r,
            "id created_at updated_at status conclusion head_sha head_branch path event run_attempt",
        )
        for pg in get("/actions/workflows/run-sweep.yml/runs?" + params)
        for r in pg["workflow_runs"]
        if r["created_at"] <= p["merged_at"]
    ]
    return dict(pr=pr, commits=commits, comments=comments, branch_runs=runs)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        result = dict(
            zip(
                [2448, 2528, 2487, 2576, 3951],
                pool.map(read, [2448, 2528, 2487, 2576, 3951]),
            )
        )
    (D / "prs.json").write_text(json.dumps(result, indent=2) + "\n")
    for n, doc in result.items():
        print(
            n,
            len(doc["branch_runs"]),
            [r["id"] for r in doc["branch_runs"] if r["conclusion"] == "success"][:3],
        )
