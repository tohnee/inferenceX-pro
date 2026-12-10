"""Execute the current approved-source resolver and the dispatch JS locally. No permissions mocked or external writes."""

import json, subprocess, tempfile, sys, textwrap, os
from pathlib import Path
from unittest.mock import patch

D = Path(__file__).resolve().parent
I = D.parents[2] / "InferenceX"
pin = "86b4838bee9107d22b839914aee3bf01a3b823d7"
expected = {
    "2448": (31141585420, 31232842323),
    "2528": (31229823255, 31283264306),
    "2487": (31558297538, 31605973416),
    "2576": (31765309673, 32208849279),
    "3951": (38451594384, 38788276037),
}


def load(f):
    return json.loads((D / f).read_text())


arts = load("reuse-inputs.json")


def git(*args):
    return subprocess.check_output(["git", "-C", I, *args])


def dispatch(r, m):
    yml = git("show", pin + ":.github/workflows/merge-ingest.yml").decode()
    script = (
        yml.split("- name: Trigger database ingest", 1)[1]
        .split("script: |\n", 1)[1]
        .split("\n\n", 1)[0]
        .rstrip()
    )
    local = "const github={rest:{repos:{createDispatchEvent:async req=>console.log(JSON.stringify(req))}}};\n"
    env = dict(
        PATH=os.environ["PATH"],
        AGENTIC="true",
        SOURCE_RUN_ID=str(r),
        MERGE_RUN_ID=str(m),
        APP_REPO="SemiAnalysisAI/InferenceX-app",
    )
    return json.loads(
        subprocess.check_output(["bun", "-e", local + textwrap.dedent(script)], env=env)
    )


def check(n, info):
    from infx.workflows import reuse

    rid, merge = expected[n]
    comment = info["comments"][0]
    recognized, pinned = reuse.parse_reuse_command(comment["body"])
    assert recognized
    out = dict(
        source=rid,
        merge=merge,
        comment=comment["html_url"],
        command=comment["body"],
        pinned=pinned,
    )
    for gate in ("archive", "live", "empty", "incompatible_label", "success_only"):
        calls = []

        def api(repo, path, token):
            assert path == f"/actions/runs/{rid}"
            return next(x for x in info["branch_runs"] if x["id"] == rid)

        def pages(repo, path, token, *args):
            if path == f"/pulls/{n}/commits":
                return info["commits"]
            if path.startswith("/actions/workflows/"):
                return info["branch_runs"]
            if path.endswith("/artifacts"):
                runid = path.split("/")[-2]
                calls.append(runid)
                return (
                    []
                    if gate == "empty"
                    else arts[runid]["live" if gate == "live" else "archive"]
                )
            raise ValueError(path)

        p = info["pr"].copy()
        if gate == "incompatible_label":
            p["labels"] = [{"name": "agentx-fast"}]
        args = ("SemiAnalysisAI/InferenceX", "run-sweep.yml")
        with (
            patch.object(reuse.github, "api", api),
            patch.object(reuse.github, "paginate", pages),
        ):
            try:
                if gate == "success_only":
                    r = api(None, "/actions/runs/" + str(rid), None)
                    reuse.validate_reusable_run(*args, r, "offline", allow_failed=False)
                else:
                    r = reuse.resolve_reusable_run(*args, int(n), p, "offline", pinned)
                result = dict(pass_gate=True, run=r["id"], conclusion=r["conclusion"])
            except RuntimeError as e:
                result = dict(pass_gate=False, error=str(e))
        out[gate] = {**result, "inspected_runs": calls}
    assert out["archive"].get("run") == rid, out
    assert not out["empty"]["pass_gate"] and not out["incompatible_label"]["pass_gate"]
    out["dispatch"] = dispatch(rid, merge)
    assert out["dispatch"]["client_payload"]["database-target"] == "production"
    return out


with tempfile.TemporaryDirectory() as t:
    ar = git("archive", pin, "inferencex-e2e/infx")
    subprocess.run(["tar", "-xf", "-", "-C", t], input=ar, check=True)
    sys.path.insert(0, t + "/inferencex-e2e")
    print(
        json.dumps(
            {n: check(n, info) for n, info in load("prs.json").items()}, indent=2
        )
    )
