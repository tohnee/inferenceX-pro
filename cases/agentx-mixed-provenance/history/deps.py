"""Extract historical DB dependencies; validate local mini-lock package integrity against source lock."""

import json, re, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2] / "InferenceX-app"
PINS = {
    "439242": "4097c8c8cc39eee541da2aaeed59434d9638f05a",
    "440062": "28e8173332944b4b77869390ee883c4764eb6bf8",
    "445010": "b13806f86e03eeb7d5aa436463505c1b60e14c83",
}


def at(p, path):
    return subprocess.check_output(
        ["git", "-C", str(APP), "show", PINS[str(p)] + ":" + path]
    ).decode()


def ver(p):
    return json.loads(at(p, "package.json"))["packageManager"].removeprefix("bun@")


def bunpath(p):
    import shutil

    wanted = ver(p)
    got = Path.home() / ".cache/inferencex-replay" / ("bun-" + wanted) / "bun"
    if not got.is_file():
        got = Path(shutil.which("bun") or "/nonexistent")
    assert subprocess.check_output([str(got), "--version"]).decode().strip() == wanted
    return got


def packages(txt):
    return {
        m.group(1): (m.group(2), m.group(3))
        for m in re.finditer(
            r'^    "([^"]+)": \["([^"]+)", .*"(sha512-[^"]+)"\],?$', txt, re.M
        )
    }


def deps(p):
    names = json.loads(at(p, "packages/db/package.json"))["dependencies"]
    all_pkgs = packages(at(p, "bun.lock"))
    return {
        k: all_pkgs[k][0].rsplit("@", 1)[-1]
        for k, v in names.items()
        if not v.startswith("workspace:")
    }


def check(p):
    locked = set(packages(at(p, "bun.lock")).values())
    sub = packages((HERE / "lock" / p / "bun.lock").read_text())
    assert sub and all(v in locked for v in sub.values()), (
        p,
        [v[0] for v in sub.values() if v not in locked],
    )


if __name__ == "__main__":
    for p in PINS:
        d = HERE / "lock" / p
        d.mkdir(parents=True, exist_ok=True)
        (d / "package.json").write_text(
            json.dumps({"dependencies": deps(p)}, indent=2) + "\n"
        )
        subprocess.run(
            [
                str(bunpath(p)),
                "install",
                "--lockfile-only",
                "--ignore-scripts",
                "--registry",
                "https://registry.npmjs.org",
            ],
            cwd=d,
            check=True,
        )
        check(p)
