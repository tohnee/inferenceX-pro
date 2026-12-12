"""Verify the original ZIPs, optionally re-download, extract a fixed set of members."""
import argparse
import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import urllib.request
import zipfile

CASE = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((CASE / "evidence/artifacts.json").read_text())
MEMBERS = {"profile_export.jsonl", "server_metrics_export.json", "server_metrics_export.csv",
           "profile_export_aiperf.json", "benchmark_command.txt", "aiperf.log", "benchmark.log"}

def extract(work, point, kind, refetch):
    spec = MANIFEST[point][kind]
    archive = CASE / "inputs" / f"{point}-{kind}.zip"
    if not refetch and not archive.is_file():
        raise FileNotFoundError(f"Missing {archive}. Restore the Release or explicitly use --refetch.")
    if refetch:
        archive.parent.mkdir(exist_ok=True)
        part = archive.with_suffix(".part")
        try:
            with urllib.request.urlopen(spec["url"], timeout=180) as src, part.open("wb") as out:
                shutil.copyfileobj(src, out)
            verify(part, spec)
            os.replace(part, archive)
        finally:
            part.unlink(missing_ok=True)
    verify(archive, spec)
    hashes = {}
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            name = Path(entry.filename).name
            if kind == "aggregate":
                assert len(z.infolist()) == 1 and name.endswith(".json")
                name = "aggregate.json"
            if name not in MEMBERS and name != "aggregate.json":
                continue
            dest = work / point / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            h = hashlib.sha256()
            with z.open(entry) as src, dest.open("wb") as out:
                while buf := src.read(2**20):
                    h.update(buf)
                    out.write(buf)
            hashes[name] = {"member": entry.filename, "bytes": entry.file_size, "sha256": h.hexdigest()}
    assert set(hashes) == ({"aggregate.json"} if kind == "aggregate" else MEMBERS)
    return point, kind, {"zip_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "files": hashes}

def verify(archive, spec):
    data = archive.read_bytes()
    assert len(data) == spec["size"]
    assert base64.b64encode(hashlib.md5(data).digest()).decode() == spec["md5Hash"]

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--refetch", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    manifest = {}
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(extract, a.work, i, k, a.refetch) for i in MANIFEST for k in MANIFEST[i]]
        for job in jobs:
            i, k, data = job.result()
            manifest.setdefault(i, {})[k] = data
    a.out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
