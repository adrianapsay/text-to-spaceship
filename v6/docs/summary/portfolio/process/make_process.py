"""Pictures of the process: sentence, needs, parts from the catalogue, checks, retry, layout, result.
No text smaller than a title. Drawn at twice the size and scaled down so curves are smooth.
The swap counts come from the 12U design's own fix log (v6/site/designs/n4-techdemo.json).
    python v6/docs/summary/portfolio/process/make_process.py
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.join(HERE, "..", "..", "..", "..")
OUT = os.path.join(HERE, "images")
S = 2
BLUE, ORANGE, TEAL, YELLOW, GREEN, RED, PINK = (47, 128, 237), (244, 114, 48), (25, 184, 143), (242, 177, 0), (18, 161, 80), (214, 64, 54), (236, 111, 165)
THEMES = {"light": {"bg": (243, 242, 238), "ink": (25, 25, 25), "faint": (190, 189, 183)},
          "dark": {"bg": (16, 18, 22), "ink": (242, 242, 242), "faint": (84, 89, 99)}}


def bold(size):
    return ImageFont.truetype("/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf", size * S)


def canvas(theme):
    image = Image.new("RGB", (2400 * S, 1500 * S), theme["bg"])
    return image, ImageDraw.Draw(image)


def save(image, name):
    image.resize((2400, 1500), Image.LANCZOS).save(os.path.join(OUT, name), quality=93)


def head(draw, tip, angle, colour, size=46):
    x, y = tip[0] * S, tip[1] * S
    points = [(x, y)]
    for turn in (0.5, -0.5):
        points.append((x - size * S * math.cos(angle + turn), y - size * S * math.sin(angle + turn)))
    draw.polygon(points, fill=colour)


def straight(draw, start, end, colour, width=12):
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    stop = (end[0] - 30 * math.cos(angle), end[1] - 30 * math.sin(angle))
    draw.line((start[0] * S, start[1] * S, stop[0] * S, stop[1] * S), fill=colour, width=width * S)
    head(draw, end, angle, colour)


def curve(draw, centre, radius, start_degrees, end_degrees, colour, width=12):
    """One smooth arc drawn as many short joined pieces, with an arrow head at its end."""
    points = []
    steps = 160
    for step in range(steps + 1):
        angle = math.radians(start_degrees + (end_degrees - start_degrees) * step / steps)
        points.append(((centre[0] + radius * math.cos(angle)) * S, (centre[1] + radius * math.sin(angle)) * S))
    draw.line(points[:-6], fill=colour, width=width * S, joint="curve")
    direction = math.radians(end_degrees) + (math.pi / 2 if end_degrees > start_degrees else -math.pi / 2)
    final = (centre[0] + radius * math.cos(math.radians(end_degrees)), centre[1] + radius * math.sin(math.radians(end_degrees)))
    head(draw, final, direction, colour)


def word(draw, theme, text, x, y, colour, size=84, centred=False):
    width = draw.textlength(text, font=bold(size)) / S
    if centred:
        x = x - width / 2
    draw.text((x * S, y * S), text, font=bold(size), fill=theme["ink"])
    draw.rounded_rectangle((x * S, (y + size * 1.22) * S, (x + width) * S, (y + size * 1.22 + 14) * S), radius=7 * S, fill=colour)
    return x, width


def counts():
    design = json.load(open(os.path.join(V6, "site", "designs", "n4-techdemo.json")))
    log = design["fix_log"]
    return {"log": log, "tried": len(log), "kept": len([entry for entry in log if entry.get("kept")])}


def pipeline(theme_name, with_retry_word):
    theme = THEMES[theme_name]
    image, draw = canvas(theme)
    names = [("Sentence", theme["ink"]), ("Needs", BLUE), ("Parts", ORANGE), ("Checks", RED), ("Layout", TEAL), ("Result", GREEN)]
    widths = [draw.textlength(name, font=bold(84)) / S for name, colour in names]
    gap = (2400 - 240 - sum(widths)) / (len(names) - 1)
    y = 700
    x = 120
    places = []
    for (name, colour), width in zip(names, widths):
        word(draw, theme, name, x, y, colour)
        places.append((x, width))
        x += width + gap
    for index in range(len(places) - 1):
        straight(draw, (places[index][0] + places[index][1] + 26, y + 54), (places[index + 1][0] - 26, y + 54), theme["faint"])
    parts_mid = places[2][0] + places[2][1] / 2
    checks_mid = places[3][0] + places[3][1] / 2
    radius = (checks_mid - parts_mid) / 2
    curve(draw, ((parts_mid + checks_mid) / 2, y - 40), radius, 0, -180, RED)
    if with_retry_word:
        text = "Retry"
        draw.text((((parts_mid + checks_mid) / 2) * S - draw.textlength(text, font=bold(84)) / 2, (y - 60 - radius - 130) * S), text, font=bold(84), fill=RED)
    word(draw, theme, "Catalogue", parts_mid, y + 420, YELLOW, centred=True)
    straight(draw, (parts_mid, y + 400), (parts_mid, y + 160), YELLOW)
    save(image, "t2s_process_pipeline_%s%s.jpg" % (theme_name, "" if with_retry_word else "_no_retry_word"))


def ring(theme_name):
    theme = THEMES[theme_name]
    image, draw = canvas(theme)
    cx, cy, radius = 1200, 760, 400
    stops = [(-90, "Parts", ORANGE), (30, "Checks", RED), (150, "Retry", PINK)]
    for index, (angle, name, colour) in enumerate(stops):
        curve(draw, (cx, cy), radius, angle + 32, angle + 120 - 34, theme["faint"])
    for angle, name, colour in stops:
        px = cx + radius * math.cos(math.radians(angle))
        py = cy + radius * math.sin(math.radians(angle))
        width = draw.textlength(name, font=bold(84)) / S
        draw.rounded_rectangle(((px - width / 2 - 40) * S, (py - 80) * S, (px + width / 2 + 40) * S, (py + 80) * S), radius=40 * S, fill=theme["bg"])
        word(draw, theme, name, px, py - 62, colour, centred=True)
    word(draw, theme, "Catalogue", cx, cy - 62, YELLOW, centred=True)
    left_x, left_width = word(draw, theme, "Sentence", 110, cy - 62, theme["ink"])
    straight(draw, (left_x + left_width + 30, cy - 8), (cx - radius - 150, cy - 8), theme["faint"])
    result_width = draw.textlength("Result", font=bold(84)) / S
    word(draw, theme, "Result", 2400 - 110 - result_width, cy - 62, GREEN)
    straight(draw, (cx + radius + 150, cy - 8), (2400 - 110 - result_width - 30, cy - 8), theme["faint"])
    save(image, "t2s_process_loop_%s.jpg" % theme_name)


def swaps(theme_name, numbers, with_title):
    theme = THEMES[theme_name]
    image, draw = canvas(theme)
    log = numbers["log"]
    columns = 12
    step = 150
    rows = (len(log) + columns - 1) // columns
    left = (2400 - step * (columns - 1)) / 2
    top = (860 if with_title else 750) - step * (rows - 1) / 2
    for index, entry in enumerate(log):
        x = (left + (index % columns) * step) * S
        y = (top + (index // columns) * step) * S
        if entry.get("kept"):
            draw.ellipse((x - 52 * S, y - 52 * S, x + 52 * S, y + 52 * S), fill=GREEN)
            draw.line((x - 22 * S, y + 2 * S, x - 6 * S, y + 20 * S, x + 24 * S, y - 18 * S), fill=(255, 255, 255), width=10 * S, joint="curve")
        else:
            draw.ellipse((x - 40 * S, y - 40 * S, x + 40 * S, y + 40 * S), outline=RED, width=8 * S)
            draw.line((x - 15 * S, y - 15 * S, x + 15 * S, y + 15 * S), fill=RED, width=8 * S)
            draw.line((x - 15 * S, y + 15 * S, x + 15 * S, y - 15 * S), fill=RED, width=8 * S)
    if with_title:
        draw.text((150 * S, 150 * S), "%d swaps tried, %d kept" % (numbers["tried"], numbers["kept"]), font=bold(120), fill=theme["ink"])
    save(image, "t2s_process_real_swaps_%s%s.jpg" % (theme_name, "" if with_title else "_no_text"))


def main():
    os.makedirs(OUT, exist_ok=True)
    numbers = counts()
    for theme_name in THEMES:
        pipeline(theme_name, True)
        pipeline(theme_name, False)
        ring(theme_name)
        swaps(theme_name, numbers, True)
        swaps(theme_name, numbers, False)


if __name__ == "__main__":
    main()
