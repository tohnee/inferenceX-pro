"""Collect the public job metadata missing from the previous audit. Optional online refresh."""

import argparse, base64, hashlib, io, json, re, subprocess, urllib.parse, zipfile
from pathlib import Path

BASE = "https://storage.googleapis.com"


def get(url):
    return subprocess.check_output(
        ["curl", "-fsSL", "--max-time", "60", "--retry", "2", url]
    )


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def collect(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for rid, n in [(31141585420, 2), (31141585420, 3), (31765309673, 2)]:
        url = f"repos/SemiAnalysisAI/InferenceX/actions/runs/{rid}/attempts/{n}/jobs?per_page=100"
        data = json.loads(subprocess.check_output(["gh", "api", url]))
        assert len(data["jobs"]) == data["total_count"]
        keys = [
            "id",
            "name",
            "html_url",
            "conclusion",
            "run_attempt",
            "started_at",
            "completed_at",
        ]
        save(
            folder / f"{rid}-{n}.json",
            dict(
                url="https://api.github.com/" + url,
                jobs=[{k: j[k] for k in keys} for j in data["jobs"]],
            ),
        )
    api = (
        BASE
        + "/storage/v1/b/inferencemax-gha-backup/o?"
        + urllib.parse.urlencode(
            dict(
                prefix="2026-10-13/",
                matchGlob="**/*38451594384/logs_attempt_*.zip",
                fields="items(name,size,md5Hash,generation)",
            )
        )
    )
    entries = []
    for obj in json.loads(get(api))["items"]:
        url = (
            BASE
            + "/inferencemax-gha-backup/"
            + urllib.parse.quote(obj["name"])
            + "?generation="
            + obj["generation"]
        )
        data = get(url)
        assert base64.b64encode(hashlib.md5(data).digest()).decode() == obj["md5Hash"]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for member in z.namelist():
                if "/" in member or not member.endswith(".txt"):
                    continue
                lines = re.sub(
                    r"\x1b\[[0-9;]*m", "", z.read(member).decode()
                ).splitlines()
                found = [
                    (n, line)
                    for (n, line) in enumerate(lines, 1)
                    if re.search(
                        r"Artifact ID (11874035970|11874120780|11868038479|11868197219)\b",
                        line,
                    )
                ]
                if not found:
                    continue
                found.extend(
                    (n, line)
                    for (n, line) in enumerate(lines, 1)
                    if "Complete job name:" in line
                )
                entries.append(
                    dict(
                        archive=url,
                        source_md5=obj["md5Hash"],
                        sha256=hashlib.sha256(data).hexdigest(),
                        path=member,
                        attempt=int(re.search(r"attempt_(\d+)", url)[1]),
                        lines=found,
                    )
                )
    save(folder / "38451594384.json", entries)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    collect(ap.parse_args().out)
