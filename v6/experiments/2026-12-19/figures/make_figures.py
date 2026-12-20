"""Draws the figures of 2026-12-19 from the data files beside them. Run from the repository root:
    python v6/experiments/2026-12-19/figures/make_figures.py
"""
import csv
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
INK = "#191919"
MUTED = "#666666"
GRID = "#e4e4e4"
SETS = [("set1_tuned", "Tuned on these (7)", "#257de0"), ("set1_held_out", "Held out, Dec 1 (2)", "#f47230"), ("set2_held_out", "Held out, Dec 19 (10)", "#00b894")]


def names():
    out = {}
    for file_name in ("flown.json", "flown_set2.json"):
        for flown in json.load(open(os.path.join(V6, "reference", file_name), encoding="utf-8")):
            out[flown["id"]] = "%s (%gU)" % (flown["name"].split(" (")[0], flown["size_u"])
    return out


def mass_against_flown():
    rows = [row for row in csv.DictReader(open(os.path.join(V6, "experiments", "three_designers", "scores.csv"))) if row["designer"] == "A" and row["mass_ratio"]]
    label = names()
    ordered = []
    for key, title, colour in SETS:
        group = sorted([row for row in rows if row["set"] == key], key=lambda row: float(row["mass_ratio"]))
        ordered += [(row, colour) for row in group]
    figure, axis = plt.subplots(figsize=(8.2, 6.4), dpi=160)
    axis.axvspan(0.7, 1.3, color="#f1f1f1", zorder=0)
    axis.axvline(1.0, color=MUTED, linewidth=1, zorder=1)
    for position, (row, colour) in enumerate(ordered):
        value = float(row["mass_ratio"])
        axis.plot([1.0, value], [position, position], color=colour, linewidth=2, solid_capstyle="round", zorder=2)
        axis.plot([value], [position], "o", color=colour, markersize=8, markeredgecolor="white", markeredgewidth=1.5, zorder=3)
        axis.text(value + (0.03 if value >= 1 else -0.03), position, "%.2f" % value, va="center", ha="left" if value >= 1 else "right", fontsize=9, color=INK)
    axis.set_yticks(range(len(ordered)))
    axis.set_yticklabels([label[row["satellite"]] for row, colour in ordered], fontsize=9, color=INK)
    axis.invert_yaxis()
    axis.set_xlim(0.3, 1.65)
    axis.set_xlabel("Mass of the T2S design / mass of the satellite that flew", fontsize=10, color=MUTED)
    axis.text(1.0, -1.1, "same as flown", ha="center", fontsize=8.5, color=MUTED)
    axis.text(0.705, len(ordered) - 0.35, "within 30 %", fontsize=8.5, color=MUTED, va="bottom")
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(axis="both", length=0, colors=MUTED)
    axis.grid(axis="x", color=GRID, linewidth=0.6)
    axis.set_axisbelow(True)
    handles = [plt.Line2D([0], [0], marker="o", color=colour, linewidth=2, markersize=7, markeredgecolor="white", label=title) for key, title, colour in SETS]
    figure.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.012, 0.915), ncol=3, frameon=False, fontsize=9, labelcolor=INK, handletextpad=0.5, columnspacing=1.6)
    figure.suptitle("The mass match does not carry over to satellites the code has never seen", x=0.02, y=0.985, ha="left", fontsize=12.5, color=INK, weight="bold")
    figure.text(0.02, 0.925, "Fixed picker, V7 code, 19 flown CubeSats with a published mass. No layout packed.", fontsize=9.5, color=MUTED)
    figure.tight_layout(rect=(0, 0, 1, 0.86))
    figure.savefig(os.path.join(HERE, "mass_against_flown.png"), facecolor="white")
    plt.close(figure)


PARTS = [("payload", "Payload", "#257de0"), ("structure", "Structure", "#f47230"), ("power", "Power", "#00b894"), ("attitude", "Attitude", "#f2a600"),
         ("radio", "Radio", "#ee7fac"), ("computer", "Computer", "#008a17"), ("propulsion", "Propulsion", "#6a4ce2"), ("other", "Harness and other", "#ec4647")]


def where_the_mass_goes():
    rows = list(csv.DictReader(open(os.path.join(os.path.dirname(HERE), "mass_breakdown.csv"))))
    order = {"set1_tuned": 0, "set1_held_out": 1, "set2_held_out": 2}
    rows.sort(key=lambda row: (int(float(row["size_u"])), order[row["set"]], float(row["mass_t2s_kg"])))
    figure, axis = plt.subplots(figsize=(8.6, 7.2), dpi=160)
    for position, row in enumerate(rows):
        left = 0.0
        for key, title, colour in PARTS:
            width = float(row[key + "_kg"])
            if width > 0:
                axis.barh(position, width, left=left, height=0.62, color=colour, edgecolor="white", linewidth=1.2)
            left += width
        if row["mass_flown_kg"]:
            flown = float(row["mass_flown_kg"])
            axis.plot([flown, flown], [position - 0.42, position + 0.42], color=INK, linewidth=2.2, solid_capstyle="butt", zorder=4)
    axis.set_yticks(range(len(rows)))
    axis.set_yticklabels(["%s (%sU)%s" % (row["name"].split(" (")[0], int(float(row["size_u"])), "" if row["set"] == "set1_tuned" else " *") for row in rows], fontsize=9, color=INK)
    axis.invert_yaxis()
    axis.set_xlabel("Mass, kg", fontsize=10, color=MUTED)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(axis="both", length=0, colors=MUTED)
    axis.grid(axis="x", color=GRID, linewidth=0.6)
    axis.set_axisbelow(True)
    handles = [plt.Rectangle((0, 0), 1, 1, color=colour, label=title) for key, title, colour in PARTS]
    handles.append(plt.Line2D([0], [0], color=INK, linewidth=2.2, label="Mass that flew"))
    figure.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.012, 0.925), ncol=5, frameon=False, fontsize=8.5, labelcolor=INK, handlelength=1.2, columnspacing=1.2)
    figure.suptitle("The bus weighs the same whatever the mission: only the payload moves", x=0.02, y=0.985, ha="left", fontsize=12.5, color=INK, weight="bold")
    figure.text(0.02, 0.94, "Fixed picker, V7 code, by subsystem. * = satellite the code was not tuned on. No mark = flown mass not published.", fontsize=9, color=MUTED)
    figure.tight_layout(rect=(0, 0, 1, 0.86))
    figure.savefig(os.path.join(HERE, "where_the_mass_goes.png"), facecolor="white")
    plt.close(figure)


ATTITUDE_CLASSES = [("three_axis_star_tracker", "Wheels and\nstar tracker"), ("three_axis_wheels", "Wheels,\nno star tracker"), ("magnetic_only", "Magnetic\nonly"), ("passive_magnetic", "Passive\nmagnet")]


def attitude_grid():
    scores = json.load(open(os.path.join(V6, "experiments", "three_designers", "scores.json"), encoding="utf-8"))
    counts = {}
    scored = 0
    for score in scores:
        if score["designer"] != "A":
            continue
        flown_class = score["result"]["flown"].get("attitude")
        chosen_class = score["result"]["v6"].get("attitude")
        if flown_class is None:
            continue
        scored += 1
        counts[(flown_class, chosen_class)] = counts.get((flown_class, chosen_class), 0) + 1
    keys = [key for key, title in ATTITUDE_CLASSES]
    figure, axis = plt.subplots(figsize=(6.4, 5.2), dpi=160)
    largest = max(counts.values())
    for row_index, flown_class in enumerate(keys):
        for column_index, chosen_class in enumerate(keys):
            count = counts.get((flown_class, chosen_class), 0)
            shade = 0.12 + 0.78 * count / largest if count else 0.0
            axis.add_patch(plt.Rectangle((column_index + 0.04, row_index + 0.04), 0.92, 0.92, color="#257de0", alpha=shade, linewidth=0))
            if row_index == column_index:
                axis.add_patch(plt.Rectangle((column_index + 0.04, row_index + 0.04), 0.92, 0.92, fill=False, edgecolor=INK, linewidth=1.2))
            axis.text(column_index + 0.5, row_index + 0.5, str(count) if count else "0", ha="center", va="center", fontsize=15, color="white" if shade > 0.55 else (INK if count else "#bbbbbb"))
    axis.set_xlim(0, len(keys))
    axis.set_ylim(len(keys), 0)
    axis.set_xticks([index + 0.5 for index in range(len(keys))])
    axis.set_yticks([index + 0.5 for index in range(len(keys))])
    axis.set_xticklabels([title for key, title in ATTITUDE_CLASSES], fontsize=9, color=INK)
    axis.set_yticklabels([title for key, title in ATTITUDE_CLASSES], fontsize=9, color=INK)
    axis.xaxis.tick_top()
    axis.xaxis.set_label_position("top")
    axis.set_xlabel("What T2S chose", fontsize=10, color=MUTED, labelpad=10)
    axis.set_ylabel("What flew", fontsize=10, color=MUTED, labelpad=10)
    axis.tick_params(length=0)
    for side in ("top", "right", "bottom", "left"):
        axis.spines[side].set_visible(False)
    matches = sum(count for (flown_class, chosen_class), count in counts.items() if flown_class == chosen_class)
    figure.suptitle("Attitude control: %d of %d match the satellite that flew" % (matches, scored), x=0.02, ha="left", fontsize=12, color=INK, fontweight="bold")
    figure.text(0.02, 0.03, "Outlined squares are matches. Fixed picker, all three sets together.\n4 of 21 are not scored: the source does not state the class.", fontsize=8, color=MUTED, ha="left")
    figure.tight_layout(rect=(0, 0.08, 1, 0.95))
    figure.savefig(os.path.join(HERE, "attitude_grid.png"), facecolor="white")
    plt.close(figure)


def ratios_by_measure():
    scores = json.load(open(os.path.join(V6, "experiments", "three_designers", "scores.json"), encoding="utf-8"))
    key = json.load(open(os.path.join(V6, "experiments", "three_designers", "key.json"), encoding="utf-8"))
    measures = [("mass", "Mass"), ("battery", "Battery energy"), ("solar", "Solar power"), ("load", "Average load")]
    groups = [("Tuned on these", "#257de0", True), ("Never seen", "#f47230", False)]
    figure, axis = plt.subplots(figsize=(8.2, 4.4), dpi=160)
    axis.axvspan(0.7, 1.3, color="#f1f1f1", zorder=0)
    axis.axvline(1.0, color=MUTED, linewidth=1, zorder=1)
    for row_index, (measure, title) in enumerate(measures):
        every = []
        for group_index, (group_title, colour, tuned) in enumerate(groups):
            values = []
            for score in scores:
                if score["designer"] != "A":
                    continue
                if (key[score["sentence_id"]]["set"] == "set1_tuned") != tuned:
                    continue
                value = score["result"]["compare"].get(measure)
                if value is not None:
                    values.append(value)
            every += values
            offset = -0.16 if tuned else 0.16
            axis.scatter(values, [row_index + offset] * len(values), s=52, color=colour, edgecolor="white", linewidth=1.2, zorder=3, label=group_title if row_index == 0 else None)
        middle = sorted(every)[len(every) // 2] if len(every) % 2 else sum(sorted(every)[len(every) // 2 - 1:len(every) // 2 + 1]) / 2.0
        axis.plot([middle, middle], [row_index - 0.34, row_index + 0.34], color=INK, linewidth=2, zorder=4)
        axis.text(3.35, row_index, "median %.2f, %d scored" % (middle, len(every)), va="center", ha="left", fontsize=9, color=INK)
    axis.set_xscale("log")
    axis.set_xlim(0.18, 3.2)
    axis.set_xticks([0.25, 0.5, 0.7, 1.0, 1.3, 2.0, 3.0])
    axis.set_xticklabels(["0.25", "0.5", "0.7", "1", "1.3", "2", "3"], fontsize=9, color=INK)
    axis.minorticks_off()
    axis.set_yticks(range(len(measures)))
    axis.set_yticklabels([title for measure, title in measures], fontsize=10, color=INK)
    axis.set_ylim(len(measures) - 0.5, -0.5)
    axis.set_xlabel("T2S design over the satellite that flew (1 = the same; log scale)", fontsize=9, color=MUTED)
    axis.tick_params(length=0)
    for side in ("top", "right", "left"):
        axis.spines[side].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.legend(loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=2, frameon=False, fontsize=9, handletextpad=0.3, columnspacing=1.4)
    figure.suptitle("Solar power and load come out low against what flew (few sources state them)", x=0.02, y=0.99, ha="left", fontsize=12, color=INK, fontweight="bold")
    figure.text(0.02, 0.015, "Each dot is one satellite whose source states the value. The black bar is the median of all dots in the row. Grey band: within 30 %.", fontsize=8, color=MUTED, ha="left")
    figure.tight_layout(rect=(0, 0.04, 0.80, 0.93))
    figure.savefig(os.path.join(HERE, "ratios_by_measure.png"), facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    mass_against_flown()
    where_the_mass_goes()
    print("wrote figures to", HERE)
    attitude_grid()
    ratios_by_measure()
