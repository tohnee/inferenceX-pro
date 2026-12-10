"""Compare raw ZIP/TAR logs, capped DB text and Brotli-decoded blocks, no persistent extraction."""

import hashlib
import json
import os
import subprocess
import tarfile
import zipfile
from functools import lru_cache
from pathlib import Path, PurePosixPath

LIMIT = 32 * 1024 * 1024
ARCHIVES = Path(__file__).resolve().parents[2] / "agentx-history-correction"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def marker(size, h, t):
    mib = lambda b: f"{b / (1 << 20):.1f} MiB"
    return (
        f"\n\n[InferenceX ingest truncated this log: original {mib(size)} ({size} bytes) exceeds the {mib(LIMIT)} storage limit. Kept the first {mib(h)} and last {mib(t)}. The complete file is in the run's server-log artifact.]\n\n"
    ).encode()


def capped(b):
    n = len(b)
    if n <= LIMIT:
        return b.replace(b"\x00", b"")
    budget = LIMIT - len(marker(n, n, n))
    head = b[: budget // 2].replace(b"\x00", b"")
    tail = b[-(budget - budget // 2) :].replace(b"\x00", b"")
    i = head.rfind(b"\n")
    j = tail.find(b"\n")
    # This single large file has complete nearby line breaks on both ends.
    assert i != -1 and len(head) - i <= 65536 and 0 <= j < 65536
    head = head[: i + 1]
    tail = tail[j + 1 :]
    return head + marker(n, len(head), len(tail)) + tail


@lru_cache(maxsize=3)
def info(point):
    items = json.loads((ARCHIVES / "seed/expected.json").read_bytes())
    b = next(
        x for x in items if x["role"] == "replacement" and str(x["point_id"]) == point
    )
    expected = json.loads((Path(__file__).parent / "expected.json").read_bytes())[point]
    want = {name: v[-1] for name, v in expected["fingerprint_bundle"][-1]}
    path = ARCHIVES / b["server_logs_zip_path"]
    assert sha(path.read_bytes()) == b["server_logs_zip_sha256"]
    logs = {}

    def add(n, data):
        raw = sha(data)
        assert raw == want[n]
        cut = capped(data)
        if n.endswith("/recipe.lock.yaml"):
            src = Path(os.environ["WORK"]) / "app/packages/db/src/etl/log-redaction.ts"
            if (
                sha(src.read_bytes())
                != "a814cf77667ca8667b888e9a1a6d4e1dcda15bc9e0cf829a70ddb073ee0a46ba"
            ):
                raise ValueError("redaction version changed")
            script = f"import {{redactText}} from {json.dumps(str(src))};process.stdout.write(redactText(await Bun.stdin.text()))"
            cut = subprocess.check_output(
                ["bun", "--no-install", "-e", script], input=cut
            )
        logs[n] = {
            "raw_sha256": raw,
            "raw_bytes": len(data),
            "stored_sha256": sha(cut),
            "stored_bytes": len(cut),
        }

    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n in want:
                add(n, z.read(n))
            if n == "srt-single-node-logs.tar.gz":
                with z.open(n) as f, tarfile.open(fileobj=f, mode="r|gz") as tar:
                    for member in tar:
                        key = str(PurePosixPath("srt-single-node-logs") / member.name)
                        if key in want:
                            with tar.extractfile(member) as src:
                                add(key, src.read())
    assert logs.keys() == want.keys()
    if (
        logs
        != json.loads((Path(__file__).parent / "log-attachments.json").read_bytes())[
            point
        ]
    ):
        raise ValueError(point + ": log catalog mismatch")
    return logs


def verify_blocks(sql, id_, want):
    data = sql(f"""select json_object_agg(file_name, blocks) from
        (select file_name, json_agg(encode(data,'hex') order by block_index) blocks
        from server_log_blocks where server_log_id={int(id_)} group by file_name) s""")
    js = """import {brotliDecompressSync} from 'node:zlib';import {createHash} from 'node:crypto';
const data=JSON.parse(await Bun.stdin.text());const out={};for (const [k,v] of Object.entries(data)){
const h=createHash('sha256');for(const b of v)h.update(brotliDecompressSync(Buffer.from(b,'hex')));out[k]=h.digest('hex')}
console.log(JSON.stringify(out));"""
    assert data, "missing log blocks"
    digest = json.loads(
        subprocess.check_output(
            ["bun", "-e", js], input=data if isinstance(data, bytes) else data.encode()
        )
    )
    if digest != want:
        raise ValueError("stored log block mismatch")


def verify(sql, p, id_, stored):
    want = {n: s["stored_sha256"] for n, s in info(p).items()}
    if want != stored:
        raise ValueError(p + ": auxiliary log mismatch")
    verify_blocks(sql, id_, want)
