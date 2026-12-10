#!/usr/bin/env python3
"""Transport adapter for a finite set of recorded GitHub GET responses. No network."""

import json
import os
import shutil
import sys
from pathlib import Path

inv = json.load(open(os.environ["REPLAY_INVENTORY"]))
folder = Path(os.environ["REPLAY_ARCHIVES"])
if sys.argv[1] != "api":
    raise SystemExit("unrecorded gh command")
url = sys.argv[2].removeprefix("https://api.github.com/").split("?")[0]
prefix = "repos/SemiAnalysisAI/InferenceX/actions/"
if not url.startswith(prefix):
    raise SystemExit("unrecorded URL " + url)
s = url[len(prefix) :].split("/")
if s[0] == "runs":
    run = inv[s[1]]
    if len(s) > 2 and s[2] == "artifacts":
        for a in run["artifacts"]:
            print(json.dumps(a))
    else:
        print(json.dumps(run["metadata"]))
elif s[0] == "artifacts" and len(s) == 3 and s[2] == "zip" and s[1].isdigit():
    with (folder / (s[1] + ".zip")).open("rb") as f:
        shutil.copyfileobj(f, sys.stdout.buffer)
else:
    raise SystemExit("unrecorded " + repr(s))
