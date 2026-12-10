"""Inventory source artifacts for unpinned historical commands, and check live availability."""

from collect import D, G, BUCKET, get, url
from collect_reuse import slim, get as gh
from concurrent.futures import ThreadPoolExecutor
import json


def load(p):
    return json.loads(p.read_bytes())


prs = load(D / "prs.json")
runs = {}
required = [31141585420, 31229823255, 31558297538, 31765309673, 38451594384]
for x in prs.values():
    for r in x["branch_runs"]:
        if r["id"] in required or (
            x["comments"][0]["body"].strip() == "/reuse-sweep-run"
            and r["conclusion"] == "success"
            and r["head_sha"] in [k["sha"] for k in x["commits"]]
        ):
            runs[str(r["id"])] = r


def query(item):
    rid, r = item
    names = (
        get(
            G + "storage/v1/b/" + BUCKET + "/o",
            params={
                "prefix": r["created_at"][:10] + "/",
                "matchGlob": "**/*_" + rid + "/artifacts/artifacts_metadata.json",
                "fields": "items(name,generation)",
            },
        )
        .json()
        .get("items", [])
    )
    if names:
        address = url(names[0])
        archive = get(address).json()
    else:
        archive = []
        address = None
    live = [
        a
        for page in gh("/actions/runs/" + rid + "/artifacts?per_page=100")
        for a in page["artifacts"]
    ]
    return rid, {
        "url": address,
        "archive": [slim(a, "id name expired") for a in archive],
        "live": [slim(a, "id name expired") for a in live],
    }


with ThreadPoolExecutor(4) as pool:
    ds = dict(pool.map(query, runs.items()))
(D / "reuse-inputs.json").write_text(json.dumps(ds, indent=2) + "\n")
print([(k, len(x["archive"]), len(x["live"])) for k, x in ds.items()])
