#!/usr/bin/env python3
"""Attach the recorded Git histories to an extracted snapshot without checking out files."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
META = json.loads((HERE / "sources.json").read_text())

def git(repo, *args, **kwargs):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, **kwargs)

def revision(repo, name):
    return git(repo, "rev-parse", name, stdout=subprocess.PIPE, text=True).stdout.strip()

def has_object(repo, sha):
    return subprocess.run(["git", "-C", str(repo), "cat-file", "-e", sha + "^{commit}"],
                          stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL).returncode == 0

def restore(item, cached):
    dest = ROOT / item["path"]
    spec = META["repositories"][item["source"]]
    if not dest.is_dir():
        raise ValueError(f"Missing snapshot directory: {dest}")
    if (dest / ".git").exists():
        if revision(dest, "HEAD") != item["head"]:
            raise ValueError(f"An existing checkout has a different HEAD: {dest}")
        print("Present", item["path"], flush=True)
        return
    primary = ROOT / spec["cache_path"]
    if cached:
        donor = str(cached / spec["cache_path"])
    elif primary != dest and (primary / ".git").exists():
        donor = str(primary)
    else:
        donor = spec["url"]
    with tempfile.TemporaryDirectory(prefix="inferencex-git-", dir=dest.parent) as tmp:
        clone = Path(tmp) / "repo"
        subprocess.run(["git", "clone", "--quiet", "--no-checkout", donor, str(clone)], check=True)
        # Historical pins can be older than the current tip or live only in a local branch.
        for sha in [spec["historic_tip"], *spec.get("prerequisites", [])]:
            if not has_object(clone, sha):
                git(clone, "fetch", "--quiet", donor, sha)
        if "bundle" in spec:
            bundle = str(HERE / spec["bundle"])
            if any(not has_object(clone, sha) for sha in spec["branches"].values()):
                # Fetch to a separate namespace so the clone's currently checked-out branch is safe.
                git(clone, "fetch", "--quiet", bundle, "+refs/heads/*:refs/inferencex-publication/*")
            for ref, sha in spec["branches"].items():
                git(clone, "update-ref", ref, sha)
        if not has_object(clone, item["head"]):
            git(clone, "fetch", "--quiet", donor, item["head"])
        if item["branch"]:
            ref = "refs/heads/" + item["branch"]
            git(clone, "update-ref", ref, item["head"])
            git(clone, "symbolic-ref", "HEAD", ref)
        else:
            git(clone, "update-ref", "--no-deref", "HEAD", item["head"])
        git(clone, "read-tree", "--reset", item["head"])
        git(clone, "remote", "set-url", "origin", spec["url"])
        if revision(clone, "HEAD") != item["head"]:
            raise ValueError(f"Failed to restore {item['path']}")
        os.rename(clone / ".git", dest / ".git")
        print("Restored", item["path"], item["head"], flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-cache", type=Path, help="Existing copies of the five upstream repositories in the same directory layout")
    args = parser.parse_args()
    cache = args.source_cache.resolve() if args.source_cache else None
    for checkout in META["checkouts"]:
        restore(checkout, cache)
