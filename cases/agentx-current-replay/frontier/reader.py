"""Render self-contained trial explorer from official local GET projections."""

import json, gzip, pathlib, sys

root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent
data = json.loads((root / "outcomes.json").read_text())
for t in data["targets"].values():
    for s in t["scenarios"].values():
        s.pop("views", None)
data["curves"] = {
    k: {
        name: res
        for name, res in d.items()
        if name.endswith("-front") or name.endswith("-all") or name.endswith("-rows")
    }
    for k, d in json.load(gzip.open(root / "projections.json.gz")).items()
}
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
    "<", "\\u003c"
)
source = pathlib.Path(__file__).with_name("explore.template")
(root / "explore.html").write_text(source.read_text().replace("@@DATA@@", payload))
