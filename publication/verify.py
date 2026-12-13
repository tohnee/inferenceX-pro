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


def digest(stream):
    result = hashlib.sha256()
    while chunk := stream.read(1 << 20):
        result.update(chunk)
    return result.hexdigest()


def entries(raw):
    return [json.loads(line) for line in raw.splitlines() if line]


def unpacked(root, checkout):
    raw = (root / MANIFEST).read_bytes()
    manifest = entries(raw)
    for item in manifest:
        if checkout and not item["git"]:
            continue
        path = root / item["path"]
        if item["type"] == "symlink":
            if not path.is_symlink():
                raise ValueError(f"Expected a symlink: {path}")
            actual = hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest()
        else:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_size != item["size"]
            ):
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
            expected_type = (
                stat.S_ISLNK(mode) if item["type"] == "symlink" else stat.S_ISREG(mode)
            )
            if (
                not expected_type
                or (stat.S_ISLNK(mode) and not (mode & stat.S_IRUSR))
                or (mode & 0o777) != int(item["mode"], 8)
                or info.file_size != item["size"]
            ):
                raise ValueError(f"ZIP metadata mismatch: {info.filename}")
            with archive.open(info) as stream:
                if digest(stream) != item["sha256"]:
                    raise ValueError(f"ZIP content mismatch: {info.filename}")
        return len(items)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--zip", type=Path, help="Verify the complete download without extracting it"
    )
    group.add_argument(
        "--checkout",
        action="store_true",
        help="Check files included in the browsable Git checkout",
    )
    p.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="Path to the extracted project or Git checkout",
    )
    args = p.parse_args()
    actual = (
        zipped(args.zip, (args.root / MANIFEST).read_bytes())
        if args.zip
        else unpacked(args.root, args.checkout)
    )
    print(f"Verified {actual:,} manifest entries.")
