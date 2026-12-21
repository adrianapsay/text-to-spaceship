"""Draws the poster-style graphics: one idea each, large type, readable from across a room.
    python v6/docs/summary/portfolio/posters/make_posters.py <out folder> [<folder of clean renders>]
Everything is drawn from the repository's own data. Numbers are quoted where they come from in CAPTIONS.md."""
import collections
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
OUT = sys.argv[1]
RENDERS = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(HERE), "clean", "images")
os.makedirs(OUT, exist_ok=True)
W, H = 2400, 1350
BG = (243, 242, 238)
INK = (25, 25, 25)
MUTED = (110, 110, 110)
LINE = (205, 203, 196)
BLUE = (47, 128, 237)
ORANGE = (244, 114, 48)
TEAL = (25, 184, 143)
YELLOW = (242, 177, 0)
PINK = (236, 111, 165)
GREEN = (18, 161, 80)
RED = (214, 64, 54)
GREY = (150, 150, 150)
FONTS = "/usr/share/fonts/opentype/inter/"


def font(size, weight="Bold"):
    for name in ("InterDisplay-%s.otf" % weight, "Inter-%s.otf" % weight, "InterDisplay-Medium.otf"):
        if os.path.exists(FONTS + name):
            return ImageFont.truetype(FONTS + name, size)
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)


def canvas(background=BG):
    image = Image.new("RGB", (W, H), background)
    return image, ImageDraw.Draw(image)


def save(image, name):
    image.save(os.path.join(OUT, name + ".jpg"), quality=92)
    print(name)


def heading(draw, text, y=110, size=120, fill=INK, x=120):
    for line in text.split("\n"):
        draw.text((x, y), line, font=font(size), fill=fill)
        y += int(size * 1.12)
    return y


def note(draw, text, y, size=50, fill=MUTED, x=124):
    for line in text.split("\n"):
        draw.text((x, y), line, font=font(size, "Regular"), fill=fill)
        y += int(size * 1.35)
    return y


def pill(draw, box, fill, radius=None):
    draw.rounded_rectangle(box, radius=radius if radius is not None else (box[3] - box[1]) // 2, fill=fill)


def arrow(draw, x0, y, x1, fill=INK, width=10):
    draw.line((x0, y, x1 - 26, y), fill=fill, width=width)
    draw.polygon([(x1, y), (x1 - 40, y - 26), (x1 - 40, y + 26)], fill=fill)


def paste_render(image, name, box, crop=None):
    path = os.path.join(RENDERS, name)
    if not os.path.exists(path):
        return
    picture = Image.open(path).convert("RGB")
    if crop:
        picture = picture.crop(crop)
    scale = min((box[2] - box[0]) / picture.width, (box[3] - box[1]) / picture.height)
    picture = picture.resize((int(picture.width * scale), int(picture.height * scale)), Image.LANCZOS)
    image.paste(picture, (box[0] + (box[2] - box[0] - picture.width) // 2, box[1] + (box[3] - box[1] - picture.height) // 2))


def bars(draw, rows, x, y, width, row_h, colour=BLUE, label_w=520, size=54, value_format="%d"):
    largest = max(value for label, value in rows)
    for index, (label, value) in enumerate(rows):
        top = y + index * row_h
        draw.text((x + label_w - 30, top + row_h * 0.38), label, font=font(size, "Medium"), fill=INK, anchor="rm")
        length = max(8, int((width - label_w - 230) * value / largest))
        this = colour[index] if isinstance(colour, list) else colour
        draw.rounded_rectangle((x + label_w, top + 8, x + label_w + length, top + row_h - 22), radius=10, fill=this)
        draw.text((x + label_w + length + 24, top + row_h * 0.38), value_format % value, font=font(size), fill=INK, anchor="lm")


design = json.load(open(os.path.join(V6, "site", "designs", "n4-techdemo.json"), encoding="utf-8"))
library = json.load(open(os.path.join(V6, "library", "library.json"), encoding="utf-8"))

# 1 the goal
image, draw = canvas()
paste_render(image, "t2s_clean_01_clean_6u_wings.jpg", (1420, 150, 2400, 1250), crop=(620, 250, 1780, 1380))
y = heading(draw, "One sentence in.\nA checked\nsatellite out.", y=300, size=150)
note(draw, "Real parts. Packed in 3D.\nShaken on a launch model.", y + 40, size=56)
save(image, "t2s_poster_01_goal")

# 2 the five steps
image, draw = canvas()
heading(draw, "Five steps, every time", y=110)
steps = [("READ", "the sentence", BLUE), ("PICK", "real parts", ORANGE), ("BUDGET", "power, heat, orbit", TEAL), ("PACK", "in 3D, proven", YELLOW), ("SHAKE", "launch loads", PINK)]
for index, (word, small, colour) in enumerate(steps):
    cx = 270 + index * 465
    draw.ellipse((cx - 170, 520, cx + 170, 860), fill=colour)
    draw.text((cx, 690), str(index + 1), font=font(210), fill=(255, 255, 255), anchor="mm")
    draw.text((cx, 960), word, font=font(84), fill=INK, anchor="mm")
    draw.text((cx, 1050), small, font=font(46, "Regular"), fill=MUTED, anchor="mm")
    if index:
        arrow(draw, cx - 285, 690, cx - 185)
note(draw, "A failed check sends the design back to step 2.", 1180, size=50)
save(image, "t2s_poster_02_five_steps")

# 3 the catalog as a wall
image, draw = canvas()
heading(draw, "852 parts in the library.\n529 in the picker's catalog.", y=100, size=112)
order = ["adcs", "power", "comms", "avionics", "payload", "propulsion", "structures", "mechanisms", "thermal", "harness", "stock", "fasteners"]
colours = {"adcs": YELLOW, "power": ORANGE, "comms": TEAL, "avionics": PINK, "payload": BLUE, "propulsion": GREEN, "structures": (120, 130, 140), "mechanisms": (160, 120, 200), "thermal": RED, "harness": (90, 190, 220), "stock": (190, 190, 185), "fasteners": (205, 203, 196)}
parts = sorted(library, key=lambda part: order.index(part["category"]) if part["category"] in order else 99)
columns, size, gap = 60, 31, 6
for index, part in enumerate(parts):
    x = 120 + (index % columns) * (size + gap)
    yy = 470 + (index // columns) * (size + gap)
    draw.rounded_rectangle((x, yy, x + size, yy + size), radius=6, fill=colours.get(part["category"], GREY))
x = 120
for name in ["adcs", "power", "comms", "avionics", "payload", "propulsion", "structures", "fasteners"]:
    label = {"adcs": "attitude", "avionics": "computers", "structures": "structure"}.get(name, name)
    draw.rounded_rectangle((x, 1100, x + 40, 1140), radius=8, fill=colours[name])
    draw.text((x + 56, 1120), label, font=font(44, "Medium"), fill=INK, anchor="lm")
    x += 90 + int(draw.textlength(label, font=font(44, "Medium")))
note(draw, "Each square is one real commercial part with a published source.", 1200, size=46)
save(image, "t2s_poster_03_catalog_wall")

# 4 catalog by kind
image, draw = canvas()
heading(draw, "What is in the catalog")
counts = collections.Counter(part["category"] for part in library)
rows = [({"adcs": "Attitude control", "power": "Power", "fasteners": "Fasteners", "comms": "Radios and antennas", "mechanisms": "Mechanisms", "avionics": "Computers", "payload": "Payloads", "structures": "Structures", "propulsion": "Thrusters"}[name], counts[name]) for name in ["adcs", "power", "fasteners", "comms", "mechanisms", "avionics", "payload", "structures", "propulsion"]]
bars(draw, rows, 120, 330, 2160, 106, colour=[YELLOW, ORANGE, LINE, TEAL, (160, 120, 200), PINK, BLUE, (120, 130, 140), GREEN], label_w=640)
save(image, "t2s_poster_04_catalog_kinds")

# 5 who makes the parts
image, draw = canvas()
heading(draw, "Real makers, real datasheets")
vendors = collections.Counter(part["vendor"].split(" (")[0] for part in library if not part["vendor"].startswith("generic"))
bars(draw, vendors.most_common(8), 120, 340, 2160, 112, colour=BLUE, label_w=900, size=52)
datasheet = sum(1 for part in library if part.get("source", {}).get("type") == "datasheet")
note(draw, "%d of 852 parts come straight from a maker's datasheet." % datasheet, 1250, size=46)
save(image, "t2s_poster_05_catalog_makers")

# 6 every part at one scale
image, draw = canvas()
heading(draw, "Every part, at the same scale", y=90, size=104)
sized = []
for part in library:
    dims = part.get("dimensions_mm") or {}
    values = sorted([dims.get("x") or 0, dims.get("y") or 0, dims.get("z") or 0], reverse=True)
    if values[1] > 4 and values[0] < 400 and part["category"] != "fasteners":
        sized.append((values[0], values[1], part["category"]))
sized.sort(key=lambda item: -(item[0] * item[1]))
scale = 0.37
x, yy, row_h = 120, 300, 0
for long_side, short_side, category in sized:
    w, h = max(4, int(long_side * scale)), max(4, int(short_side * scale))
    if x + w > W - 120:
        x = 120
        yy += row_h + 10
        row_h = 0
    if yy + h > H - 120:
        break
    draw.rounded_rectangle((x, yy, x + w, yy + h), radius=4, fill=colours.get(category, GREY))
    x += w + 10
    row_h = max(row_h, h)
note(draw, "Footprints of %d catalog parts, largest first. A 1U CubeSat face is 100 mm across." % len(sized), 1262, size=42)
draw.rectangle((W - 120 - int(100 * scale), 1220, W - 120, 1232), fill=INK)
draw.text((W - 120 - int(50 * scale), 1200), "100 mm", font=font(30, "Medium"), fill=INK, anchor="mb")
save(image, "t2s_poster_06_catalog_same_scale")

# 7 labels
image, draw = canvas()
heading(draw, "Every result gets a label")
labels = [("PASSES", GREEN, "pass"), ("FAILS", RED, "fail"), ("ESTIMATE", YELLOW, "estimate"), ("NO DATA", GREY, "unproven"), ("NOT CHECKED", (60, 60, 60), "not_checked")]
x = 120
for word, colour, key in labels:
    width = int(draw.textlength(word, font=font(58))) + 90
    pill(draw, (x, 420, x + width, 560), colour)
    draw.text((x + width / 2, 490), word, font=font(58), fill=(255, 255, 255), anchor="mm")
    count = design["summary"].get(key, 0) + (design["summary"].get("concern", 0) if key == "estimate" else 0)
    draw.text((x + width / 2, 680), str(count), font=font(150), fill=INK, anchor="mm")
    x += width + 36
note(draw, "One 12U design: %d results on one page." % sum(v for k, v in design["summary"].items() if isinstance(v, int) and not isinstance(v, bool)), 860, size=54)
y = heading(draw, "Missing data never counts as a pass.", y=1010, size=96, fill=BLUE)
save(image, "t2s_poster_07_labels")

# 8 toolkit
image, draw = canvas()
heading(draw, "18 tools an AI agent can call")
tools = ["validate_brief", "check_design", "start_run", "get_run", "compare_variants", "certify_layout", "explain_check", "get_variant", "get_steps", "get_outputs", "generate_variants", "propose_layout", "list_catalog", "list_packers", "recommend_packers", "get_pipeline", "generate_build_log", "generate_part"]
x, yy = 120, 360
for index, tool in enumerate(tools):
    width = int(draw.textlength(tool, font=font(50, "Medium"))) + 76
    if x + width > W - 120:
        x = 120
        yy += 136
    pill(draw, (x, yy, x + width, yy + 104), [BLUE, ORANGE, TEAL, YELLOW, PINK, GREEN][index % 6])
    draw.text((x + width / 2, yy + 52), tool, font=font(50, "Medium"), fill=(255, 255, 255), anchor="mm")
    x += width + 26
note(draw, "The same tools a person uses from the terminal. V6 adds read_sentence and start_design on top.", yy + 190, size=44)
save(image, "t2s_poster_08_toolkit")

# 9 packers
image, draw = canvas()
heading(draw, "Seven ways to search.\nOne proof to pass.", size=112)
packers = [("Builder", "constructive multistart"), ("Breeder", "genetic (BRKGA)"), ("Climber", "late-acceptance hill climbing"), ("Search", "BRKGA with local search"), ("Relay", "four searches take turns"), ("Parallel", "independent portfolio"), ("Trade-off", "NSGA-II, many goals")]
for index, (name, how) in enumerate(packers):
    x = 120 + (index % 4) * 545
    yy = 500 + (index // 4) * 300
    draw.rounded_rectangle((x, yy, x + 505, yy + 250), radius=28, fill=(255, 255, 255))
    draw.text((x + 40, yy + 44), name, font=font(76), fill=INK)
    draw.text((x + 42, yy + 150), how, font=font(36, "Regular"), fill=MUTED)
x, yy = 120 + 3 * 545, 500 + 300
draw.rounded_rectangle((x, yy, x + 505, yy + 250), radius=28, fill=BLUE)
draw.text((x + 40, yy + 44), "The proof", font=font(76), fill=(255, 255, 255))
draw.text((x + 42, yy + 150), "exact meshes, no collision", font=font(36, "Regular"), fill=(230, 240, 255))
note(draw, "A search may be sloppy. The check that certifies a layout may not.", 1180, size=48)
save(image, "t2s_poster_09_packers")

# 10 architecture
image, draw = canvas()
heading(draw, "Three layers, one pipeline")
layers = [("V6  ·  the sentence and the page", "reads plain words, fixes failing parts, shows every check", BLUE), ("V4  ·  the engine and its tools", "packs, certifies, shakes, routes cables, talks to AI agents", ORANGE), ("V3  ·  the builder", "real parts catalog, orbit, power, thermal and link analysis", TEAL), ("V1, V2  ·  the packing core", "search algorithms, brackets, the collision proof", (90, 100, 112))]
for index, (name, what, colour) in enumerate(layers):
    yy = 330 + index * 232
    draw.rounded_rectangle((120 + index * 0, yy, W - 120, yy + 200), radius=30, fill=colour)
    draw.text((180, yy + 38), name, font=font(74), fill=(255, 255, 255))
    draw.text((182, yy + 128), what, font=font(42, "Regular"), fill=(245, 245, 245))
save(image, "t2s_poster_10_layers")

# 11 fix loop
image, draw = canvas()
heading(draw, "It argues with itself")
swaps = len(design["fix_log"])
kept = sum(1 for swap in design["fix_log"] if swap.get("kept"))
draw.text((120, 330), str(swaps), font=font(330), fill=ORANGE)
note(draw, "part swaps tried on one 12U design", 700, size=56, fill=INK)
draw.text((1300, 330), str(kept), font=font(330), fill=GREEN)
note(draw, "kept, because they fixed a check", 700, size=56, fill=INK, x=1304)
draw.rounded_rectangle((120, 860, W - 120, 1230), radius=30, fill=(255, 255, 255))
draw.text((180, 900), "Thruster swapped", font=font(60), fill=INK)
draw.text((180, 990), "ThrustMe NPT30-I2", font=font(54, "Medium"), fill=RED)
arrow(draw, 760, 1022, 900, fill=INK, width=8)
draw.text((940, 990), "Bradford Comet-1000", font=font(54, "Medium"), fill=GREEN)
draw.text((180, 1100), "Why: the first one needs a supply voltage the power board does not give.", font=font(42, "Regular"), fill=MUTED)
save(image, "t2s_poster_11_fix_loop")

# 12 what the reader reads
image, draw = canvas()
heading(draw, "What it reads in a sentence")
words = [("A ", None), ("12U", BLUE), (" ", None), ("technology demonstration", ORANGE), (" satellite", None), ("\n", None), ("with electric ", None), ("propulsion", GREEN), (" and an ", None), ("X-band", TEAL), (" downlink.", None)]
x, yy = 120, 400
for text, colour in words:
    if text == "\n":
        x, yy = 120, yy + 150
        continue
    width = draw.textlength(text, font=font(92, "Medium"))
    if colour:
        draw.rounded_rectangle((x - 12, yy - 8, x + width + 12, yy + 122), radius=18, fill=colour)
    draw.text((x, yy), text, font=font(92, "Medium"), fill=(255, 255, 255) if colour else INK)
    x += width
tags = [("size", BLUE), ("mission type", ORANGE), ("needs a thruster", GREEN), ("radio band", TEAL)]
x = 120
for text, colour in tags:
    width = int(draw.textlength(text, font=font(54, "Medium"))) + 110
    draw.ellipse((x, 800, x + 56, 856), fill=colour)
    draw.text((x + 76, 828), text, font=font(54, "Medium"), fill=INK, anchor="lm")
    x += width + 50
note(draw, "What you did not say, it assumes out loud: payload taken as a third of the\nsatellite, 1.33 kg per unit. Marked ASSUMED on the page.", 980, size=50)
save(image, "t2s_poster_12_reader")

# 13 mass budget blocks
image, draw = canvas()
heading(draw, "Where 10 kg goes")
rows = collections.OrderedDict()
group_of = {"payload": ("Payload", BLUE), "structure": ("Structure", (120, 130, 140)), "propulsion": ("Thruster", GREEN), "battery": ("Power", ORANGE), "eps": ("Power", ORANGE), "solar": ("Power", ORANGE), "radio_ttc": ("Radios", TEAL), "radio_data": ("Radios", TEAL), "antenna_ttc": ("Radios", TEAL), "antenna_data": ("Radios", TEAL), "obc": ("Computer", PINK)}
for row in design["charts"]["mass"]["rows"]:
    name, colour = group_of.get(row["slot"], ("Attitude", YELLOW))
    rows[name] = (rows.get(name, (0, colour))[0] + row["kg"] * 1.0, colour)
total = sum(value for value, colour in rows.values())
x = 120
for name, (value, colour) in sorted(rows.items(), key=lambda item: -item[1][0]):
    width = int((W - 240) * value / total)
    draw.rectangle((x, 420, x + max(width - 8, 2), 860), fill=colour)
    if width > 200:
        draw.text((x + 26, 450), name, font=font(58), fill=(255, 255, 255))
        draw.text((x + 26, 530), "%.1f kg" % value, font=font(50, "Medium"), fill=(255, 255, 255))
    x += width
note(draw, "The 12U technology demonstrator, by subsystem. Half the mass is the payload placeholder,\nwhich is one reason the designs come out light against real satellites.", 960, size=46)
save(image, "t2s_poster_13_mass_blocks")

# 14 orbit
image, draw = canvas()
heading(draw, "One lap: %d minutes" % round(design["charts"]["orbit"]["period_min"]))
orbit = design["charts"]["orbit"]
cx, cy, radius = 620, 800, 380
draw.ellipse((cx - 150, cy - 150, cx + 150, cy + 150), fill=BLUE)
draw.arc((cx - radius, cy - radius, cx + radius, cy + radius), 0, 360, fill=YELLOW, width=46)
sweep = 360 * orbit["eclipse_min"] / orbit["period_min"]
draw.arc((cx - radius, cy - radius, cx + radius, cy + radius), 180 - sweep / 2, 180 + sweep / 2, fill=(60, 60, 60), width=46)
draw.text((1250, 460), "%d min" % round(orbit["period_min"] - orbit["eclipse_min"]), font=font(190), fill=YELLOW)
draw.text((1250, 670), "in sunlight, charging", font=font(56, "Medium"), fill=INK)
draw.text((1250, 800), "%d min" % round(orbit["eclipse_min"]), font=font(190), fill=(60, 60, 60))
draw.text((1250, 1010), "in shadow, on battery", font=font(56, "Medium"), fill=INK)
note(draw, "%d km, sun-synchronous orbit" % round(orbit["altitude_km"]), 1180, size=46, x=1254)
save(image, "t2s_poster_14_orbit")

# 15 vibration
image, draw = canvas()
heading(draw, "Shaken before it is built")
x0, x1, y0, y1 = 220, 2180, 1080, 420


def fx(hz):
    return x0 + (x1 - x0) * (math.log10(hz) - math.log10(20)) / (math.log10(2000) - math.log10(20))


def fy(level):
    return y0 + (y1 - y0) * (math.log10(level) - math.log10(0.01)) / (math.log10(0.4) - math.log10(0.01))


points = [(fx(hz), fy(level)) for hz, level in design["charts"]["vibration"]["spectrum_qual"]]
draw.line(points, fill=BLUE, width=14, joint="curve")
draw.rectangle((fx(20), y1 - 40, fx(100), y0), fill=(253, 232, 222))
draw.line(points, fill=BLUE, width=14, joint="curve")
for mode in design["charts"]["vibration"]["modes"][:8]:
    draw.line((fx(mode["f_hz"]), y0, fx(mode["f_hz"]), y0 - 60 - 600 * max(mode["eff_mass_frac"])), fill=ORANGE, width=12)
for hz in (20, 100, 500, 2000):
    draw.text((fx(hz), y0 + 24), "%d Hz" % hz, font=font(44, "Medium"), fill=INK, anchor="mt")
draw.line((x0, y0, x1, y0), fill=INK, width=4)
draw.text((fx(45), y1 + 10), "too soft", font=font(50), fill=RED, anchor="mt")
draw.text((fx(700), y1 - 20), "launch vibration, test level", font=font(46, "Medium"), fill=BLUE, anchor="mb")
note(draw, "Orange: how this 12U rings. Its first mode is at %d Hz, under the 100 Hz guide, so it fails." % round(design["whole_satellite"]["f1_hz"]), 1200, size=46)
save(image, "t2s_poster_15_vibration")

# 16 says no
image, draw = canvas((25, 25, 25))
heading(draw, "\u201cA 1U satellite carrying\na 2 kg payload.\u201d", y=260, size=130, fill=(245, 245, 245))
heading(draw, "No.", y=680, size=330, fill=ORANGE)
note(draw, "A tool that always says yes is not checking anything.", 1150, size=54, fill=(170, 170, 170))
save(image, "t2s_poster_16_says_no")

# 17 result
image, draw = canvas()
heading(draw, "Against 21 satellites that flew")
draw.text((120, 380), "0.98", font=font(360), fill=BLUE)
note(draw, "design mass over real mass,\non the 7 it was tuned on", 800, size=56, fill=INK)
draw.text((1300, 380), "0.72", font=font(360), fill=ORANGE)
note(draw, "the same, on 12 satellites\nit had never seen", 800, size=56, fill=INK, x=1304)
heading(draw, "Tuning flatters. Held-out data does not.", y=1090, size=84, fill=INK)
save(image, "t2s_poster_17_result")

# 18 experiment
image, draw = canvas()
heading(draw, "Next: who designs it best?")
people = [("Rules", "a fixed picker", BLUE), ("AI + tools", "an agent that can\ncall the checks", ORANGE), ("AI alone", "the same agent,\nno checks", TEAL)]
for index, (name, what, colour) in enumerate(people):
    x = 120 + index * 740
    draw.rounded_rectangle((x, 380, x + 680, 900), radius=36, fill=colour)
    draw.text((x + 340, 520), name, font=font(110), fill=(255, 255, 255), anchor="mm")
    for line_index, line in enumerate(what.split("\n")):
        draw.text((x + 340, 680 + line_index * 66), line, font=font(50, "Regular"), fill=(255, 255, 255), anchor="mm")
note(draw, "Same 21 sentences. One scorer. Scored against what actually flew.", 1010, size=56, fill=INK)
note(draw, "The first arm is run. The two agent arms are frozen and waiting.", 1110, size=46)
save(image, "t2s_poster_18_experiment")

# 19 numbers
image, draw = canvas(BLUE)
heading(draw, "Text to Spaceship, in numbers", fill=(255, 255, 255))
numbers = [("7", "versions in\nthree months"), ("529", "real parts in\nthe catalog"), ("21", "flown satellites\nscored against"), ("528", "automated tests\nthat pass"), ("20/21", "real-mission layouts\nthat certify"), ("4 min", "from sentence\nto checked design")]
for index, (big, small) in enumerate(numbers):
    x = 120 + (index % 3) * 740
    yy = 360 + (index // 3) * 470
    draw.text((x, yy), big, font=font(190), fill=(255, 255, 255))
    for line_index, line in enumerate(small.split("\n")):
        draw.text((x + 6, yy + 230 + line_index * 58), line, font=font(46, "Regular"), fill=(225, 236, 255))
save(image, "t2s_poster_19_numbers")

# 20 stack on rods, drawn from the 3U weather design
weather = json.load(open(os.path.join(V6, "site", "designs", "n2-weather.json"), encoding="utf-8"))
image, draw = canvas()
heading(draw, "Built the way CubeSats\nare built: a stack on rods", size=104, y=90)
scene = weather["scene"]
scale = 5.4
ox, oy = 280, 1290
group = {"payload": BLUE, "camera": BLUE, "eps": ORANGE, "battery": ORANGE, "radio": TEAL, "obc": PINK}


def sx(value):
    return ox + (value - scene["lo"][2]) * scale


def sy(value):
    return oy - (value - scene["lo"][0]) * scale - 20


draw.rectangle((sx(scene["lo"][2]), sy(scene["hi"][0]), sx(scene["hi"][2]), sy(scene["lo"][0])), outline=(120, 130, 140), width=8)
for rod in scene["hardware"]["rods"][:4]:
    if rod[0][0] > 0:
        draw.rectangle((sx(rod[0][2]), sy(rod[1][0]), sx(rod[1][2]), sy(rod[0][0])), fill=(150, 156, 163))
    else:
        draw.rectangle((sx(rod[0][2]), sy(rod[1][0]), sx(rod[1][2]), sy(rod[0][0])), fill=(150, 156, 163))
for mesh in scene["meshes"]:
    xs = mesh["v"][0::3]
    zs = mesh["v"][2::3]
    draw.rounded_rectangle((sx(min(zs)) + 2, sy(max(xs)) + 4, sx(max(zs)) - 2, sy(min(xs)) - 4), radius=8, fill=group.get(mesh["category"], YELLOW))
note(draw, "Side view of a real 3U design, to scale. Thin boards sit 15.24 mm apart.\nThicker units, like the battery and the camera, take a slice of the same stack.", 400, size=46)
save(image, "t2s_poster_20_stack_on_rods")
