"""Seal and verify case files. Historical code revisions are recorded in receipts/revisions.json."""
import hashlib, os, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
MANIFEST=ROOT/"SHA256SUMS"

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f, "sha256").hexdigest()

def listing():
    paths=[]
    for d,dirs,files in os.walk(ROOT):
        dirs[:]=[v for v in dirs if not v.startswith('.') and v not in ('__pycache__','worktrees','node_modules')]
        paths += [Path(d)/v for v in files if not v.startswith('.') and Path(d)/v!=MANIFEST]
    return sorted(paths)

if sys.argv[1:]==["--seal"]:
    MANIFEST.write_text("".join(f"{digest(p)}  {p.relative_to(ROOT)}\n" for p in listing()))
else:
    rows=MANIFEST.read_text().splitlines()
    assert rows
    for line in rows:
        expected,name=line.split("  ",1)
        p=(ROOT/name).resolve()
        assert p.is_relative_to(ROOT) and expected==digest(p),name
    print('SHA-256 verified',len(rows),'case files')
