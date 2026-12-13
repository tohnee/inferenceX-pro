"""Build standalone Pro patches and check every official blob using local upstream histories."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
META = json.loads((HERE / "upstreams.json").read_bytes())


def index(data):
    result = {}
    for line in data.split(b"\0"):
        if line:
            meta, name = line.split(b"\t", 1)
            mode, oid, stage = meta.split()
            if stage != b"0":
                raise ValueError(name)
            if mode != b"160000":
                result[os.fsdecode(name)] = (mode, oid)
    return result


def verify(cache, build):
    staged = index(subprocess.check_output(["git", "ls-files", "-s", "-z"], cwd=ROOT))
    assembled = {}
    for key, item in META["sources"].items():
        prefix = item["path"] + "/"
        donor = cache / item["path"]
        source = ROOT / item["path"]
        gitdir = subprocess.check_output(
            ["git", "-C", donor, "rev-parse", "--absolute-git-dir"], text=True
        ).strip()
        with tempfile.TemporaryDirectory() as d:
            env = {
                **os.environ,
                "GIT_DIR": gitdir,
                "GIT_WORK_TREE": str(source),
                "GIT_INDEX_FILE": d + "/i",
                "GIT_OBJECT_DIRECTORY": d + "/objects",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(Path(gitdir) / "objects"),
            }
            Path(d + "/objects").mkdir()

            def git(*args):
                return subprocess.check_output(["git", *args], env=env, cwd=source)

            git("read-tree", item["head"])
            upstream = index(git("ls-files", "-s", "-z"))
            if len(upstream) != item["files"]:
                raise ValueError(key)
            differences = {
                a["path"].removeprefix(prefix): a
                for a in META["overlays"]
                if a["path"].startswith(prefix)
            }
            if differences:
                patch = HERE / "patches" / (key + ".patch")
                if build:
                    patch.parent.mkdir(exist_ok=True)
                    new = [n for n in differences if n not in upstream]
                    if new:
                        git("add", "-N", "-f", "--", *new)
                    patch.write_bytes(
                        git(
                            "diff",
                            "--no-ext-diff",
                            "--no-textconv",
                            "--binary",
                            "--full-index",
                            "--no-renames",
                            item["head"],
                            "--",
                            *sorted(differences),
                        )
                    )
                    git("read-tree", "--reset", item["head"])
                git("apply", "--cached", "--whitespace=nowarn", str(patch))
            result = index(git("ls-files", "-s", "-z"))
            actual = {
                p
                for p in upstream.keys() | result.keys()
                if upstream.get(p) != result.get(p)
            }
            if actual != differences.keys():
                raise ValueError(actual ^ differences.keys())
            for p, over in differences.items():
                orig = upstream[p][1].decode() if p in upstream else None
                if orig != over["upstream"] or result[p][1].decode() != over["pro"]:
                    raise ValueError(p)
            assembled.update({prefix + name: v for name, v in result.items()})
            print(
                key,
                item["head"],
                len(upstream),
                "upstream files",
                len(actual),
                "Pro differences",
            )
    trees = {p: v for p, v in staged.items() if p.split("/")[0] in META["sources"]}
    if trees != assembled:
        raise ValueError(
            sorted(
                p
                for p in trees.keys() | assembled.keys()
                if trees.get(p) != assembled.get(p)
            )[:10]
        )
    print("Verified all", len(trees), "paths, modes and Git object IDs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-cache", type=Path, required=True)
    parser.add_argument(
        "--build", action="store_true", help="regenerate patches before verification"
    )
    args = parser.parse_args()
    verify(args.source_cache.resolve(), args.build)
