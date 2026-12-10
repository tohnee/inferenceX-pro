"""Read only relevant top-level metric objects from the archived pretty-printed export."""

import hashlib
import json
import re

NAMES = set(
    """sglang:generation_tokens atom:generation_tokens vllm:generation_tokens atom:lmcache_loaded_tokens sglang:prompt_tokens sglang:cached_tokens sglang:realtime_tokens
atom:prefix_cache_cached_tokens atom:prefix_cache_offload_tokens atom:prefix_cache_full_tokens atom:prompt_tokens
vllm:prompt_tokens_by_source vllm:prompt_tokens vllm:prefix_cache_hits
vllm:prefix_cache_queries vllm:external_prefix_cache_hits vllm:external_prefix_cache_queries""".split()
)
GAUGES = set(
    "sglang:token_usage atom:kv_cache_usage_ratio vllm:kv_cache_usage_perc sglang:max_total_num_tokens atom:kv_cache_blocks_total".split()
)
NAMES.update(GAUGES)
SERVER = "aiperf_artifacts/server_metrics_export.json"


def read(z):
    # Read ~637 MiB incrementally for SGLang. Top-level metric blocks in this format begin with exactly 4 spaces. Fail if missing.
    h = hashlib.sha256()
    buf = b""
    name = None
    data = []
    metrics = {}
    active = False
    header = re.compile(rb'^    "([^"]+)": \{$')
    with z.open(SERVER) as src:
        while chunk := src.read(1024 * 1024):
            h.update(chunk)
            lines = (buf + chunk).split(b"\n")
            buf = lines.pop()
            for line in lines:
                if line.startswith(b'  "'):
                    active = line == b'  "metrics": {'
                if not active:
                    continue
                if name:
                    if line in (b"    },", b"    }"):
                        obj = json.loads(b"\n".join(data + [b"}"]))
                        rows = []
                        for s in obj["series"]:
                            pts = s.get("timeslices") or []
                            if name in GAUGES:
                                rows.append(
                                    dict(
                                        max=s["stats"]["max"],
                                        slice_avg_values=sorted({x["avg"] for x in pts})
                                        if name.endswith("blocks_total")
                                        else None,
                                    )
                                )
                                continue
                            assert all("total" in x for x in pts)
                            rows.append(
                                dict(
                                    labels=s.get("labels", {}),
                                    warmup=s.get("warmup", False),
                                    endpoint=s.get("endpoint_url", ""),
                                    stats_total=s.get("stats", {}).get("total"),
                                    slices=len(pts),
                                    slice_total=sum(x["total"] for x in pts),
                                    unique_times=len({x["start_ns"] for x in pts}),
                                )
                            )
                        assert name not in metrics
                        metrics[name] = rows
                        name = None
                        data = []
                    else:
                        data.append(line)
                elif line.startswith(b'    "'):
                    match = header.match(line)
                    if match and match.group(1).decode() in NAMES:
                        name = match.group(1).decode()
                        data = [b"{"]
    assert metrics and name is None
    return h.hexdigest(), metrics
