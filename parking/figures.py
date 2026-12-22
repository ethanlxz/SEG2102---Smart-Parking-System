"""Rebuild the report figures from the saved measurements."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import FuncFormatter

ROOT = Path("results")
OUT = ROOT / "figures"
LABELS = {"periodic": "Periodic", "change": "Change only", "fixed": "Fixed 60 s", "adaptive": "Adaptive"}
INK, ACCENT = "#1c3340", "#006e66"


def rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def diagram(path, steps):
    fig, ax = plt.subplots(figsize=(3.25, 1.65))
    ax.set(xlim=(0, 2), ylim=(0, 2))
    ax.axis("off")
    coords = [(0.02, 1.16), (1.10, 1.16), (1.10, .15), (.02, .15)]
    for i, ((x, y), title) in enumerate(zip(coords, steps)):
        ax.add_patch(FancyBboxPatch((x, y), .87, .63, boxstyle="round,pad=0.015,rounding_size=.045",
                                    facecolor="#e7f2ef" if i == 2 else "#f2f5f6", edgecolor=ACCENT if i == 2 else "#70848c", lw=.8))
        ax.text(x+.435, y+.315, title, ha="center", va="center", fontsize=8.7, color=INK)
    for start, end in [((.90, 1.48), (1.09, 1.48)), ((1.54, 1.13), (1.54, .81)), ((1.09, .47), (.90, .47))]:
        ax.annotate("", xy=end, xytext=start, arrowprops=dict(arrowstyle="-|>", lw=1, color=INK, shrinkA=0, shrinkB=0))
    fig.subplots_adjust(left=.02, right=.98, bottom=.01, top=.99)
    fig.savefig(path, dpi=240, facecolor="white")
    plt.close(fig)


def main(root=ROOT, out=OUT):
    out.mkdir(exist_ok=True, parents=True)
    diagram(out / "architecture.png", ["Sensor replay\n(bay, time, state)", "Gateway\nsequence + policy",
            "MongoDB\none record / bay", "Read-only view\ncheck expiry"])
    diagram(out / "procedure.png", ["Generate one\npaired trace", "Replay each\nwrite policy",
            "Measure writes,\nlatency and age", "Reconcile state\nagainst trace"])
    runs = rows(root / "live/summary.csv")
    sim = [r for r in rows(root / "simulation.csv") if (r["slots"], r["probability"], r["quiet"]) == ("1000", "0.01", "60")]
    fig, (left, right) = plt.subplots(1, 2, figsize=(7, 2.65), gridspec_kw={"width_ratios": [1, 1.35]})
    policies = list(LABELS)
    colors = ["#344c59", "#718b99", "#b56c37", ACCENT]
    for pos, policy in enumerate(policies):
        row = next(r for r in sim if r["policy"] == policy)
        pct = 100 * int(row["target_violations"]) / int(row["events"])
        left.barh(pos, pct, color=colors[pos], height=.53)
        left.text(pct + 1, pos, f"{pct:.1f}%", va="center", fontsize=8)
        for count, marker in [(8, "o"), (24, "s")]:
            selected = sorted((r for r in runs if r["policy"] == policy and int(r["slots"]) == count),
                              key=lambda r: float(r["probability"]))
            xs = [pos-.16, pos+.16]
            idx = 0 if count == 8 else 1
            x = xs[idx]
            for r, offset, face in zip(selected, (-.045, .045), ("white", colors[pos])):
                right.errorbar(x+offset, float(r["events_s_mean"]), yerr=float(r["events_s_sd"]),
                               fmt=marker, color=colors[pos], mfc=face, ms=4, capsize=1.8, lw=.75)
    left.set(yticks=range(4), yticklabels=LABELS.values(), xlim=(0,78), xlabel="Bay-seconds above the target (%)")
    left.invert_yaxis()
    right.set(xticks=range(4), xticklabels=["Periodic","Change","Fixed","Adaptive"], yscale="log",
              ylabel="Input readings / wall-clock second")
    right.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}"))
    left.set_title("(a)  Confirmation age", loc="left")
    right.set_title("(b)  MongoDB replay rate", loc="left")
    for ax in (left, right):
        ax.tick_params(labelsize=8)
        ax.title.set_fontsize(10)
        ax.spines[["right","top"]].set_visible(False)
        ax.xaxis.label.set_size(8)
        ax.yaxis.label.set_size(8)
        ax.set_axisbelow(True)
    right.grid(axis="y", alpha=.18)
    fig.tight_layout(w_pad=1.7)
    fig.savefig(out / "tradeoff.png", dpi=260, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()

