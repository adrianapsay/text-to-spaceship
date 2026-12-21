"""Engineering figures drawn from saved designs: budgets, spectra, margins, interface matrices, bracket stress.
    python v6/docs/summary/portfolio/technical/make_technical.py <out folder>"""
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
for path in ("/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "/usr/share/fonts/opentype/inter/Inter-Bold.otf"):
    if os.path.exists(path):
        font_manager.fontManager.addfont(path)
plt.rcParams["font.family"] = "Inter"
plt.rcParams["font.size"] = 15
INK, MUTED, GRID, BG = "#191919", "#666666", "#dddbd4", "#f3f2ee"
BLUE, ORANGE, TEAL, YELLOW, PINK, GREEN, RED, GREY = "#2f80ed", "#f47230", "#19b88f", "#f2b100", "#ec6fa5", "#12a150", "#d64036", "#9a9a9a"
DESIGNS = [("n4-techdemo", "12U technology demonstrator"), ("t5-radar-eclipse", "3U radar"), ("t1-earth-imager", "6U Earth imager")]


def load(name):
    return json.load(open(os.path.join(V6, "site", "designs", name + ".json"), encoding="utf-8"))


def figure(title, subtitle, size=(13.3, 7.5)):
    fig = plt.figure(figsize=size, dpi=180, facecolor=BG)
    fig.text(0.05, 0.93, title, fontsize=27, fontweight="bold", color=INK, va="top")
    fig.text(0.05, 0.855, subtitle, fontsize=14.5, color=MUTED, va="top")
    return fig


def tidy(axis):
    axis.set_facecolor(BG)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axis.spines[side].set_color("#b9b6ad")
    axis.tick_params(colors=INK, length=0)
    axis.grid(color=GRID, linewidth=1)
    axis.set_axisbelow(True)


def short(name, limit=34):
    name = name.split(" (")[0]
    return name if len(name) <= limit else name[:limit - 1] + "…"


def done(fig, name):
    fig.savefig(os.path.join(OUT, "t2s_tech_" + name + ".jpg"), facecolor=BG, pil_kwargs={"quality": 92})
    plt.close(fig)
    print(name)


number = 1
for design_name, label in DESIGNS:
    design = load(design_name)
    charts = design["charts"]
    tag = design_name.split("-")[0]

    power = charts["power"]
    loads = sorted(power["loads"], key=lambda row: row["w_avg"])[-9:]
    fig = figure("Power budget", "%s. Average load %.2f W against %.1f W of panel. Orbit %.0f min, %.0f in eclipse. Margin %+.0f %% (target %.0f %%)." % (label, power["load_avg_w"], power["panel_w"], power["orbit_min"], power["eclipse_min"], power["margin_pct"], power["margin_target_pct"]))
    axis = fig.add_axes([0.36, 0.12, 0.58, 0.66])
    axis.barh([short(row["name"]) for row in loads], [row["w_on"] for row in loads], color="#c9d9f2", height=0.62, label="when on")
    axis.barh([short(row["name"]) for row in loads], [row["w_avg"] for row in loads], color=BLUE, height=0.62, label="orbit average")
    axis.set_xlabel("Power, W")
    axis.legend(frameon=False, loc="lower right")
    tidy(axis)
    done(fig, "%02d_power_budget_%s" % (number, tag))
    number += 1

    rows = sorted(charts["mass"]["rows"], key=lambda row: row["kg"])[-11:]
    fig = figure("Mass budget", "%s. Total %.2f kg with %.2f kg of harness, against the %.0f kg limit for this size." % (label, charts["mass"]["total_kg"], charts["mass"]["harness_kg"], charts["mass"]["limit_kg"]))
    axis = fig.add_axes([0.36, 0.12, 0.58, 0.66])
    colour_of = {"payload": BLUE, "structure": "#7a838c", "propulsion": GREEN, "battery": ORANGE, "eps": ORANGE, "solar": ORANGE, "obc": PINK}
    axis.barh([short(row["name"]) for row in rows], [row["kg"] for row in rows], color=[colour_of.get(row["slot"], TEAL if "radio" in row["slot"] or "antenna" in row["slot"] else YELLOW) for row in rows], height=0.62)
    for index, row in enumerate(rows):
        axis.text(row["kg"], index, "  %.2f kg" % row["kg"], va="center", fontsize=13, color=INK)
    axis.set_xlabel("Mass, kg")
    axis.set_xlim(0, max(row["kg"] for row in rows) * 1.18)
    tidy(axis)
    done(fig, "%02d_mass_budget_%s" % (number, tag))
    number += 1

    thermal = charts["thermal"]
    parts = [part for part in thermal["parts"] if part.get("range_c")][:11]
    fig = figure("Thermal check", "%s. One-temperature balance: %.0f °C cold case, %.0f °C nominal, %.0f °C hot case. Bars are each part's published range." % (label, thermal["cold_c"], thermal["nominal_c"], thermal["hot_c"]))
    axis = fig.add_axes([0.36, 0.12, 0.58, 0.66])
    axis.axvspan(thermal["cold_c"], thermal["hot_c"], color="#fbd9c8", zorder=0)
    axis.axvline(thermal["nominal_c"], color=ORANGE, linewidth=2.5)
    for index, part in enumerate(parts):
        low, high = part["range_c"]
        bad = low > thermal["cold_c"] or high < thermal["hot_c"]
        axis.barh(index, high - low, left=low, color=RED if bad else "#8d949c", height=0.55)
    axis.set_yticks(range(len(parts)))
    axis.set_yticklabels([short(part["name"]) for part in parts])
    axis.set_xlabel("Temperature, °C")
    tidy(axis)
    done(fig, "%02d_thermal_ranges_%s" % (number, tag))
    number += 1

    vibration = charts["vibration"]
    whole = design["whole_satellite"]
    fig = figure("Random vibration", "%s. %s. First mode %.0f Hz against the %.0f Hz guide. %.1f g rms at test level." % (label, design["structure_environment"], whole["f1_hz"], whole["f1_guidance_hz"], vibration["grms_qual"]))
    axis = fig.add_axes([0.09, 0.14, 0.86, 0.62])
    axis.loglog([point[0] for point in vibration["spectrum_qual"]], [point[1] for point in vibration["spectrum_qual"]], color=BLUE, linewidth=3.5, label="test level")
    axis.loglog([point[0] for point in vibration["spectrum_limit"]], [point[1] for point in vibration["spectrum_limit"]], color="#8fb6ee", linewidth=3, linestyle="--", label="flight level")
    axis.axvspan(20, whole["f1_guidance_hz"], color="#fbd9c8", zorder=0)
    twin = axis.twinx()
    for mode in vibration["modes"]:
        twin.vlines(mode["f_hz"], 0, max(mode["eff_mass_frac"]), color=ORANGE, linewidth=5)
    twin.set_ylim(0, 1)
    twin.set_ylabel("Share of mass moving in the mode", color=ORANGE)
    twin.tick_params(colors=ORANGE, length=0)
    for side in ("top", "left", "bottom"):
        twin.spines[side].set_visible(False)
    twin.spines["right"].set_color(ORANGE)
    axis.set_xlim(20, 2000)
    axis.set_xlabel("Frequency, Hz")
    axis.set_ylabel("Input, g²/Hz")
    axis.legend(frameon=False, loc="lower center")
    tidy(axis)
    done(fig, "%02d_random_vibration_%s" % (number, tag))
    number += 1

    bolts = sorted(design.get("bolts") or [], key=lambda bolt: bolt["ms"])[:9]
    if bolts:
        fig = figure("Fastener margins", "%s. Each part's screws under its own launch load factor. Margin of safety 0 means just strong enough." % label)
        axis = fig.add_axes([0.36, 0.14, 0.58, 0.64])
        axis.barh([short(bolt["part"]) for bolt in bolts][::-1], [bolt["ms"] for bolt in bolts][::-1], color=TEAL, height=0.6)
        for index, bolt in enumerate(bolts[::-1]):
            axis.text(bolt["ms"], index, "  %d screws, %.0f g, %.1f N each" % (bolt["fasteners"], bolt["load_g"], bolt["force_per_screw_n"]), va="center", fontsize=12, color=MUTED)
        axis.set_xscale("log")
        axis.set_xlabel("Margin of safety (log scale)")
        axis.set_xlim(min(bolt["ms"] for bolt in bolts) * 0.5, max(bolt["ms"] for bolt in bolts) * 30)
        tidy(axis)
        done(fig, "%02d_fastener_margins_%s" % (number, tag))
        number += 1

    cables = (design["scene"].get("hardware") or {}).get("cables") or []
    names = []
    for cable in cables:
        for end in (cable["from"], cable["to"]):
            if end not in names:
                names.append(end)
    if names:
        fig = figure("Who is wired to whom", "%s. %d cables routed, %.0f mm in all. Orange is power, blue is data." % (label, len(cables), sum(cable["length_mm"] for cable in cables)), size=(11, 10))
        axis = fig.add_axes([0.34, 0.06, 0.6, 0.6])
        axis.set_xlim(-0.5, len(names) - 0.5)
        axis.set_ylim(len(names) - 0.5, -0.5)
        for index in range(len(names)):
            axis.add_patch(plt.Rectangle((index - 0.46, index - 0.46), 0.92, 0.92, color="#d9d6ce"))
        for cable in cables:
            row, column = names.index(cable["from"]), names.index(cable["to"])
            for a, b in ((row, column), (column, row)):
                axis.add_patch(plt.Rectangle((b - 0.46, a - 0.46), 0.92, 0.92, color=ORANGE if cable["kind"] == "power" else BLUE))
        axis.set_xticks(range(len(names)))
        axis.set_yticks(range(len(names)))
        axis.set_xticklabels([short(name, 24) for name in names], rotation=55, ha="left", fontsize=12)
        axis.set_yticklabels([short(name, 30) for name in names], fontsize=12)
        axis.xaxis.tick_top()
        axis.set_facecolor(BG)
        axis.tick_params(length=0)
        for side in ("top", "right", "left", "bottom"):
            axis.spines[side].set_visible(False)
        done(fig, "%02d_interface_matrix_%s" % (number, tag))
        number += 1

twelve = load("n4-techdemo")
cables = sorted(twelve["scene"]["hardware"]["cables"], key=lambda cable: cable["length_mm"])
fig = figure("Harness: every cable, by length", "12U technology demonstrator. %d cables, %d wires. Routed along the walls, clear of every part." % (len(cables), sum(cable["wires"] for cable in cables)))
axis = fig.add_axes([0.44, 0.12, 0.5, 0.66])
axis.barh(["%s → %s" % (short(cable["from"], 22), short(cable["to"], 22)) for cable in cables], [cable["length_mm"] for cable in cables], color=[ORANGE if cable["kind"] == "power" else BLUE for cable in cables], height=0.62)
axis.set_xlabel("Length, mm")
axis.tick_params(axis="y", labelsize=11.5)
tidy(axis)
done(fig, "%02d_harness_lengths" % number)
number += 1

for index, bracket in enumerate(twelve["brackets"][:2]):
    vertices = [bracket["v"][i:i + 3] for i in range(0, len(bracket["v"]), 3)]
    faces = [bracket["f"][i:i + 3] for i in range(0, len(bracket["f"]), 3)]
    stress = bracket["vm_mpa"]
    fig = figure("A bracket the tool designed", "%s. %.1f g, first mode %.0f Hz, peak stress %.2f MPa under its part's launch load." % (short(bracket["label"], 60), bracket["mass_g"], bracket["f1_hz"], bracket["sigma_mpa"]))
    axis = fig.add_axes([0.08, 0.02, 0.78, 0.8], projection="3d")
    cmap = plt.get_cmap("turbo")
    top = max(stress) or 1.0
    polygons = [[vertices[i] for i in face] for face in faces]
    colours = [cmap(0.08 + 0.84 * (sum(stress[i] for i in face) / 3.0) / top) for face in faces]
    axis.add_collection3d(Poly3DCollection(polygons, facecolors=colours, edgecolors=(0, 0, 0, 0.12), linewidths=0.2))
    xs, ys, zs = [v[0] for v in vertices], [v[1] for v in vertices], [v[2] for v in vertices]
    span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)) / 2
    axis.set_xlim(sum(xs) / len(xs) - span, sum(xs) / len(xs) + span)
    axis.set_ylim(sum(ys) / len(ys) - span, sum(ys) / len(ys) + span)
    axis.set_zlim(sum(zs) / len(zs) - span, sum(zs) / len(zs) + span)
    axis.view_init(elev=24, azim=-58 + 70 * index)
    axis.set_axis_off()
    axis.set_facecolor(BG)
    bar = fig.add_axes([0.88, 0.2, 0.02, 0.5])
    bar.imshow([[1 - i / 99.0] for i in range(100)], aspect="auto", cmap=cmap, extent=(0, 1, 0, top), vmin=-0.095, vmax=1.095)
    bar.set_xticks([])
    bar.yaxis.tick_right()
    bar.set_ylabel("von Mises stress, MPa")
    bar.yaxis.set_label_position("right")
    done(fig, "%02d_bracket_stress_%d" % (number, index + 1))
    number += 1

properties = twelve["mass_properties"]
fig = figure("Balance", "12U technology demonstrator. Centre of mass %.1f mm from the centre; the standard allows ±%.0f, ±%.0f and ±%.0f mm. Principal inertias %.3f, %.3f, %.3f kg·m²." % (properties["com_offset_mm"], properties["com_box_mm"][0], properties["com_box_mm"][1], properties["com_box_mm"][2], properties["principal_kgm2"][0], properties["principal_kgm2"][1], properties["principal_kgm2"][2]))
for index, (a, b, title) in enumerate([(0, 1, "x against y"), (0, 2, "x against z"), (1, 2, "y against z")]):
    axis = fig.add_axes([0.07 + index * 0.31, 0.12, 0.26, 0.6])
    box = properties["com_box_mm"]
    axis.add_patch(plt.Rectangle((-box[a], -box[b]), 2 * box[a], 2 * box[b], color="#cfe0f8"))
    axis.plot([properties["com_mm"][a]], [properties["com_mm"][b]], "o", color=INK, markersize=16)
    axis.axhline(0, color="#b9b6ad", linewidth=1)
    axis.axvline(0, color="#b9b6ad", linewidth=1)
    axis.set_xlim(-90, 90)
    axis.set_ylim(-90, 90)
    axis.set_aspect("equal")
    axis.set_title(title + ", mm", fontsize=15, color=INK)
    tidy(axis)
done(fig, "%02d_balance" % number)
number += 1

fig = figure("Six layouts tried, ranked", "12U technology demonstrator. Two search algorithms, three seeds each. A layout is certified only when all seven checks pass.")
axis = fig.add_axes([0.1, 0.14, 0.84, 0.62])
variants = twelve["variants"]
axis.bar([variant["variant_id"] for variant in variants], [variant["fill_pct"] for variant in variants], color=[GREEN if variant["certified"] else "#c9c6bd" for variant in variants], width=0.62)
for index, variant in enumerate(variants):
    axis.text(index, variant["fill_pct"] + 0.6, "%d of %d checks\ncentre of mass %.0f mm off" % (variant["checks_passed"], variant["checks_total"], variant["com_offset_mm"]), ha="center", fontsize=12, color=INK)
axis.set_ylabel("Volume used, %")
axis.set_ylim(0, max(variant["fill_pct"] for variant in variants) * 1.3)
tidy(axis)
done(fig, "%02d_layouts_compared" % number)
number += 1

shown = 0
for stage in twelve["stages"]:
    for item in stage["items"]:
        if not item.get("equation") or not item.get("inputs") or shown >= 3 or len(item["inputs"]) < 3:
            continue
        fig = figure("Show the working", "Every number on the page opens to its equation, its inputs and where each input came from.", size=(13.3, 7.5))
        fig.text(0.05, 0.70, item["title"], fontsize=24, fontweight="bold", color=BLUE)
        fig.text(0.05, 0.60, item["equation"], fontsize=22, color=INK, family="DejaVu Sans")
        fig.text(0.05, 0.50, "= %s %s" % (item["value"], item.get("unit") or ""), fontsize=30, fontweight="bold", color=INK)
        y = 0.38
        for value in item["inputs"][:5]:
            number_text = ("%.4g" % value["value"]) if isinstance(value["value"], (int, float)) else str(value["value"])
            fig.text(0.05, y, "%s = %s %s" % (value["name"], number_text, value.get("unit") or ""), fontsize=16, color=INK, family="DejaVu Sans")
            fig.text(0.42, y, short(value.get("source") or "", 70), fontsize=14, color=MUTED)
            y -= 0.062
        done(fig, "%02d_working_%d" % (number, shown + 1))
        number += 1
        shown += 1
