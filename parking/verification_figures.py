"""Generate the figures in the Google report from the independent verification run."""
from pathlib import Path
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

from .figures import LABELS, main as base_figures, rows

ROOT = Path("results/verification")
OUT = ROOT / "figures"
TEAL = "#00695f"
INK = "#283f4c"
ORANGE = "#a95629"
NAMES = ["Periodic", "Change", "Fixed", "Adaptive"]


def save(fig, name):
    fig.savefig(OUT / name, dpi=225, facecolor="white")
    plt.close(fig)


def simulation():
    data = rows(ROOT / "simulation.csv")
    adaptive = [r for r in data if r["policy"] == "adaptive"]
    grid = {(int(r["slots"]), float(r["probability"])): float(r["reduction_pct"])
            for r in adaptive if r["quiet"] == "60"}
    cols, probs = (100, 1000, 10000), (.001, .01, .1)
    values = np.array([[grid[n, p] for n in cols] for p in probs])
    fig, (left, right) = plt.subplots(1, 2, figsize=(7.0, 2.65), layout="constrained")
    cmap = LinearSegmentedColormap.from_list("reduction", ["#eff4f2", "#79b6a5", TEAL])
    left.imshow(values, cmap=cmap, vmin=82, vmax=100, aspect="auto")
    for i, j in np.ndindex(values.shape):
        left.text(j, i, f"{values[i,j]:.2f}%", ha="center", va="center",
                  fontsize=9, color="white" if values[i,j] >= 95 else INK)
    left.set(xticks=range(3), xticklabels=["100", "1,000", "10,000"], yticks=range(3),
             yticklabels=["0.1%", "1%", "10%"], xlabel="Bays", ylabel="Turnover per second")
    left.set_title("(a)  Fewer requests than periodic", loc="left")
    sensitivity = sorted([r for r in adaptive if r["slots"] == "1000" and r["probability"] == "0.01"],
                         key=lambda r: int(r["quiet"]))
    for r in sensitivity:
        age, demand = int(r["max_age_s"]), int(r["requests"])
        x, y = age, demand / 1000
        right.scatter(x, y, c=TEAL if age <= 60 else ORANGE, s=30)
        right.annotate(f"{r['quiet']} s interval\n{demand:,} writes", (x,y), xytext=(4,5),
                       textcoords="offset points", ha="right" if x>80 else "left", fontsize=7.7)
    right.axvline(60, color="#77848a", ls="--", lw=.8)
    right.set(xlim=(16,133), ylim=(21,38), xlabel="Maximum confirmation age (s)", ylabel="Requests (thousands)")
    right.set_title("(b)  Quiet heartbeat interval", loc="left")
    right.spines[["right","top"]].set_visible(False)
    save(fig,"load-sensitivity.png")


def matched():
    data = rows(ROOT / "overlap/runs.csv")
    metrics = [("modified","Document modifications"),("events_s","Input readings / s"),
               ("runtime_s","Replay time (s)"),
               ("writes_s","Database writes / s"),("mongod_cpu_pct_one_core","Server CPU (% of one core)"),
               ("transition_p95_ms","95th-percentile transition (ms)"),
               ("write_p50_ms","Median write (ms)"),("write_p95_ms","95th-percentile write (ms)"),
               ("read_p95_ms","95th-percentile point read (ms)")]
    fig, axes = plt.subplots(3,3,figsize=(7.0,5.15),layout="constrained")
    for ax,(metric,title) in zip(axes.flat, metrics):
        for pos,policy in enumerate(LABELS):
            values = [float(r[metric]) for r in data if r["policy"] == policy]
            if len(values) != 3:
                raise ValueError("Expected three completed matched runs per policy")
            ax.scatter(pos + np.array([-.11,0,.11]), values, s=18, facecolors="none",
                       edgecolors="#6a858c", linewidths=.8)
            ax.plot([pos-.2,pos+.2],[np.mean(values)]*2,color=TEAL,lw=2)
        ax.set_title(title, loc="left",fontsize=9)
        ax.set(xticks=range(4), xticklabels=NAMES, ylim=(0,None), xlim=(-.45,3.45))
        ax.ticklabel_format(axis="y", style="plain", useOffset=False)
        ax.tick_params(axis="x",labelsize=6.8)
        ax.spines[["right","top"]].set_visible(False)
        ax.grid(axis="y",alpha=.18)
        ax.set_axisbelow(True)
    save(fig,"matched-performance.png")


def outage():
    data = []
    for line in (ROOT / "demo.txt").read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"\s*(\d+)\s+(free|occupied|silence)\s+(.+?)\s{2,}(\d+)\s+(free|occupied|unknown)\s*", line)
        if match:
            t, sensor, decision, confirmed, shown = match.groups()
            data.append((int(t), int(confirmed), shown))
    if len(data) != 10:
        raise ValueError("Expected the ten readbacks printed by parking.demo")
    fig,(top,bottom)=plt.subplots(2,1,figsize=(7,2.65),sharex=True,layout="constrained",
                                  gridspec_kw={"height_ratios":[1.4,1]})
    for t, confirmed, shown in data:
        color = ORANGE if shown=="unknown" else TEAL
        top.scatter(t,t-confirmed,color=color,s=25)
        bottom.scatter(t,{"free":0,"occupied":1,"unknown":2}[shown],color=color,s=25)
    top.set(ylabel="Age (s)",ylim=(-3,54))
    top.set_title("A vacancy expires during silence and returns after a new confirmation",loc="left")
    bottom.set(yticks=(0,1,2),yticklabels=("Free","Occupied","Unknown"),xlabel="Sensor clock (s)",xlim=(-2,77),ylim=(-.4,2.4))
    for ax in (top,bottom):
        ax.spines[["right","top"]].set_visible(False)
        ax.grid(axis="y",alpha=.18)
        ax.set_axisbelow(True)
    save(fig,"outage.png")


def main():
    plt.rcParams.update({"font.size":8, "axes.titlesize":10, "axes.labelcolor":INK})
    base_figures(ROOT,OUT)
    simulation()
    matched()
    outage()


if __name__ == "__main__":
    main()

