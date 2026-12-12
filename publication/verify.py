#!/usr/bin/env python3
"""Verify the SHA-256 and type of every regular file and symbolic link in the release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "publication/files.jsonl"
PREFIX = "inferenceX-pro/"
CHECKOUT_DELTA = "publication/checkout-delta.jsonl"
RELEASE_MANIFEST_SHA256 = "fbd32bd0552ec81a5da90ebb33721eed74fb1b49af3811f19d5d52ef416c2312"

def digest(stream):
    result = hashlib.sha256()
    while chunk := stream.read(1 << 20):
        result.update(chunk)
    return result.hexdigest()

def entries(raw):
    return [json.loads(line) for line in raw.splitlines() if line]

def checkout_entries(raw, delta):
    """Apply a file-only checkout delta to the fixed release manifest."""
    if hashlib.sha256(raw).hexdigest() != RELEASE_MANIFEST_SHA256:
        raise ValueError("The checkout delta requires the original release manifest.")
    files = {item["path"]: item for item in entries(raw)}
    seen = set()
    for item in entries(delta):
        name = item["path"]
        path = Path(name)
        original = files.get(name)
        if not name or name in seen or path.is_absolute() or ".." in path.parts or path.as_posix() != name:
            raise ValueError(f"Invalid or repeated checkout path: {name}")
        if item["git"] is not True or item["type"] != "file" or name in {MANIFEST, CHECKOUT_DELTA}:
            raise ValueError(f"Expected a regular checkout file: {name}")
        if original and (not original["git"] or original["type"] != "file"):
            raise ValueError(f"Cannot replace archived data or a link: {name}")
        if item["base_sha256"] != (original["sha256"] if original else None):
            raise ValueError(f"Incorrect base digest for {name}")
        seen.add(name)
        files[name] = item
    return list(files.values())

def unpacked(root, checkout):
    raw = (root / MANIFEST).read_bytes()
    delta = root / CHECKOUT_DELTA
    manifest = checkout_entries(raw, delta.read_bytes()) if checkout and delta.exists() else entries(raw)
    for item in manifest:
        if checkout and not item["git"]:
            continue
        path = root / item["path"]
        if item["type"] == "symlink":
            if not path.is_symlink():
                raise ValueError(f"Expected a symlink: {path}")
            actual = hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
        else:
            if path.is_symlink() or not path.is_file() or path.stat().st_size != item["size"]:
                raise ValueError(f"Missing or wrong file: {path}")
            with path.open("rb") as stream:
                actual = digest(stream)
        if actual != item["sha256"]:
            raise ValueError(f"Content mismatch: {path}")
    return sum(not checkout or i["git"] for i in manifest)

def zipped(path, reference=None):
    with zipfile.ZipFile(path) as archive:
        raw = archive.read(PREFIX + MANIFEST)
        if reference is not None and raw != reference:
            raise ValueError("The ZIP manifest differs from the reference checkout.")
        items = entries(raw)
        listed = [i.filename for i in archive.infolist() if not i.is_dir()]
        wanted = {PREFIX + i["path"] for i in items} | {PREFIX + MANIFEST}
        if len(set(listed)) != len(listed) or set(listed) != wanted:
            raise ValueError("ZIP file list differs from its manifest.")
        for item in items:
            info = archive.getinfo(PREFIX + item["path"])
            mode = info.external_attr >> 16
            expected_type = stat.S_ISLNK(mode) if item["type"] == "symlink" else stat.S_ISREG(mode)
            if not expected_type or (mode & 0o777) != int(item["mode"], 8) or info.file_size != item["size"]:
                raise ValueError(f"ZIP metadata mismatch: {info.filename}")
            with archive.open(info) as stream:
                if digest(stream) != item["sha256"]:
                    raise ValueError(f"ZIP content mismatch: {info.filename}")
        return len(items)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--zip", type=Path, help="Verify the complete download without extracting it")
    group.add_argument("--checkout", action="store_true", help="Check files included in the browsable Git checkout")
    p.add_argument("--root", type=Path, default=ROOT, help="Path to the extracted project or Git checkout")
    args = p.parse_args()
    actual = zipped(args.zip, (args.root / MANIFEST).read_bytes()) if args.zip else unpacked(args.root, args.checkout)
    print(f"Verified {actual:,} manifest entries.")
