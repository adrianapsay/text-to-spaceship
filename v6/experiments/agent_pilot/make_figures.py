"""Draws the pilot's figures from the two scores.csv files. Every number on a figure is read from them.
    python v6/experiments/agent_pilot/make_figures.py
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
FLOWN = os.path.join(os.path.dirname(HERE), "agent_pilot_flown")
NAMES = {"A": "Fixed picker\n(today's app)", "B": "AI with\nthe checks", "C": "AI alone", "D": "Frame only\n(not a satellite)"}
COLOURS = {"A": "#8a8f98", "B": "#2f80ed", "C": "#f47230", "D": "#d64036"}


def rows_of(folder):
    return [row for row in csv.DictReader(open(os.path.join(folder, "scores.csv"))) if not row.get("error")]


def total(rows, designer, column):
    return sum(int(row[column]) for row in rows if row["designer"] == designer)


def count_same(rows, designer, column):
    answers = [row[column] for row in rows if row["designer"] == designer and row[column] in ("True", "False")]
    return answers.count("True"), len(answers)


def main():
    plt.rcParams["font.family"] = "Inter"
    plt.rcParams["font.size"] = 13
    fresh = rows_of(HERE)
    flown = rows_of(FLOWN)

    figure, axes = plt.subplots(1, 2, figsize=(13, 5.2), sharey=False)
    for axis, rows, title in ((axes[0], fresh, "8 new sentences"), (axes[1], flown, "21 flown sentences (not blind)")):
        designers = ["A", "B", "C", "D"]
        values = [total(rows, designer, "failing_checks") for designer in designers]
        bars = axis.bar([NAMES[designer] for designer in designers], values, color=[COLOURS[designer] for designer in designers], width=0.62)
        for bar, designer, value in zip(bars, designers, values):
            missing = total(rows, designer, "essentials_missing")
            axis.text(bar.get_x() + bar.get_width() / 2, value + max(values) * 0.02, "%d" % value, ha="center", va="bottom", fontweight="bold")
            if designer == "D":
                axis.text(bar.get_x() + bar.get_width() / 2, value / 2, "all %d\nessentials\nmissing" % missing, ha="center", va="center", color="white", fontsize=10)
        axis.set_title(title, loc="left", fontweight="bold")
        axis.set_ylim(0, max(values) * 1.18)
        axis.spines[["top", "right"]].set_visible(False)
        axis.set_ylabel("failing checks, all sentences")
    figure.suptitle("The checks barely notice a satellite with nothing in it", x=0.01, ha="left", fontsize=18, fontweight="bold")
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    figure.savefig(os.path.join(HERE, "figures", "failing_checks_by_designer.png"), dpi=160)
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(10.5, 5.2))
    measures = [("attitude_same", "Attitude hardware\nsame class as flown"), ("deployable_same", "Deployable panels\nsame as flown")]
    width = 0.26
    for index, designer in enumerate(["A", "B", "C"]):
        shares = []
        labels = []
        for column, label in measures:
            same, known = count_same(flown, designer, column)
            shares.append(100.0 * same / known)
            labels.append("%d of %d" % (same, known))
        positions = [place + (index - 1) * width for place in range(len(measures))]
        bars = axis.bar(positions, shares, width=width * 0.92, color=COLOURS[designer], label=NAMES[designer].replace("\n", " "))
        for bar, label in zip(bars, labels):
            axis.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.5, label, ha="center", va="bottom", fontsize=11)
    axis.set_xticks(range(len(measures)))
    axis.set_xticklabels([label for column, label in measures])
    axis.set_ylim(0, 110)
    axis.set_ylabel("% of satellites with a published answer")
    axis.spines[["top", "right"]].set_visible(False)
    axis.legend(frameon=False, loc="upper left", ncol=3)
    axis.set_title("Alone, the AI chose hardware closer to what flew. It had seen the answers.", loc="left", fontweight="bold", fontsize=14)
    figure.tight_layout()
    figure.savefig(os.path.join(HERE, "figures", "agreement_with_flown.png"), dpi=160)
    plt.close(figure)

    kinds = ["interface", "downlink", "temperature", "optics", "other"]
    figure, axis = plt.subplots(figsize=(10.5, 4.8))
    every = fresh + flown
    bottoms = [0, 0, 0]
    shades = ["#f47230", "#2f80ed", "#8a8f98", "#19b88f", "#d9d9d9"]
    for kind, shade in zip(kinds, shades):
        counts = []
        for designer in ["A", "B", "C"]:
            number = 0
            for row in every:
                if row["designer"] != designer:
                    continue
                for line in (row["which_fail"] or "").split(" | "):
                    if not line:
                        continue
                    found = "interface" if "data link" in line else "downlink" if "downlink" in line else "temperature" if "temperature" in line else "optics" if ("telescope" in line or "pixel" in line) else "other"
                    if found == kind:
                        number += 1
            counts.append(number)
        bars = axis.barh([NAMES[designer].replace("\n", " ") for designer in ["A", "B", "C"]], counts, left=bottoms, color=shade, label=kind, edgecolor="white", linewidth=2)
        for bar, count in zip(bars, counts):
            if count >= 2:
                axis.text(bar.get_x() + bar.get_width() / 2, bar.get_y() + bar.get_height() / 2, "%d" % count, ha="center", va="center", fontsize=11)
        bottoms = [bottom + count for bottom, count in zip(bottoms, counts)]
    axis.invert_yaxis()
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_xlabel("failing checks, all 29 sentences")
    axis.legend(frameon=False, ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    axis.set_title("What the AI alone gets wrong is what the catalogue tool does not show it", loc="left", fontweight="bold", fontsize=14)
    figure.tight_layout()
    figure.savefig(os.path.join(HERE, "figures", "kinds_of_failure.png"), dpi=160)
    plt.close(figure)
    print("3 figures")


if __name__ == "__main__":
    main()
