"""Check the fixed default branch commits. With --online compare remote HEAD too."""

import json, subprocess, sys, datetime
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
pins = {
    "InferenceX": ("main", "86b4838bee9107d22b839914aee3bf01a3b823d7"),
    "agentx-harness": ("master", "18015a2d77a6077bee9750c6929a889d52c7df54"),
    "InferenceX-app": ("main", "3aa13aded9b8636c8c1ef3594f8a75303415ee7f"),
}
snapshot = {}
for repo, (branch, commit) in pins.items():

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", root / repo, *args], text=True
        ).strip()

    shas = git("show", "-s", "--format=%H%n%T%n%cI", commit).splitlines()
    assert shas[0] == commit
    data = dict(
        default_branch=branch,
        commit=commit,
        tree=shas[1],
        committed_at=shas[2],
        source="https://github.com/SemiAnalysisAI/" + repo + "/tree/" + commit,
    )
    if "--online" in sys.argv:
        ref = git("ls-remote", "--symref", "origin", "HEAD")
        assert ref.splitlines() == [
            "ref: refs/heads/" + branch + "\tHEAD",
            commit + "\tHEAD",
        ], (repo, ref)
        data.update(
            remote_response=ref,
            observed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )
    else:
        raw = json.loads((here / "versions.json").read_text())[repo]
        assert all(raw[k] == v for k, v in data.items())
    snapshot[repo] = data
print(json.dumps(snapshot, indent=2))
