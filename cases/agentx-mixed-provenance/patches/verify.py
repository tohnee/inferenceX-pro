"""Verify that each standalone patch reconstructs the recorded Git tree from its base.
Git's index and all writes to the object store are isolated in a temporary directory.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CASE = HERE.parent
ROOT = CASE.parents[1]
PRIOR = CASE.parent / "agentx-current-replay"
MANIFEST = CASE / "versions.json"

def git(repo, *args, env=None):
    return subprocess.check_output(["git", "-C", repo, *args], text=True, env=env).strip()

def main():
    record = sys.argv[1:] == ["--record"]
    pins = json.loads((PRIOR / "versions.json").read_text())
    name='InferenceX-app'
    basefix=json.loads((CASE.parent/'agentx-validity-fix/versions.json').read_bytes())[name]
    pins={name:dict(commit=basefix['local_commit'],tree=basefix['patched_tree'],source='../agentx-validity-fix/versions.json')}
    sealed = {} if record else json.loads(MANIFEST.read_text())
    result = {}
    for name, src in pins.items():
        repo = ROOT / name
        base = src["commit"]
        start = git(repo, "rev-parse", f"{base}^{{tree}}")
        assert start == src["tree"]
        info = {"base_commit": base, "base_tree": start, "base_source": src["source"]}
        result[name] = info
        patch = HERE / f"{name}.patch"
        if name == "agentx-harness":
            assert not patch.exists()
            continue
        if record:
            local = CASE / "worktrees" / name
            commit = git(local, "rev-parse", "HEAD")
            tree = git(local, "rev-parse", "HEAD^{tree}")
            assert git(local, "rev-parse", "HEAD^") == base
            assert not git(local, "status", "--porcelain")
        else:
            commit = sealed[name]["local_commit"]
            tree = sealed[name]["patched_tree"]
        alt = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "objects")
        with tempfile.TemporaryDirectory() as tmp:
            objects = Path(tmp) / "objects"
            objects.mkdir()
            env = {**os.environ, "GIT_INDEX_FILE": f"{tmp}/index",
                   "GIT_OBJECT_DIRECTORY": str(objects),
                   "GIT_ALTERNATE_OBJECT_DIRECTORIES": alt}
            git(repo, "read-tree", base, env=env)
            git(repo, "apply", "--cached", "--check", "--whitespace=error", patch, env=env)
            git(repo, "apply", "--cached", patch, env=env)
            built = git(repo, "write-tree", env=env)
            assert built == tree, (name,built,tree)
            files = git(repo, "diff", "--name-only", start, built, env=env).splitlines()
        info.update(local_commit=commit,patched_tree=tree,files=files,
                    patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest())
        print(f"{name} {base[:10]} + {patch.name} => verified tree {tree[:10]}")
    if record: MANIFEST.write_text(json.dumps(result,indent=2)+"\n")
    else: assert result == sealed
if __name__=="__main__": main()
