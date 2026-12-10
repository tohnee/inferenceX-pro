"""Retrieve complete August run bundles from the project's GCS archive. Read only."""

import json, hashlib, base64, urllib.parse, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

D = Path(__file__).resolve().parent
C = D.parent
OLD = C.parent / "agentx-validity-history"
BUCKET = "inferencemax-gha-backup"
G = "https://storage.googleapis.com/"
local = threading.local()


def get(url, **kw):
    if not hasattr(local, "s"):
        local.s = requests.Session()
    for i in range(5):
        try:
            r = local.s.get(url, timeout=(12, 80), **kw)
            r.raise_for_status()
            return r
        except requests.exceptions.RequestException:
            if i == 4:
                raise
            time.sleep(i + 1)


def url(obj):
    return (
        G
        + BUCKET
        + "/"
        + urllib.parse.quote(obj["name"])
        + "?generation="
        + obj["generation"]
    )


def collect(run):
    rid = run["id"]
    s = get(
        G + "storage/v1/b/" + BUCKET + "/o",
        params={
            "prefix": run["created_at"][:10] + "/",
            "matchGlob": "**/*_" + str(rid) + "/**",
            "fields": "items(name,generation,md5Hash,size),nextPageToken",
        },
    ).json()
    assert not s.get("nextPageToken")
    items = {i["name"].split("/")[-1]: i for i in s["items"]}
    r = get(url(items["metadata.json"])).json()
    assert r["id"] == rid
    arts = get(url(items["artifacts_metadata.json"])).json()
    for a in arts:
        n = a["name"] + "_" + str(a["id"]) + ".zip"
        o = items.get(n)
        assert o and int(o["size"]) == a["size_in_bytes"], n
        a["backup_url"] = url(o)
        a["md5Hash"] = o["md5Hash"]
    return str(rid), dict(
        metadata=r,
        artifacts=arts,
        meta_url=url(items["metadata.json"]),
        inventory_url=url(items["artifacts_metadata.json"]),
    )


def archive(id):
    n = str(id) + ".zip"
    for f in [
        OLD / "publication/439242" / n,
        OLD / "matching/siblings" / n,
        C / "upstream/archives" / n,
    ]:
        if f.exists():
            return f
    return D / "archives" / n


def down(a):
    p = archive(a["id"])
    buf = p.read_bytes() if p.exists() else get(a["backup_url"]).content
    assert base64.b64encode(hashlib.md5(buf).digest()).decode() == a["md5Hash"]
    assert "sha256:" + hashlib.sha256(buf).hexdigest() == a["digest"]
    if not p.exists():
        p.write_bytes(buf)


def main():
    (D / "archives").mkdir(exist_ok=True)
    p = D / "inventory.json"
    with ThreadPoolExecutor(8) as pool:
        if p.exists():
            inv = json.loads(p.read_text())
        else:
            traces = json.loads((OLD / "audit/trace.json").read_text())
            runs = [
                x
                for t in traces
                for x in [t["source"], t["production_dispatches"][0]["merge"]]
            ]
            inv = dict(pool.map(collect, runs))
            p.write_text(json.dumps(inv, indent=2) + "\n")
        arts = [a for r in inv.values() for a in r["artifacts"]]
        print(len(arts), sum(a["size_in_bytes"] for a in arts), flush=True)
        for i, _ in enumerate(pool.map(down, arts)):
            if not i % 15:
                print(i, flush=True)


if __name__ == "__main__":
    main()
