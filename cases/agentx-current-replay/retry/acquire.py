"""Archive the exact GitHub inventory for source & merge. Validate every payload's SHA-256."""

import concurrent.futures
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

import requests

HERE = Path(__file__).resolve().parent
SRC = 38451594384
MERGE = 38788276037
REPO = "repos/SemiAnalysisAI/InferenceX"
bucket = "inferencemax-gha-backup"
store = HERE / "archives"
store.mkdir(exist_ok=True)


def gh(p):
    return subprocess.check_output(["gh", "api", p])


def catalog(run, date):
    pref = "https://storage.googleapis.com/storage/v1/b/" + bucket + "/o"
    url = "https://storage.googleapis.com/" + bucket + "/"
    params = dict(
        prefix=date + "/",
        fields="items(name,generation),nextPageToken",
        maxResults=1000,
        matchGlob=f"**/*_{run}/artifacts/*.zip",
    )
    out = {}
    while True:
        r = requests.get(pref, params=params, timeout=15)
        r.raise_for_status()
        page = r.json()
        for x in page.get("items", []):
            m = re.search(r"_(\d+).zip$", x["name"])
            if m:
                out[int(m[1])] = (
                    url + quote(x["name"], safe="/") + "?generation=" + x["generation"]
                )
        if not page.get("nextPageToken"):
            break
        params["pageToken"] = page["nextPageToken"]
    return out


def grab(x):
    dest = store / (str(x["id"]) + ".zip")
    if dest.exists():
        buf = dest.read_bytes()
    elif x["gcs"]:
        try:
            res = requests.get(x["gcs"], timeout=180)
            res.raise_for_status()
            buf = res.content
        except Exception:
            buf = gh(x["archive_download_url"])
    else:
        buf = gh(x["archive_download_url"])
    assert (
        len(buf) == x["size_in_bytes"]
        and hashlib.sha256(buf).hexdigest() == x["digest"].split(":")[1]
    ), x
    if not dest.exists():
        dest.write_bytes(buf)


def main():
    path = HERE / "inventory.json"
    if path.exists():
        src = json.loads(path.read_text())
    else:
        src = {
            "repository": {
                "full_name": "SemiAnalysisAI/InferenceX",
                "private": False,
                "visibility": "public",
            }
        }
        for run, date in [(SRC, "2026-10-13"), (MERGE, "2026-10-15")]:
            path_gh = REPO + f"/actions/runs/{run}"
            items = json.loads(gh(path_gh + "/artifacts?per_page=100"))
            assert items["total_count"] == len(items["artifacts"])
            links = catalog(run, date)
            run_data = json.loads(gh(path_gh))
            fields = "id name display_title run_attempt status conclusion head_branch head_sha head_commit event created_at updated_at run_started_at html_url path pull_requests run_number workflow_id".split()
            src[str(run)] = {
                "metadata": {k: run_data.get(k) for k in fields},
                "artifacts": [
                    {**a, "gcs": links.get(a["id"])} for a in items["artifacts"]
                ],
            }
        path.write_text(json.dumps(src, ensure_ascii=False, indent=2) + "\n")
    assets = src[str(SRC)]["artifacts"] + src[str(MERGE)]["artifacts"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as e:
        list(e.map(grab, sorted(assets, key=lambda x: x["size_in_bytes"])))
    print(
        f"Verified {len(assets)} exact uploads, {sum(a['size_in_bytes'] for a in assets)} bytes"
    )


if __name__ == "__main__":
    main()
