"""Draw a training log: python -m coupbot.plot runs/main/log.csv docs/training.png"""

import csv
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter

SERIES = (("honest", "#257de0"), ("hustler", "#f47230"), ("calculator", "#00b894"))
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"


def main(log_path, out_path):
    with open(log_path) as f:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]
    x = [r["decisions"] / 1e6 for r in rows]
    sizes = [n for n in range(2, 7) if f"honest_{n}p" in rows[0]]
    fig, axes = plt.subplots(1, len(sizes), figsize=(3.6 * len(sizes), 3.7), sharey=True, squeeze=False)
    for ax, n in zip(axes[0], sizes):
        for name, color in SERIES:
            ax.plot(x, [r[f"{name}_{n}p"] for r in rows], color=color, lw=2, label=f"vs {name} players", solid_capstyle="round")
        ax.axhline(1 / n, color=MUTED, lw=1, ls=(0, (4, 3)), label="even odds")
        ax.set_title(f"{n} players", loc="left", fontsize=11, color=INK, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.set_xlim(0, x[-1])
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}M"))
        ax.locator_params(axis="x", nbins=4)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.tick_params(colors=MUTED, length=0, labelsize=9)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color("#c2c2c2")
    axes[0][0].set_ylabel("Games won", color=MUTED, fontsize=9)
    fig.supxlabel("Decisions learned from", color=MUTED, fontsize=9, y=0.1)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncols=4, frameon=False, fontsize=9, labelcolor=MUTED)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(out_path, dpi=160, facecolor="white")


if __name__ == "__main__":
    main(*sys.argv[1:3])
