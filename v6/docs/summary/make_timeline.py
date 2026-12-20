"""Draws the version timeline used in the summary PDF. python v6/docs/summary/make_timeline.py"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
INK = "#191919"
MUTED = "#666666"
versions = [
    ("V1", "Sep to Oct", "Packing optimiser\nwith a fit proof"),
    ("V2", "Oct", "Brackets inside\nthe packing"),
    ("V3", "Oct 26", "CubeSat Builder:\nreal parts, budgets"),
    ("V4", "Nov", "Brief to certified\nlayout, tools for agents"),
    ("V5", "Nov 24", "One sentence in,\ndesign out"),
    ("V6", "Dec 1", "V5 merged into V4,\nscored against flown"),
    ("V7", "Dec 10", "Stack on rods,\nlaunch-load check"),
]
figure, axis = plt.subplots(figsize=(9.6, 2.3), dpi=200)
axis.plot([0, len(versions) - 1], [0, 0], color="#c9c9c9", linewidth=2, zorder=1)
for index, (name, when, what) in enumerate(versions):
    mine = index >= 4
    axis.scatter([index], [0], s=620, color="#257de0" if mine else "#ffffff", edgecolor="#257de0", linewidth=2, zorder=2)
    axis.text(index, 0, name, ha="center", va="center", fontsize=10, fontweight="bold", color="white" if mine else "#257de0", zorder=3)
    axis.text(index, 0.62, when, ha="center", va="bottom", fontsize=8.5, color=MUTED)
    axis.text(index, -0.62, what, ha="center", va="top", fontsize=8.5, color=INK, linespacing=1.35)
axis.set_xlim(-0.6, len(versions) - 0.4)
axis.set_ylim(-1.9, 1.1)
axis.axis("off")
figure.tight_layout(pad=0.2)
figure.savefig(os.path.join(HERE, "timeline.png"), facecolor="white")
