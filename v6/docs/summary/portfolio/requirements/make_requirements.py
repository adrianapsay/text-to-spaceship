"""Pictures of the requirements step: the words the tool read, what it assumed, and every check that follows.
All counts come from v6/site/designs/n4-techdemo.json.
    python v6/docs/summary/portfolio/requirements/make_requirements.py
"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
DESIGN = os.path.join(HERE, "..", "..", "..", "..", "site", "designs", "n4-techdemo.json")
OUT = os.path.join(HERE, "images")
BLUE, ORANGE, TEAL, YELLOW, GREEN, RED, GREY = (47, 128, 237), (244, 114, 48), (25, 184, 143), (242, 177, 0), (18, 161, 80), (214, 64, 54), (150, 155, 162)
THEMES = {"light": {"bg": (243, 242, 238), "ink": (25, 25, 25), "mute": (110, 110, 110), "faint": (205, 204, 198)},
          "dark": {"bg": (16, 18, 22), "ink": (242, 242, 242), "mute": (150, 156, 165), "faint": (58, 62, 70)}}


def bold(size):
    return ImageFont.truetype("/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf", size)


def regular(size):
    return ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Regular.otf", size)


SHORT = {"parts": "Parts", "power": "Power", "layout": "Layout", "structure": "Structure", "thermal": "Heat", "environment": "Radiation", "build": "Build"}


def colour_of(status, theme):
    if status == "pass":
        return GREEN
    if status == "fail":
        return RED
    if status in ("estimate_concern", "concern"):
        return ORANGE
    if status == "estimate":
        return YELLOW
    return theme["faint"]


def words_picture(design, theme_name, with_chips):
    theme = THEMES[theme_name]
    image = Image.new("RGB", (2400, 1500), theme["bg"])
    draw = ImageDraw.Draw(image)
    pieces = [("A ", None), ("12U", BLUE), (" ", None), ("technology demonstration", ORANGE), ("\n", None), ("satellite with ", None), ("electric propulsion", GREEN), ("\n", None), ("and an ", None), ("X-band downlink", TEAL), (".", None)]
    size = 124
    x = 150
    y = 240 if with_chips else 480
    for text, colour in pieces:
        if text == "\n":
            x = 150
            y += int(size * 1.42)
            continue
        draw.text((x, y), text, font=bold(size), fill=theme["ink"])
        width = draw.textlength(text, font=bold(size))
        if colour:
            draw.rounded_rectangle((x, y + size * 1.17, x + width, y + size * 1.17 + 16), radius=8, fill=colour)
        x += width
    if with_chips:
        x = 150
        for value, colour in [("12U", BLUE), ("Tech demo", ORANGE), ("Thruster", GREEN), ("X-band", TEAL)]:
            width = draw.textlength(value, font=bold(96))
            draw.rounded_rectangle((x, 1090, x + width + 90, 1260), radius=40, outline=colour, width=8)
            draw.text((x + 45, 1112), value, font=bold(96), fill=theme["ink"])
            x += width + 90 + 44
    image.save(os.path.join(OUT, "t2s_requirements_words_%s%s.jpg" % (theme_name, "_with_what_it_read" if with_chips else "")), quality=93)


def stages_picture(design, theme_name, with_names):
    theme = THEMES[theme_name]
    image = Image.new("RGB", (2400, 1500), theme["bg"])
    draw = ImageDraw.Draw(image)
    stages = [stage for stage in design["stages"] if stage["key"] != "requirements"]
    row_height = 1260 / len(stages)
    left = 1040 if with_names else 150
    dot = 40
    per_row = 26 if with_names else 45
    for row, stage in enumerate(stages):
        y = 120 + row * row_height
        if with_names:
            draw.text((150, y - 22), SHORT[stage["key"]], font=bold(84), fill=theme["ink"])
        items = [item for item in stage["items"] if item["status"] != "given"]
        order = {"fail": 0, "estimate_concern": 1, "pass": 2, "estimate": 3}
        items.sort(key=lambda item: order.get(item["status"], 4))
        for index, item in enumerate(items):
            x = left + (index % per_row) * (dot + 9)
            top_of_dot = y + (index // per_row) * (dot + 9) + (0 if len(items) > per_row else 22)
            box = (x, top_of_dot, x + dot, top_of_dot + dot)
            if item["status"] in ("unproven", "not_checked"):
                draw.ellipse(box, outline=theme["mute"], width=4)
            else:
                draw.ellipse(box, fill=colour_of(item["status"], theme))
    image.save(os.path.join(OUT, "t2s_requirements_checks_by_stage_%s%s.jpg" % (theme_name, "" if with_names else "_no_text")), quality=93)


def waffle_picture(design, theme_name):
    theme = THEMES[theme_name]
    image = Image.new("RGB", (2400, 1500), theme["bg"])
    draw = ImageDraw.Draw(image)
    statuses = [item["status"] for stage in design["stages"] for item in stage["items"] if item["status"] != "given"]
    order = {"pass": 0, "estimate": 1, "estimate_concern": 2, "fail": 3, "unproven": 4, "not_checked": 5}
    statuses.sort(key=lambda status: order.get(status, 6))
    columns = 19
    dot = 92
    gap = 24
    rows = (len(statuses) + columns - 1) // columns
    left = (2400 - columns * (dot + gap) + gap) // 2
    top = (1500 - rows * (dot + gap) + gap) // 2
    for index, status in enumerate(statuses):
        x = left + (index % columns) * (dot + gap)
        y = top + (index // columns) * (dot + gap)
        if status in ("unproven", "not_checked"):
            draw.ellipse((x, y, x + dot, y + dot), outline=theme["mute"], width=7)
        else:
            draw.ellipse((x, y, x + dot, y + dot), fill=colour_of(status, theme))
    image.save(os.path.join(OUT, "t2s_requirements_every_check_%s_no_text.jpg" % theme_name), quality=93)
    return len(statuses)


def funnel_picture(design, theme_name):
    theme = THEMES[theme_name]
    image = Image.new("RGB", (2400, 1500), theme["bg"])
    draw = ImageDraw.Draw(image)
    given = len([item for stage in design["stages"] if stage["key"] == "requirements" for item in stage["items"]])
    checks = [item["status"] for stage in design["stages"] for item in stage["items"] if item["status"] != "given"]
    steps = [("1", "sentence", theme["ink"]), ("%d" % given, "needs", BLUE), ("%d" % len(checks), "checks", TEAL), ("%d" % checks.count("pass"), "pass", GREEN), ("%d" % checks.count("fail"), "fail", RED)]
    column = 2400 / len(steps)
    for index, (number, label, colour) in enumerate(steps):
        middle = column * (index + 0.5)
        draw.text((middle - draw.textlength(number, font=bold(240)) / 2, 480), number, font=bold(240), fill=colour)
        draw.text((middle - draw.textlength(label, font=bold(84)) / 2, 800), label, font=bold(84), fill=theme["ink"])
        if index < len(steps) - 1:
            edge = column * (index + 1)
            draw.line((edge - 34, 628, edge + 10, 628), fill=theme["faint"], width=12)
            draw.polygon([(edge + 8, 598), (edge + 52, 628), (edge + 8, 658)], fill=theme["faint"])
    image.save(os.path.join(OUT, "t2s_requirements_one_sentence_to_checks_%s.jpg" % theme_name), quality=93)
    return given, len(checks), checks.count("pass"), checks.count("fail")


def main():
    design = json.load(open(DESIGN))
    os.makedirs(OUT, exist_ok=True)
    for theme_name in THEMES:
        words_picture(design, theme_name, True)
        words_picture(design, theme_name, False)
        stages_picture(design, theme_name, True)
        stages_picture(design, theme_name, False)
        print(waffle_picture(design, theme_name), funnel_picture(design, theme_name))


if __name__ == "__main__":
    main()
