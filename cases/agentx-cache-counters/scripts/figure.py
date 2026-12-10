"""Plot the two observed token ledgers. Input is the independent reconstruction."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("ledger", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
rows = json.loads(args.ledger.read_text())
plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "agentx-cache-case", "font.size": 10, "font.family": "DejaVu Sans"})
fig, axes = plt.subplots(2, 1, figsize=(8.4, 4.5), sharex=True)
teal, orange, gray = "#176b65", "#dd8028", "#b6c6cc"
for ax, point in zip(axes, ("445708", "445709")):
    r = rows[point]
    hit = r["requests"]["profiling"]["observed_hits"] / 1e6
    warm = r["requests"]["warmup"]["observed_hits"] / 1e6
    miss = r["profiling_misses"] / 1e6
    ax.barh([1, 0], [hit, hit], height=.44, color=teal)
    ax.barh(1, warm, left=hit, height=.44, color=orange)
    ax.barh(0, miss, left=hit, height=.44, color=gray)
    ax.text(hit / 2, .99, f"{hit:,.3f} M", va="center", ha="center", color="white")
    ax.text(hit / 2, -.01, f"{hit:,.3f} M", va="center", ha="center", color="white")
    ax.text(hit + warm + 4, 1, f"+ {warm:.3f} M", va="center", color="#93480b", fontsize=9)
    ax.text(hit + miss + 4, 0, f"+ {miss:.3f} M", va="center", color="#44565b", fontsize=9)
    ax.set_title(f"#{point}", loc="left", fontweight="bold", fontsize=12)
    ax.set_yticks([1, 0], ["Exported device hits", "Profiling prompt tokens"])
    ax.set_ylim(-.45, 1.45)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#e0e7e8", lw=.65)
    ax.tick_params(length=0, pad=5)
    for spine in ax.spines.values():
        spine.set_visible(False)
axes[-1].set_xlim(0, 585)
axes[-1].set_xlabel("Million tokens", loc="right")
fig.legend(handles=[Patch(color=teal, label="Profiling GPU hits"), Patch(color=orange, label="Warmup GPU hits"), Patch(color=gray, label="Profiling misses")],
           loc="upper center", bbox_to_anchor=(.55, 1.01), ncol=3, frameon=False)
fig.subplots_adjust(top=.86, bottom=.15, left=.216, right=.995, hspace=.65)
fig.savefig(args.output, metadata={"Date": None}, bbox_inches="tight")

