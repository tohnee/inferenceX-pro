"""Run the fixed producer and App against the original archived cases, entirely offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cases/agentx-cache-counters"
SIBLINGS = ROOT / "cases/agentx-validity-history/matching/siblings"
# Expected profiling counts from the independent case ledger, including two controls.
COUNTS = {
    "445706": (337889152, 353059830, 0),
    "445708": (404856320, 424614996, 20062912),
    "445709": (477813760, 500759422, 24248256),
    "445710": (526650496, 552542624, 0),
}


def verify(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected SHA-256 for {path}")


def run_app(mode, folder, *args):
    subprocess.run(
        [
            "bun",
            "--no-install",
            ROOT / "publication/check-agentx.ts",
            mode,
            folder,
            *map(str, args),
        ],
        check=True,
        cwd=ROOT / "InferenceX-app/packages/db",
    )


def check_invalid():
    pairs = json.loads((SIBLINGS / "manifest.json").read_text())
    if len(pairs) != 7:
        raise ValueError("Expected all seven invalid raw/aggregate pairs")
    for pair in pairs:
        raw, sibling = pair["raw"], pair["sibling"]
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            summary = bundle / raw["artifact_name"] / raw["member"]
            summary.parent.mkdir(parents=True)
            shutil.copyfile(SIBLINGS / raw["file"], summary)
            verify(summary, raw["member_sha256"])
            archive = SIBLINGS / sibling["file"]
            verify(archive, sibling["archive_sha256"])
            result = bundle / sibling["artifact_name"] / sibling["member"]
            result.parent.mkdir(parents=True)
            with zipfile.ZipFile(archive) as source:
                result.write_bytes(source.read(sibling["member"]))
            verify(result, sibling["member_sha256"])
            run_app("invalid", bundle, pair["source_run"], pair["id"])


def check_cache(inputs):
    hashes = json.loads((CACHE / "evidence/hashes.json").read_text())
    for point, (hits, prompt, removed) in COUNTS.items():
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            artifacts = folder / "aiperf_artifacts"
            artifacts.mkdir()
            for kind in ("raw", "aggregate"):
                spec = hashes[point][kind]
                archive = inputs / f"{point}-{kind}.zip"
                verify(archive, spec["zip_sha256"])
                with zipfile.ZipFile(archive) as source:
                    for name, member in spec["files"].items():
                        dest = artifacts / name
                        with (
                            source.open(member["member"]) as data,
                            dest.open("wb") as target,
                        ):
                            shutil.copyfileobj(data, target)
                        verify(dest, member["sha256"])
            original = json.loads((artifacts / "aggregate.json").read_text())
            layout = dict(
                GPU_COUNT="num_gpus",
                TP="tp",
                CONC="conc",
                FRAMEWORK="framework",
                MODEL="model",
                RUNNER_TYPE="hw",
                PRECISION="precision",
                KV_OFFLOADING="kv_offloading",
            )
            env = {name: str(original[key]) for name, key in layout.items()}
            env.update(
                RESULT_DIR=tmp,
                AGENTIC_OUTPUT_DIR=tmp,
                RESULT_FILENAME="recomputed",
                PATH=os.environ["PATH"],
                HF_HUB_OFFLINE="1",
                PYTHONDONTWRITEBYTECODE="1",
            )
            subprocess.run(
                [sys.executable, "-m", "infx.results.agentic.process_agentic_result"],
                cwd=ROOT / "InferenceX/inferencex-e2e",
                env=env,
                check=True,
            )
            result = json.loads((folder / "recomputed.json").read_text())
            window = result["cache_window"]
            observed = (
                result["server_metrics"]["cache"]["cached_tokens_by_source"]["device"],
                window["prompt"],
                window.get("deducted_hits", 0),
            )
            if observed != (hits, prompt, removed):
                raise ValueError(f"{point}: unexpected producer counts {observed}")
            run_app("cache", artifacts, point, hits, prompt, removed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inputs",
        type=Path,
        default=CACHE / "inputs",
        help="Path to cases/agentx-cache-counters/inputs from the extracted release",
    )
    parser.add_argument(
        "--validity-only", action="store_true", help="Use the seven Git fixtures only"
    )
    args = parser.parse_args()
    check_invalid()
    if not args.validity_only:
        check_cache(args.inputs)
        subprocess.run(
            ["bun", "--no-install", ROOT / "publication/check-replay.ts"],
            cwd=ROOT / "InferenceX-app/packages/app",
            check=True,
        )
