"""Draws the diagrams and extra plots for the portfolio set. python v6/docs/summary/portfolio/make_graphics.py <out folder>"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
EVENING = os.path.join(V6, "experiments", "2026-12-19")
OUT = sys.argv[1]
INK = "#191919"
MUTED = "#666666"
GRID = "#dddddd"
BLUE = "#257de0"
ORANGE = "#f47230"
GREEN = "#00b894"


def clean(axis):
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    axis.spines["left"].set_color(GRID)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(length=0, labelsize=10, colors=INK)


def box(axis, x, y, w, h, title, text, colour):
    axis.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12", facecolor="white", edgecolor=colour, linewidth=2))
    axis.text(x + w / 2, y + h - 0.32, title, ha="center", va="top", fontsize=13, fontweight="bold", color=INK)
    axis.text(x + w / 2, y + h - 0.82, text, ha="center", va="top", fontsize=9.5, color=MUTED, linespacing=1.4)


def pipeline():
    figure, axis = plt.subplots(figsize=(12, 3.9), dpi=200)
    steps = [("Read", "size, orbit, life,\npayload, launch\nfrom the sentence"), ("Pick", "real parts from\na catalog of 529;\nswap what fails"), ("Budget", "power, battery,\nthermal, orbit life,\nradiation"), ("Pack", "boards on rods,\nsearch the rest,\nprove no collision"), ("Shake", "launch loads,\nfirst frequency,\nbracket stress")]
    axis.text(0.1, 3.55, "\u201cA 3U CubeSat with a camera.\u201d", fontsize=13, style="italic", color=INK, va="center")
    for index, (title, text) in enumerate(steps):
        x = 0.1 + index * 2.35
        box(axis, x, 0.9, 2.0, 2.0, title, text, BLUE)
        if index:
            axis.annotate("", xy=(x - 0.04, 1.9), xytext=(x - 0.31, 1.9), arrowprops={"arrowstyle": "-|>", "color": INK, "lw": 1.6})
    axis.annotate("", xy=(3.45, 0.86), xytext=(8.15, 0.86), arrowprops={"arrowstyle": "-|>", "color": ORANGE, "lw": 1.6, "connectionstyle": "arc3,rad=-0.28"})
    axis.text(5.8, 0.08, "a part fails a check, or does not fit: swap it and go again", ha="center", fontsize=10, color=ORANGE)
    axis.text(11.65, 3.55, "every result labelled: passes, fails, estimate, no data, not checked", fontsize=10, color=MUTED, ha="right", va="center")
    axis.set_xlim(0, 11.8)
    axis.set_ylim(-0.1, 3.9)
    axis.axis("off")
    figure.tight_layout(pad=0.3)
    figure.savefig(os.path.join(OUT, "g_pipeline.png"), facecolor="white")
    plt.close(figure)


def experiment():
    figure, axis = plt.subplots(figsize=(12, 4.6), dpi=200)
    box(axis, 0.1, 1.5, 2.3, 1.7, "21 sentences", "one per CubeSat\nthat flew, shuffled,\nnames removed", INK)
    designers = [("A  Fixed picker", "rules only (run)", BLUE, 3.3), ("B  Agent with tools", "a model that can call the checks (not yet run)", ORANGE, 1.75), ("C  Agent alone", "the same model, no checks (not yet run)", GREEN, 0.2)]
    for title, text, colour, y in designers:
        box(axis, 3.6, y, 3.3, 1.25, title, text, colour)
        axis.annotate("", xy=(3.55, y + 0.6), xytext=(2.45, 2.35), arrowprops={"arrowstyle": "-|>", "color": MUTED, "lw": 1.3})
        axis.annotate("", xy=(8.05, 2.35), xytext=(6.95, y + 0.6), arrowprops={"arrowstyle": "-|>", "color": MUTED, "lw": 1.3})
    box(axis, 8.1, 1.5, 3.4, 1.7, "One scorer", "mass, power, attitude class\nagainst what flew;\nevery run reported", INK)
    axis.text(5.25, 4.82, "B and C work in a copy of the repository with the flown data, results and satellite names removed", ha="center", fontsize=10, color=MUTED)
    axis.set_xlim(0, 11.6)
    axis.set_ylim(0.0, 5.0)
    axis.axis("off")
    figure.tight_layout(pad=0.3)
    figure.savefig(os.path.join(OUT, "g_experiment.png"), facecolor="white")
    plt.close(figure)


def tuned_against_held_out():
    figure, axis = plt.subplots(figsize=(8, 4.5), dpi=200)
    axis.bar([0, 1], [0.98, 0.72], width=0.55, color=[BLUE, ORANGE])
    axis.axhline(1.0, color=INK, linewidth=1.2)
    axis.text(1.45, 1.0, "the satellite\nthat flew", va="center", fontsize=10, color=INK)
    axis.text(0, 0.98 + 0.03, "0.98", ha="center", fontsize=22, fontweight="bold", color=INK)
    axis.text(1, 0.72 + 0.03, "0.72", ha="center", fontsize=22, fontweight="bold", color=INK)
    axis.set_xticks([0, 1])
    axis.set_xticklabels(["7 satellites\nthe tool was tuned on", "12 satellites\nit had never seen"], fontsize=11)
    axis.set_ylabel("Median design mass over flown mass", fontsize=10, color=MUTED)
    axis.set_ylim(0, 1.25)
    axis.set_xlim(-0.6, 1.95)
    clean(axis)
    axis.set_title("Tuning flatters. A held-out set does not.", loc="left", fontsize=14, fontweight="bold", color=INK, pad=12)
    figure.tight_layout()
    figure.savefig(os.path.join(OUT, "g_tuned_held_out.png"), facecolor="white")
    plt.close(figure)


def stack_change():
    figure, axes = plt.subplots(1, 2, figsize=(9, 4.2), dpi=200)
    for axis, title, before, after, top, labels in ((axes[0], "Test missions with a certified layout", 6 / 11 * 100, 100, 118, ("6 of 11", "12 of 12")), (axes[1], "Volume of the frame used", 16, 38, 48, ("16 %", "38 %"))):
        axis.bar([0, 1], [before, after], width=0.55, color=["#c9c9c9", BLUE])
        for x, value, label in ((0, before, labels[0]), (1, after, labels[1])):
            axis.text(x, value + top * 0.025, label, ha="center", fontsize=17, fontweight="bold", color=INK)
        axis.set_xticks([0, 1])
        axis.set_xticklabels(["V6\nboxes anywhere", "V7\nstack on rods"], fontsize=11)
        axis.set_ylim(0, top)
        axis.set_yticks([])
        clean(axis)
        axis.spines["left"].set_visible(False)
        axis.set_title(title, loc="left", fontsize=12, fontweight="bold", color=INK, pad=10)
    figure.tight_layout()
    figure.savefig(os.path.join(OUT, "g_stack_change.png"), facecolor="white")
    plt.close(figure)


def frequency_against_mass():
    rows = list(csv.DictReader(open(os.path.join(EVENING, "flown_layouts", "flown_layouts.csv"), encoding="utf-8")))
    six = {"halosat", "asteria", "raincube", "gomx-4b", "cicero-6", "cuberrt", "dellingr", "tempest-d"}
    figure, axis = plt.subplots(figsize=(8.6, 4.8), dpi=200)
    axis.axhspan(0, 100, color="#fdeee6", zorder=0)
    axis.axhline(100, color=ORANGE, linewidth=1.2)
    axis.text(11.6, 108, "100 Hz guide: below this fails", ha="right", fontsize=10, color=ORANGE)
    for name, colour, pick in (("3U", BLUE, False), ("6U", ORANGE, True)):
        chosen = [row for row in rows if (row["satellite"] in six) == pick]
        axis.scatter([float(row["mass_kg"]) for row in chosen], [float(row["f1_hz"]) for row in chosen], s=90, color=colour, edgecolor="white", linewidth=1.5, zorder=3, label=name)
    axis.set_yscale("log")
    axis.set_yticks([50, 100, 200, 400, 700])
    axis.set_yticklabels(["50", "100", "200", "400", "700"])
    axis.minorticks_off()
    axis.set_xlim(1.5, 12)
    axis.set_ylim(40, 800)
    axis.set_xlabel("Design mass, kg", fontsize=10, color=MUTED)
    axis.set_ylabel("First vibration frequency, Hz (log scale)", fontsize=10, color=MUTED)
    axis.text(4.9, 470, "every 3U is stiff", fontsize=11, color=BLUE)
    axis.text(8.4, 62, "heavy 6U designs\ncome out soft", fontsize=11, color=ORANGE)
    clean(axis)
    axis.set_title("The 6U frame model goes soft as the design gets heavy", loc="left", fontsize=14, fontweight="bold", color=INK, pad=12)
    figure.tight_layout()
    figure.savefig(os.path.join(OUT, "g_frequency_mass.png"), facecolor="white")
    plt.close(figure)


def references():
    rows = list(csv.DictReader(open(os.path.join(EVENING, "second_source", "masses.csv"), encoding="utf-8")))
    pairs = [(float(row["first_source_kg"]), float(row["second_source_kg"]), row["name"].split(" (")[0]) for row in rows if row["first_source_kg"] and row["second_source_kg"]]
    figure, axis = plt.subplots(figsize=(6.6, 6.2), dpi=200)
    axis.plot([2, 14], [2, 14], color=INK, linewidth=1)
    axis.fill_between([2, 14], [1.8, 12.6], [2.2, 15.4], color="#f1f1f1", zorder=0)
    agree = [pair for pair in pairs if abs(pair[1] - pair[0]) / pair[0] <= 0.10]
    differ = [pair for pair in pairs if abs(pair[1] - pair[0]) / pair[0] > 0.10]
    axis.scatter([pair[0] for pair in agree], [pair[1] for pair in agree], s=80, color=BLUE, edgecolor="white", linewidth=1.5, zorder=3, label="agree within 10 %% (%d)" % len(agree))
    axis.scatter([pair[0] for pair in differ], [pair[1] for pair in differ], s=80, color=ORANGE, edgecolor="white", linewidth=1.5, zorder=3, label="differ by more (%d)" % len(differ))
    for first, second, name in differ:
        if abs(second - first) / first >= 0.25:
            axis.text(first + 0.25, second - 0.1, name, fontsize=9, color=INK, va="top")
    axis.set_xlim(2, 14)
    axis.set_ylim(2, 14)
    axis.set_aspect("equal")
    axis.set_xlabel("Flown mass, first reference (kg)", fontsize=10, color=MUTED)
    axis.set_ylabel("Flown mass, second reference (kg)", fontsize=10, color=MUTED)
    axis.legend(frameon=False, fontsize=10, loc="upper left")
    clean(axis)
    axis.set_title("Even the answer key disagrees with itself", loc="left", fontsize=14, fontweight="bold", color=INK, pad=12)
    figure.tight_layout()
    figure.savefig(os.path.join(OUT, "g_references.png"), facecolor="white")
    plt.close(figure)


pipeline()
experiment()
tuned_against_held_out()
stack_change()
frequency_against_mass()
references()
print("graphics done")
