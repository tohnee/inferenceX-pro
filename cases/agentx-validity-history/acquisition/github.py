"""Public InferenceX run artifact catalog and selective ZIP summary reader.
Python 3.11+, httpx, authenticated gh (normal Actions read). No credentials or signed URLs in saved output.
"""

import json, gzip, sys, subprocess, re, io, os, time, random, hashlib, threading, zipfile, zlib, struct, datetime as dt, concurrent.futures as cf, argparse, collections, urllib.parse
from pathlib import Path
import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = "https://api.github.com/repos/SemiAnalysisAI/InferenceX/actions/"


class Error(Exception):
    pass


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def dump(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=False).encode()


def rows(path):
    if not path.exists():
        return
    with (gzip.open if path.suffix == ".gz" else open)(path, "rb") as f:
        try:
            for l in f:
                if l.strip():
                    yield json.loads(l)
        except EOFError:
            pass


def headers():
    token = (
        subprocess.check_output(
            ["gh", "auth", "token", "--hostname", "github.com"],
            stderr=subprocess.DEVNULL,
        )
        .decode()
        .strip()
    )
    return {
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28",
        "Accept": "application/vnd.github+json",
    }


auth = None
client = httpx.Client(
    timeout=30,
    follow_redirects=False,
    limits=httpx.Limits(
        max_connections=24, max_keepalive_connections=24, keepalive_expiry=60
    ),
)
lock = threading.Lock()
after = 0


def api(path):
    global after
    for i in range(4):
        with lock:
            delay = max(0, after - time.time())
            after = max(after, time.time()) + 0.23
        if delay:
            time.sleep(delay)
        res = client.get(BASE + path, headers=auth)
        if res.status_code in (403, 429) and (
            "rate limit" in res.text.lower() or "retry-after" in res.headers
        ):
            reset = (
                float(res.headers.get("x-ratelimit-reset", "0"))
                if res.headers.get("x-ratelimit-remaining") == "0"
                else 0
            )
            with lock:
                after = max(
                    after,
                    reset + 2,
                    time.time() + float(res.headers.get("retry-after", "60")),
                )
            continue
        if res.status_code in (200, 302):
            return res
        raise Error("github_http_" + str(res.status_code))
    raise Error("github_rate_limited")


def run_ids(since):
    ids = set()
    for r in rows(ROOT / "population/points.jsonl"):
        if str(r["date"]) < since:
            continue
        m = re.search(
            r"/SemiAnalysisAI/InferenceX/actions/runs/(\d+)",
            r.get("run_url") or "",
            re.I,
        )
        if m:
            ids.add(int(m[1]))
    return ids


def catalog(run):
    file = HERE / "runs" / f"{run}.json.gz"
    if file.exists():
        return
    arts = []
    for n in range(1, 101):
        j = api(f"runs/{run}/artifacts?per_page=100&page={n}").json()
        arts.extend(j["artifacts"])
        if len(arts) >= j["total_count"]:
            break
    assert len(set(a["id"] for a in arts)) == len(arts) == j["total_count"]
    tmp = file.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(dump(arts), compresslevel=4))
    tmp.replace(file)


def batch_catalog(since, workers, runs):
    folder = HERE / "runs"
    folder.mkdir(exist_ok=True)
    ids = runs if runs is not None else run_ids(since)
    ids = sorted(
        [x for x in ids if not (folder / f"{x}.json.gz").exists()], reverse=True
    )
    print("runs needed", len(ids), flush=True)
    with cf.ThreadPoolExecutor(workers) as pool:
        fut = {pool.submit(catalog, r): r for r in ids}
        for n, f in enumerate(cf.as_completed(fut), 1):
            try:
                f.result()
            except Exception as e:
                print("catalog error", fut[f], err(e), flush=True)
            if n % 50 == 0:
                print(n, flush=True)


def err(e):
    return str(e) if isinstance(e, Error) else type(e).__name__


if __name__ == "__main__" and sys.argv[1] == "catalog":
    auth = headers()
    batch_catalog(
        sys.argv[2] if len(sys.argv) > 2 else "",
        5,
        None
        if len(sys.argv) < 4
        else set(map(int, Path(sys.argv[3]).read_text().split())),
    )


class Remote(io.RawIOBase):
    def __init__(self, a):
        self.size = a["size_in_bytes"]
        self.pos = 0
        self.cache = []
        res = api("artifacts/" + str(a["id"]) + "/zip")
        if res.status_code != 302:
            raise Error("expected_download_redirect")
        self.url = res.headers["location"]
        if not self.url.startswith("https://"):
            raise Error("non_https")
        self.fetch(max(0, self.size - 16384), self.size)

    def fetch(self, start, end):
        if end - start > 4 * 1024 * 1024:
            raise Error("range_too_large")
        # Only the public download URL returned by the Actions API. Do not forward API auth.
        for i in range(3):
            try:
                with client.stream(
                    "GET",
                    self.url,
                    headers={
                        "Range": f"bytes={start}-{end - 1}",
                        "Accept-Encoding": "identity",
                    },
                ) as r:
                    if r.status_code != 206:
                        raise Error("storage_http_" + str(r.status_code))
                    if (
                        r.headers.get("Content-Range", "")
                        != f"bytes {start}-{end - 1}/{self.size}"
                    ):
                        raise Error("content_range_mismatch")
                    data = r.read()
                if len(data) != end - start:
                    raise Error("truncated")
                self.cache.append((start, end, data))
                return
            except (httpx.HTTPError, Error):
                if i == 2:
                    raise
                time.sleep(0.3 * (i + 1))

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def read(self, size=-1):
        start = self.pos
        end = self.size if size == -1 else min(self.size, start + size)
        if start >= end:
            return b""
        for lo, hi, body in self.cache:
            if lo <= start and end <= hi:
                self.pos = end
                return body[start - lo : end - lo]
        self.fetch(start, min(self.size, max(end, start + 24576)))
        return self.read(size)


def inspect(a):
    run = a["workflow_run"]["id"]
    ident = a["id"]
    bmk = a["name"].startswith("bmk_")
    d = dict(
        source="github",
        run_id=run,
        artifact_id=ident,
        artifact_name=a["name"],
        size=a["size_in_bytes"],
        url=a["archive_download_url"],
        archive_digest=a.get("digest"),
        created_at=a["created_at"],
        expires_at=a["expires_at"],
        captured_utc=utc(),
    )
    try:
        with zipfile.ZipFile(Remote(a)) as z:
            members = [
                f
                for f in z.namelist()
                if f.endswith("profile_export_aiperf.json")
                or bmk
                and f.endswith(".json")
            ]
            if not members:
                return [dict(d, status="member_missing", members=z.namelist())]
            out = []
            for name in members:
                raw = z.read(name)
                j = json.loads(raw)
                out.append(
                    dict(
                        d,
                        status="ok",
                        member=name,
                        member_sha256=hashlib.sha256(raw).hexdigest(),
                        summary=j,
                    )
                )
                if not bmk and j.get("metadata", {}).get("submission_valid") is False:
                    print(
                        "FALSE",
                        run,
                        ident,
                        j["metadata"].get("submission_invalid_reasons"),
                        flush=True,
                    )
            return out
    except Exception as e:
        return [dict(d, status="error", error=err(e))]


def allart():
    for f in sorted((HERE / "runs").glob("*.json.gz")):
        for a in json.loads(gzip.decompress(f.read_bytes())):
            yield a


def getlist(since, ids=None):
    for a in allart():
        if a["expired"]:
            continue
        if ids is not None:
            if a["id"] in ids:
                yield a
        elif a["created_at"] >= since and a["name"].startswith("agentic_"):
            yield a


def fetchbatch(since, workers, ids, outpath, limit):
    seen = {d["artifact_id"] for d in rows(outpath) if d["status"] != "error"}
    tasks = [a for a in getlist(since, ids) if a["id"] not in seen]
    random.Random(42).shuffle(tasks)
    if limit:
        tasks = tasks[:limit]
    print("needed", len(tasks), "already", len(seen), flush=True)
    t = time.monotonic()
    buf = []
    status = collections.Counter()
    with cf.ThreadPoolExecutor(workers) as pool:
        fut = [pool.submit(inspect, a) for a in tasks]
        for i, f in enumerate(cf.as_completed(fut), 1):
            for row in f.result():
                status[row.get("error") or row["status"]] += 1
                buf.append(dump(row))
            if i % 10 == 0 or i == len(fut):
                with outpath.open("ab") as h:
                    h.write(gzip.compress(b"\n".join(buf) + b"\n", compresslevel=3))
                buf = []
            if i % 50 == 0 or i == len(fut):
                print(i, round(time.monotonic() - t, 1), dict(status), flush=True)


if __name__ == "__main__" and sys.argv[1] == "fetch":
    p = argparse.ArgumentParser()
    p.add_argument("--ids", type=Path)
    p.add_argument("--since", default="")
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--out", type=Path, default=HERE / "summaries.jsonl.gz")
    p.add_argument("--limit", type=int)
    args = p.parse_args(sys.argv[2:])
    auth = headers()
    ids = None if args.ids is None else set(map(int, args.ids.read_text().split()))
    fetchbatch(args.since, args.workers, ids, args.out, args.limit)
