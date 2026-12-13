#!/usr/bin/env python3
"""Package the current Git index together with pinned, release-only artifacts. Python 3.11+."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "publication/files.jsonl"
PREFIX = "inferenceX-pro/"


def tracked():
    result = {}
    raw = subprocess.check_output(["git", "ls-files", "--stage", "-z"], cwd=ROOT)
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, oid, stage = meta.split()
        path = os.fsdecode(name)
        if path == MANIFEST:
            continue
        if stage != b"0" or mode not in (b"100644", b"100755", b"120000"):
            raise ValueError(path)
        # Git encodes only the symlink type. macOS enforces ZIP permission bits on readlink.
        unix_mode = 0o120755 if mode == b"120000" else int(mode, 8)
        result[path] = (unix_mode, oid.decode())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inputs", type=Path, required=True, help="extracted full release root"
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="new ZIP outside this checkout"
    )
    parser.add_argument(
        "--refresh", action="store_true", help="rebuild the manifest for a new version"
    )
    args = parser.parse_args()
    manifest = ROOT / MANIFEST
    pinned = {
        r["path"]: r
        for r in map(json.loads, manifest.read_bytes().splitlines())
        if not r["git"]
    }
    index = tracked()
    if len(pinned) != 90 or index.keys() & pinned.keys():
        raise ValueError("Unexpected artifact set")
    if args.out.resolve().is_relative_to(ROOT):
        raise ValueError("Choose an output path outside the checkout")
    rows = []

    # The fixed ZIP timestamp makes archives reproducible with the same Python/zlib.
    def add(path, mode, payload):
        zi = zipfile.ZipInfo(PREFIX + path, date_time=(2026, 12, 13, 0, 0, 0))
        zi.create_system = 3
        zi.external_attr = mode << 16
        archive.writestr(
            zi, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6
        )

    with zipfile.ZipFile(args.out, "x", allowZip64=True) as archive:
        for path in sorted(index.keys() | pinned.keys()):
            if path in pinned:
                item = pinned[path]
                source = args.inputs / path
                if source.is_symlink() or not source.resolve().is_relative_to(
                    args.inputs.resolve()
                ):
                    raise ValueError(path)
                data = source.read_bytes()
                mode = stat.S_IFREG | int(item["mode"], 8)
                if (
                    len(data) != item["size"]
                    or hashlib.sha256(data).hexdigest() != item["sha256"]
                ):
                    raise ValueError(f"Artifact changed: {path}")
            else:
                mode, expected = index[path]
                source = ROOT / path
                if source.is_symlink() != stat.S_ISLNK(mode):
                    raise ValueError(path)
                if source.is_symlink():
                    name = os.readlink(source)
                    if os.path.isabs(name) or not source.resolve().is_relative_to(ROOT):
                        raise ValueError(f"External symlink: {path}")
                    data = os.fsencode(name)
                else:
                    data = source.read_bytes()
                oid = hashlib.sha1(
                    b"blob " + str(len(data)).encode() + b"\0" + data
                ).hexdigest()
                if oid != expected:
                    raise ValueError(f"Unstaged content: {path}")
                item = dict(
                    path=path,
                    type="symlink" if stat.S_ISLNK(mode) else "file",
                    size=len(data),
                    mode=f"{mode & 0o777:04o}",
                    sha256=hashlib.sha256(data).hexdigest(),
                    git=True,
                )
            rows.append(item)
            add(path, mode, data)
        content = b"".join(
            (json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n").encode()
            for row in rows
        )
        if args.refresh:
            manifest.write_bytes(content)
        elif content != manifest.read_bytes():
            raise ValueError("Manifest differs from staged content")
        add(MANIFEST, 0o100644, content)
    with args.out.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    args.out.with_suffix(".zip.sha256").write_text(f"{digest}  {args.out.name}\n")
    print(
        "Entries",
        len(rows),
        "release-only",
        len(pinned),
        "bytes",
        args.out.stat().st_size,
        digest,
    )


if __name__ == "__main__":
    main()
