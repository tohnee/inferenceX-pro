"""Exit non-zero if any repeated GET changed in the selected revision."""

import json
import sys
from pathlib import Path

P = ("439242", "440062", "445010")
S = ("direct", "cohort")


def losses(d, v):
    changed = []
    for p in P:
        for s in S:
            prev = None
            for n in (1, 2, 3):
                body = json.loads((d / f"{v}-{p}-{n}-{s}.json").read_text())
                now = {k: body["responses"][url] for k, url in body["paths"].items()}
                if prev:
                    labels = [k for k in prev if prev[k] != now[k]]
                    if labels:
                        changed.append([p, s, n, labels])
                prev = now
    return changed


if __name__ == "__main__":
    changes = losses(Path(sys.argv[1]), sys.argv[2])
    print(json.dumps(changes, indent=2))
    sys.exit(int(bool(changes)))
