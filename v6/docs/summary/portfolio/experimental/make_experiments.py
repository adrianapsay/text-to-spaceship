"""Experimental graphics: data drawn as pattern, and type-only posters.
    python v6/docs/summary/portfolio/experimental/make_experiments.py <out> <flown page data folder> <raw ui screenshots>
The flown page data is the folder of flown-sXX.json files (page data of the 21 flown-mission designs)."""
import csv
import glob
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
OUT, FLOWN, UI = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
W, H = 2400, 1350
CREAM, INK, DARK = (243, 242, 238), (25, 25, 25), (18, 20, 24)
MUTED = (120, 120, 120)
BLUE, ORANGE, TEAL, YELLOW, PINK, GREEN, RED, GREY = (47, 128, 237), (244, 114, 48), (25, 184, 143), (242, 177, 0), (236, 111, 165), (18, 161, 80), (214, 64, 54), (150, 150, 150)
WHITE = (255, 255, 255)
FONTS = "/usr/share/fonts/opentype/inter/"
GROUP = {"payload": BLUE, "camera": BLUE, "eps": ORANGE, "battery": ORANGE, "radio": TEAL, "antenna": TEAL, "obc": PINK, "propulsion": GREEN}
STATUS = {"pass": GREEN, "fail": RED, "estimate": YELLOW, "estimate_concern": YELLOW, "unproven": GREY, "not_checked": (70, 70, 70), "given": (200, 198, 190)}


def font(size, weight="Bold"):
    path = FONTS + "InterDisplay-%s.otf" % weight
    return ImageFont.truetype(path if os.path.exists(path) else FONTS + "Inter-%s.otf" % weight, size)


def canvas(background=CREAM):
    image = Image.new("RGB", (W, H), background)
    return image, ImageDraw.Draw(image)


def save(image, name):
    image.save(os.path.join(OUT, "t2s_x_" + name + ".jpg"), quality=92)
    print(name)


def head(draw, text, y=100, size=110, fill=INK, x=120):
    for line in text.split("\n"):
        draw.text((x, y), line, font=font(size), fill=fill)
        y += int(size * 1.12)
    return y


def small(draw, text, y, size=46, fill=MUTED, x=124):
    for line in text.split("\n"):
        draw.text((x, y), line, font=font(size, "Regular"), fill=fill)
        y += int(size * 1.35)
    return y


key = json.load(open(os.path.join(V6, "experiments", "three_designers", "key.json"), encoding="utf-8"))
names = {}
for file_name in ("flown.json", "flown_set2.json"):
    for flown in json.load(open(os.path.join(V6, "reference", file_name), encoding="utf-8")):
        names[flown["id"]] = flown["name"].split(" (")[0]
flown_designs = []
for sentence_id in sorted(key):
    path = os.path.join(FLOWN, "flown-" + sentence_id + ".json")
    if os.path.exists(path):
        flown_designs.append((names[key[sentence_id]["satellite"]], json.load(open(path, encoding="utf-8"))))
layout_rows = {row["sentence_id"]: row for row in csv.DictReader(open(os.path.join(V6, "experiments", "2026-12-19", "flown_layouts", "flown_layouts.csv"), encoding="utf-8"))}
mass_rows = list(csv.DictReader(open(os.path.join(V6, "experiments", "2026-12-19", "mass_breakdown.csv"), encoding="utf-8")))
saved = []
for path in sorted(glob.glob(os.path.join(V6, "site", "designs", "*.json"))):
    if ".fields" in path or os.path.basename(path) in ("index.json", "local.json", "flown.json"):
        continue
    saved.append(json.load(open(path, encoding="utf-8")))
twelve = json.load(open(os.path.join(V6, "site", "designs", "n4-techdemo.json"), encoding="utf-8"))

# 01 DNA: each design as a strip of colour bands along its long axis
image, draw = canvas(DARK)
head(draw, "21 satellites, one stripe each", fill=WHITE)
strip_w = (W - 240) // len(flown_designs)
for index, (name, design) in enumerate(flown_designs):
    scene = design["scene"]
    x = 120 + index * strip_w
    top, bottom = 330, 1130
    lo, hi = scene["lo"][2], scene["hi"][2]
    for mesh in sorted(scene["meshes"], key=lambda m: min(m["v"][2::3])):
        zs = mesh["v"][2::3]
        y0 = bottom - (max(zs) - lo) / (hi - lo) * (bottom - top)
        y1 = bottom - (min(zs) - lo) / (hi - lo) * (bottom - top)
        draw.rectangle((x + 8, y0, x + strip_w - 8, max(y1 - 3, y0 + 1)), fill=GROUP.get(mesh["category"], YELLOW))
small(draw, "Each stripe is one real mission's sentence, designed by the tool. Colour is subsystem, height is where it sits.", 1200, fill=(170, 170, 170))
save(image, "01_stripes_21_satellites")

# 02 report card
image, draw = canvas()
head(draw, "Report cards")
stage_titles = ["Needs", "Parts", "Power", "Layout", "Structure", "Thermal", "Orbit", "Build"]
cubes = [d for d in saved if d.get("kind") == "cubesat" and d.get("stages")][:12]
cell_w, cell_h = 190, 66
for column, title in enumerate(stage_titles):
    draw.text((760 + column * cell_w + cell_w / 2, 300), title, font=font(38, "Medium"), fill=INK, anchor="mm")
for row, design in enumerate(cubes):
    y = 350 + row * (cell_h + 8)
    draw.text((730, y + cell_h / 2), design["statement"][:38].rstrip() + ("…" if len(design["statement"]) > 38 else ""), font=font(32, "Regular"), fill=INK, anchor="rm")
    for column, stage in enumerate(design["stages"][:8]):
        draw.rounded_rectangle((760 + column * cell_w + 5, y, 760 + (column + 1) * cell_w - 5, y + cell_h), radius=14, fill=STATUS.get(stage["status"], GREY))
small(draw, "Green passes. Red fails. Yellow is an estimate. Grey has no published data. No design gets straight greens, and the page says so.", 1250, size=40)
save(image, "02_report_cards")

# 03 one design as dots
image, draw = canvas(DARK)
head(draw, "One design. Every check.", fill=WHITE)
items = [item for stage in twelve["stages"] for item in stage["items"]]
order = ["pass", "estimate", "estimate_concern", "given", "unproven", "not_checked", "fail"]
items.sort(key=lambda item: order.index(item["status"]) if item["status"] in order else 9)
columns = 23
for index, item in enumerate(items):
    cx = 150 + (index % columns) * 94
    cy = 400 + (index // columns) * 94
    draw.ellipse((cx - 34, cy - 34, cx + 34, cy + 34), fill=STATUS.get(item["status"], GREY))
small(draw, "%d rows on the page for a 12U design. Red ones fail. The tool shows them first." % len(items), 1220, fill=(170, 170, 170), size=48)
save(image, "03_every_check_as_dots")

# 04 fix log strip
image, draw = canvas()
head(draw, "47 tries. 2 keepers.")
for index, swap in enumerate(twelve["fix_log"]):
    x = 120 + (index % 16) * 135
    y = 380 + (index // 16) * 230
    draw.rounded_rectangle((x, y, x + 112, y + 190), radius=20, fill=GREEN if swap.get("kept") else (224, 221, 213))
small(draw, "Every part swap the tool tried on one design. It keeps a swap only when it fixes a failing check.", 1120, size=48)
save(image, "04_fix_log_tiles")

# 05 sentences wall
image, draw = canvas(DARK)
y = 90
palette = [BLUE, ORANGE, TEAL, YELLOW, PINK, WHITE]
for index, design in enumerate([d for d in saved if d.get("statement")][:13]):
    text = design["statement"]
    size = 66
    while draw.textlength(text, font=font(size, "Medium")) > W - 240 and size > 30:
        size -= 2
    draw.text((120, y), text, font=font(size, "Medium"), fill=palette[index % len(palette)])
    y += int(size * 1.42)
save(image, "05_sentences_wall")

# 06 frequency bars
image, draw = canvas()
head(draw, "Does it survive the shake?")
rows = sorted(layout_rows.values(), key=lambda row: float(row["f1_hz"]))
bar_w = (W - 240) // len(rows)
for index, row in enumerate(rows):
    value = float(row["f1_hz"])
    height = int(620 * math.log10(value / 30) / math.log10(700 / 30))
    x = 120 + index * bar_w
    draw.rounded_rectangle((x + 8, 1080 - height, x + bar_w - 8, 1080), radius=12, fill=RED if value < 100 else BLUE)
line_y = 1080 - int(620 * math.log10(100 / 30) / math.log10(700 / 30))
draw.line((120, line_y, W - 120, line_y), fill=INK, width=6)
draw.text((W - 120, line_y - 16), "100 Hz", font=font(54), fill=INK, anchor="rb")
small(draw, "First vibration frequency of 21 designs. The five in red are all 6U and fall under the guide.", 1170, size=48)
save(image, "06_shake_bars")

# 07 how full
image, draw = canvas(BLUE)
head(draw, "How full is the box?", fill=WHITE)
for index, sentence_id in enumerate(sorted(layout_rows)):
    fill = float(layout_rows[sentence_id]["fill_pct"]) / 100.0
    x = 120 + (index % 7) * 312
    y = 330 + (index // 7) * 312
    draw.rounded_rectangle((x, y, x + 270, y + 270), radius=24, outline=WHITE, width=8)
    inner = int(250 * fill)
    draw.rounded_rectangle((x + 10, y + 260 - inner, x + 260, y + 260), radius=16, fill=WHITE)
save(image, "07_how_full")

# 08 mass circles
image, draw = canvas()
head(draw, "Lighter than the real thing")
scored = [row for row in mass_rows if row["mass_flown_kg"]]
scored.sort(key=lambda row: float(row["mass_t2s_kg"]) / float(row["mass_flown_kg"]))
for index, row in enumerate(scored):
    ratio = float(row["mass_t2s_kg"]) / float(row["mass_flown_kg"])
    cx = 220 + (index % 10) * 218
    cy = 520 + (index // 10) * 330
    draw.ellipse((cx - 96, cy - 96, cx + 96, cy + 96), outline=INK, width=6)
    radius = 96 * math.sqrt(ratio)
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=BLUE if row["set"] == "set1_tuned" else ORANGE)
    draw.ellipse((cx - 96, cy - 96, cx + 96, cy + 96), outline=INK, width=6)
small(draw, "Ring: the satellite that flew. Disc: the tool's design, by mass. Blue were tuned on, orange were never seen.", 1200, size=44)
save(image, "08_mass_circles")

# 09 placeholders
image, draw = canvas(DARK)
head(draw, "17 of 21 payloads\nare placeholders", fill=WHITE)
for index, row in enumerate(mass_rows):
    x = 120 + (index % 7) * 312
    y = 430 + (index // 7) * 290
    if row["payload_is_placeholder"] == "True":
        draw.rounded_rectangle((x, y, x + 250, y + 250), radius=24, outline=(120, 120, 120), width=8)
    else:
        draw.rounded_rectangle((x, y, x + 250, y + 250), radius=24, fill=BLUE)
save(image, "09_placeholder_payloads")

# 10 catalog scatter
library = json.load(open(os.path.join(V6, "library", "library.json"), encoding="utf-8"))
image, draw = canvas(DARK)
head(draw, "The catalog, by size and weight", fill=WHITE)
cat_colour = {"adcs": YELLOW, "power": ORANGE, "comms": TEAL, "avionics": PINK, "payload": BLUE, "propulsion": GREEN}
for part in library:
    dims = part.get("dimensions_mm") or {}
    volume = (dims.get("x") or 0) * (dims.get("y") or 0) * (dims.get("z") or 0) / 1000.0
    mass = part.get("mass_g") or 0
    if volume <= 0.05 or mass <= 0.5 or part["category"] not in cat_colour:
        continue
    x = 160 + (math.log10(volume) + 1.3) / 5.6 * (W - 320)
    y = 1180 - (math.log10(mass) + 0.3) / 4.8 * 820
    if 120 < x < W - 120 and 320 < y < 1200:
        draw.ellipse((x - 17, y - 17, x + 17, y + 17), fill=cat_colour[part["category"]])
draw.text((W - 120, 1250), "bigger  \u2192", font=font(44, "Medium"), fill=(170, 170, 170), anchor="rm")
draw.text((124, 330), "\u2191  heavier", font=font(44, "Medium"), fill=(170, 170, 170))
save(image, "10_catalog_scatter")

# 11 three sizes
image, draw = canvas(BLUE)
head(draw, "Three sizes", fill=WHITE)
for index, (label, w_mm, h_mm, sub) in enumerate([("3U", 100, 340, "10 \u00d7 10 \u00d7 34 cm"), ("6U", 226, 366, "23 \u00d7 10 \u00d7 37 cm"), ("12U", 226, 366, "23 \u00d7 23 \u00d7 37 cm")]):
    cx = 500 + index * 700
    scale = 2.0
    depth = 60 if label != "12U" else 150
    draw.polygon([(cx - w_mm * scale / 2 + depth, 1120 - h_mm * scale - depth * 0.6), (cx + w_mm * scale / 2 + depth, 1120 - h_mm * scale - depth * 0.6), (cx + w_mm * scale / 2 + depth, 1120 - depth * 0.6), (cx + w_mm * scale / 2, 1120), (cx - w_mm * scale / 2, 1120), (cx - w_mm * scale / 2, 1120 - h_mm * scale)], fill=(190, 215, 250))
    draw.rectangle((cx - w_mm * scale / 2, 1120 - h_mm * scale, cx + w_mm * scale / 2, 1120), fill=WHITE)
    draw.text((cx, 1120 - h_mm * scale / 2), label, font=font(120), fill=BLUE, anchor="mm")
    draw.text((cx + depth / 2, 1190), sub, font=font(46, "Medium"), fill=WHITE, anchor="mm")
save(image, "11_three_sizes")

# 12 version tower
image, draw = canvas()
head(draw, "Seven versions,\nstacked")
versions = [("V1", "pack", (120, 130, 140)), ("V2", "brackets", (120, 130, 140)), ("V3", "real parts", TEAL), ("V4", "agent tools", ORANGE), ("V5", "one sentence", BLUE), ("V6", "scored against flown", BLUE), ("V7", "stack on rods", BLUE)]
for index, (name, what, colour) in enumerate(versions):
    y = 1180 - index * 150
    draw.rounded_rectangle((1250, y - 130, 2280, y), radius=22, fill=colour)
    draw.text((1300, y - 65), name, font=font(84), fill=WHITE, anchor="lm")
    draw.text((1500, y - 65), what, font=font(54, "Medium"), fill=WHITE, anchor="lm")
small(draw, "September to December 2026.\nEach version sits on the last.", 420, size=52)
save(image, "12_version_tower")

# 13 to 18 type only
quotes = [("Missing data\nnever counts\nas a pass.", BLUE, WHITE), ("Tuning\nflatters.", ORANGE, WHITE), ("Real parts\nor nothing.", TEAL, WHITE), ("Shake it before\nyou build it.", PINK, WHITE), ("One\nsentence.", DARK, YELLOW), ("Show the\nfailures first.", YELLOW, INK)]
for index, (text, background, ink) in enumerate(quotes):
    image, draw = canvas(background)
    lines = text.split("\n")
    size = 300
    while max(draw.textlength(line, font=font(size)) for line in lines) > W - 280 or size * 1.05 * len(lines) > H - 300:
        size -= 6
    y = (H - size * 1.05 * len(lines)) / 2 - 20
    for line in lines:
        draw.text((140, y), line, font=font(size), fill=ink)
        y += size * 1.05
    draw.text((144, H - 110), "TEXT TO SPACESHIP", font=font(36, "Medium"), fill=ink)
    save(image, "%02d_type_%s" % (13 + index, lines[0].lower().replace(" ", "_").strip(".")))

# 19 subway map
image, draw = canvas(DARK)
head(draw, "The route", fill=WHITE)
stops = ["Sentence", "Requirements", "Parts", "Budgets", "Layout", "Structure", "Build package"]
xs = [200 + index * 335 for index in range(len(stops))]
draw.line((xs[0], 720, xs[-1], 720), fill=BLUE, width=30)
draw.line((xs[5], 720, xs[5], 930, xs[2], 930, xs[2], 720), fill=ORANGE, width=22, joint="curve")
for index, stop in enumerate(stops):
    draw.ellipse((xs[index] - 46, 674, xs[index] + 46, 766), fill=WHITE, outline=BLUE, width=14)
    draw.text((xs[index], 590 if index % 2 == 0 else 590, ), stop, font=font(50, "Medium"), fill=WHITE, anchor="mm")
draw.text(((xs[2] + xs[5]) / 2, 1000), "a check fails: change a part, ride again", font=font(50, "Medium"), fill=ORANGE, anchor="mm")
save(image, "19_route_map")

# 20 stamp
image, draw = canvas()
head(draw, "A layout is certified\nonly at seven of seven")
for index in range(7):
    cx = 330 + index * 290
    draw.ellipse((cx - 120, 600, cx + 120, 840), fill=GREEN)
    draw.line((cx - 56, 724, cx - 14, 772, cx + 62, 672), fill=WHITE, width=30, joint="curve")
small(draw, "Every part clear of its neighbours, proven on the real shapes. Every part mounted. Nothing past the end plate.\nCentre of mass inside the standard's box. One miss and the layout is not called certified.", 960, size=44)
save(image, "20_seven_of_seven")

# 21 film strip of drawers
image, draw = canvas(DARK)
head(draw, "Eight stages, one click each", fill=WHITE, size=100)
shots = ["u02_drawer_requirements", "u03_drawer_parts", "u04_drawer_power", "u05_drawer_layout", "u06_drawer_structure", "u07_drawer_thermal", "u08_drawer_radiation_lifetime", "u09_drawer_build_package"]
for index, shot in enumerate(shots):
    path = os.path.join(UI, shot + ".png")
    if not os.path.exists(path):
        continue
    picture = Image.open(path).convert("RGB").crop((2250, 120, 3200, 1500)).resize((258, 375), Image.LANCZOS)
    x = 120 + (index % 8) * 272
    image.paste(picture, (x, 330))
    picture2 = Image.open(path).convert("RGB").crop((640, 220, 2240, 1560)).resize((258, 216), Image.LANCZOS)
    image.paste(picture2, (x, 730))
small(draw, "Requirements, parts, power, layout, structure, thermal, orbit, build package.", 1040, fill=(170, 170, 170), size=48)
save(image, "21_eight_drawers")

# 22 phones
image, draw = canvas(TEAL)
head(draw, "Fits in\na pocket", fill=WHITE, size=150)
for index, shot in enumerate(["m03_phone_home", "m01_phone", "m02_phone_drawer"]):
    path = os.path.join(UI, shot + ".png")
    if not os.path.exists(path):
        continue
    picture = Image.open(path).convert("RGB")
    picture = picture.resize((430, int(picture.height * 430 / picture.width)), Image.LANCZOS)
    x = 900 + index * 490
    draw.rounded_rectangle((x - 16, 150 - 16, x + 446, 150 + picture.height + 16), radius=44, fill=INK)
    mask = Image.new("L", picture.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, picture.width, picture.height), radius=30, fill=255)
    image.paste(picture, (x, 150), mask)
save(image, "22_phone_views")

# 23 before and after
image, draw = canvas()
head(draw, "One modelling change")
draw.text((120, 360), "16 %", font=font(330), fill=(190, 188, 180))
draw.text((1280, 360), "38 %", font=font(330), fill=BLUE)
draw.text((130, 760), "of the box used, parts placed as loose boxes", font=font(46, "Medium"), fill=MUTED)
draw.text((1290, 760), "boards stacked on rods", font=font(46, "Medium"), fill=INK)
draw.line((1010, 560, 1180, 560), fill=INK, width=14)
draw.polygon([(1220, 560), (1170, 528), (1170, 592)], fill=INK)
head(draw, "Certified layouts: 6 of 11, then 12 of 12.", y=980, size=84)
save(image, "23_one_change")

# 24 thermal bars
image, draw = canvas(DARK)
head(draw, "Too cold for one part", fill=WHITE)
parts = [part for part in twelve["charts"]["thermal"]["parts"] if part.get("range_c")][:9]
thermal = twelve["charts"]["thermal"]


def tx(celsius):
    return 900 + (celsius + 50) / 150.0 * 1380


draw.rectangle((tx(thermal["cold_c"]), 320, tx(thermal["hot_c"]), 1180), fill=(60, 44, 30))
for index, part in enumerate(parts):
    y = 350 + index * 92
    low, high = part["range_c"][0], part["range_c"][1]
    bad = low > thermal["cold_c"] or high < thermal["hot_c"]
    draw.text((860, y + 30), part["name"].split(" (")[0][:30], font=font(38, "Regular"), fill=WHITE, anchor="rm")
    draw.rounded_rectangle((tx(max(low, -50)), y + 8, tx(min(high, 100)), y + 56), radius=14, fill=RED if bad else (150, 156, 163))
draw.text((tx((thermal["cold_c"] + thermal["hot_c"]) / 2), 1215), "where the satellite sits: %d to %d \u00b0C" % (round(thermal["cold_c"]), round(thermal["hot_c"])), font=font(40, "Medium"), fill=ORANGE, anchor="mt")
save(image, "24_thermal_ranges")

# 25 orbits
image, draw = canvas(DARK)
head(draw, "Where they fly", fill=WHITE)
cx, cy = 1650, 760
draw.ellipse((cx - 330, cy - 330, cx + 330, cy + 330), fill=BLUE)
altitudes = sorted(set(round(d["charts"]["orbit"]["altitude_km"]) for d in saved if d.get("charts") and d["charts"].get("orbit")))
for index, altitude in enumerate(altitudes):
    radius = 330 + 40 + (altitude - 350) * 0.55
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=[YELLOW, ORANGE, TEAL, PINK, WHITE][index % 5], width=10)
y = 360
for index, altitude in enumerate(altitudes[:6]):
    draw.text((124, y), "%d km" % altitude, font=font(104), fill=[YELLOW, ORANGE, TEAL, PINK, WHITE][index % 5])
    y += 122
small(draw, "Orbit heights the tool chose. Low enough to fall back and burn up afterwards.", 1210, fill=(170, 170, 170), size=40)
save(image, "25_orbits")

# 26 same satellite twice
image, draw = canvas()
head(draw, "21 missions.\n18 different satellites.")
pairs = {"halosat": 0, "asteria": 0, "harp": 1, "picasso": 1, "tropics": 2, "ravan": 2}
pair_colour = [ORANGE, TEAL, PINK]
for index, sentence_id in enumerate(sorted(key)):
    satellite = key[sentence_id]["satellite"]
    x = 120 + (index % 7) * 312
    y = 440 + (index // 7) * 250
    draw.rounded_rectangle((x, y, x + 270, y + 200), radius=24, fill=pair_colour[pairs[satellite]] if satellite in pairs else (214, 211, 203))
    draw.text((x + 135, y + 100), names[satellite][:11], font=font(40, "Medium"), fill=WHITE if satellite in pairs else INK, anchor="mm")
small(draw, "Same colour, same design, part for part. Different missions should not get identical satellites.", 1220, size=44)
save(image, "26_same_satellite")

# 27 attitude
image, draw = canvas(DARK)
head(draw, "Star trackers", fill=WHITE)
draw.text((120, 330), "11", font=font(420), fill=YELLOW)
draw.text((130, 800), "of 17 real satellites flew one", font=font(60, "Medium"), fill=WHITE)
draw.text((1300, 330), "5", font=font(420), fill=ORANGE)
draw.text((1310, 800), "times the tool chose one", font=font(60, "Medium"), fill=WHITE)
small(draw, "The clearest miss in the comparison, and the next rule to fix.", 1050, fill=(170, 170, 170), size=52)
save(image, "27_star_trackers")

# 28 label legend
image, draw = canvas()
head(draw, "Read the page in one glance")
legend = [("Passes", GREEN, "solid green"), ("Fails", RED, "solid red"), ("Estimate", YELLOW, "hollow yellow"), ("No data", GREY, "hollow grey"), ("Not checked", (70, 70, 70), "a dash")]
for index, (label, colour, how) in enumerate(legend):
    cx = 320 + index * 440
    if label in ("Passes", "Fails"):
        draw.ellipse((cx - 130, 470, cx + 130, 730), fill=colour)
    elif label == "Not checked":
        draw.rounded_rectangle((cx - 130, 580, cx + 130, 620), radius=20, fill=colour)
    else:
        draw.rounded_rectangle((cx - 126, 474, cx + 126, 726), radius=40, outline=colour, width=30)
    draw.text((cx, 840), label, font=font(72), fill=INK, anchor="mm")
save(image, "28_label_legend")

# 29 split
image, draw = canvas(DARK)
draw.rectangle((W // 2, 0, W, H), fill=CREAM)
y = 260
for line in ["I need a 6U CubeSat", "for hyperspectral", "imaging of farmland", "at 10 m resolution,", "5 year mission."]:
    draw.text((110, y), line, font=font(100, "Medium"), fill=WHITE)
    y += 124
render = os.path.join(os.path.dirname(HERE), "clean", "images", "t2s_clean_01_clean_6u_wings.jpg")
if os.path.exists(render):
    picture = Image.open(render).convert("RGB").crop((620, 250, 1780, 1380))
    picture = picture.resize((1130, int(picture.height * 1130 / picture.width)), Image.LANCZOS)
    image.paste(picture, (W // 2 + 35, 125))
draw.text((114, 1180), "IN", font=font(44, "Medium"), fill=(150, 150, 150))
draw.text((W // 2 + 60, 1180), "OUT", font=font(44, "Medium"), fill=MUTED)
save(image, "29_in_and_out")

# 30 parts per design
image, draw = canvas(ORANGE)
head(draw, "How many parts in a satellite?", fill=WHITE, size=104)
counts = sorted(int(row["parts"]) for row in layout_rows.values())
bar_w = (W - 240) // len(counts)
for index, count in enumerate(counts):
    x = 120 + index * bar_w
    for unit in range(count):
        draw.rounded_rectangle((x + 8, 1200 - unit * 26 - 20, x + bar_w - 8, 1200 - unit * 26), radius=6, fill=WHITE)
small(draw, "%d to %d parts across 21 designs. Each small block is one real part." % (counts[0], counts[-1]), 1240, fill=WHITE, size=44)
save(image, "30_parts_per_design")

# 31 sentence to numbers
image, draw = canvas()
head(draw, "From 12 words")
stats = [("28", "parts"), ("95", "results"), ("47", "swaps tried"), ("6", "layouts tried"), ("3", "certified")]
for index, (big, label) in enumerate(stats):
    x = 120 + index * 450
    draw.text((x, 430), big, font=font(260), fill=[BLUE, ORANGE, TEAL, PINK, GREEN][index])
    draw.text((x + 8, 730), label, font=font(54, "Medium"), fill=INK)
small(draw, "\u201cA 12U technology demonstration satellite with electric propulsion and an X-band downlink.\u201d", 960, size=46, fill=INK)
save(image, "31_from_13_words")

# 32 the question
image, draw = canvas(DARK)
head(draw, "How wrong\nis it?", y=250, size=330, fill=WHITE)
small(draw, "The question most design tools never ask of themselves. This one is scored against 21 satellites that flew.", 1130, fill=(170, 170, 170), size=44)
save(image, "32_how_wrong")

# 33 held out
image, draw = canvas()
head(draw, "Hide the answers first")
for index in range(21):
    x = 120 + (index % 7) * 312
    y = 360 + (index // 7) * 250
    held = index >= 7
    draw.rounded_rectangle((x, y, x + 270, y + 200), radius=24, fill=ORANGE if held else BLUE)
    draw.text((x + 135, y + 100), "?" if held else "\u2713", font=font(120), fill=WHITE, anchor="mm")
small(draw, "7 satellites the tool was tuned on. 14 it never saw, written down and committed before the tool ran.", 1150, size=46)
save(image, "33_hide_the_answers")
