"""Seal the evidence and readers, or verify the pinned files without modifying them."""

import sys, hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
manifest = root / "SHA256SUMS"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


if sys.argv[1:] == ["--seal"]:
    paths = sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p != manifest
        and not any(
            k.startswith(".") or k == "__pycache__" for k in p.relative_to(root).parts
        )
    )
    manifest.write_text("".join(f"{sha(p)}  {p.relative_to(root)}\n" for p in paths))
else:
    rows = manifest.read_text().splitlines()
    assert rows
    for line in rows:
        digest, name = line.split("  ", 1)
        p = (root / name).resolve()
        assert p.is_relative_to(root) and digest == sha(p), name
    print("SHA-256 verified", len(rows), "files")
