"""List GitHub raw artifacts not in the GCS catalog (one ID per line)."""

import json, gzip, pathlib

case = pathlib.Path(__file__).resolve().parents[1]
b = {
    json.loads(x)["artifact_id"] for x in gzip.open(case / "backup/artifacts.jsonl.gz")
}
for p in sorted((case / "acquisition/runs").glob("*.json.gz")):
    for a in json.loads(gzip.decompress(p.read_bytes())):
        if a["name"].startswith("agentic_") and a["id"] not in b and not a["expired"]:
            print(a["id"])
