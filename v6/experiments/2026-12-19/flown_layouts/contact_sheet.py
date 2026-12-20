"""Puts the 3D pictures of the 21 flown-mission designs on one sheet, each with its result underneath.
    python v6/experiments/2026-12-19/flown_layouts/contact_sheet.py <folder of flown-sXX.png pictures>
Reads flown_layouts.csv beside this file and the names in v6/reference. Writes flown_layouts_sheet.png beside this file.
"""
import csv
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
PICTURES = sys.argv[1]
names = {}
for file_name in ("flown.json", "flown_set2.json"):
    for flown in json.load(open(os.path.join(V6, "reference", file_name), encoding="utf-8")):
        names[flown["id"]] = "%s (%dU)" % (flown["name"].split(" (")[0], flown["size_u"])
rows = [row for row in csv.DictReader(open(os.path.join(HERE, "flown_layouts.csv"), encoding="utf-8")) if row["finished"] == "True"]
order = {"set1_tuned": 0, "set1_held_out": 1, "set2_held_out": 2}
rows.sort(key=lambda row: (order[row["set"]], names[row["satellite"]]))
COLUMNS = 7
CELL_W = 300
PICTURE_H = 345
CELL_H = PICTURE_H + 74
TOP = 92
font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
bold_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
title_font = ImageFont.truetype(bold_path, 26)
name_font = ImageFont.truetype(bold_path, 17)
text_font = ImageFont.truetype(font_path, 15)
sheet_rows = (len(rows) + COLUMNS - 1) // COLUMNS
sheet = Image.new("RGB", (COLUMNS * CELL_W + 40, TOP + sheet_rows * CELL_H + 50), "white")
draw = ImageDraw.Draw(sheet)
certified = sum(1 for row in rows if row["certified"] == "True")
draw.text((24, 20), "One sentence each for %d CubeSats that flew: what T2S laid out" % len(rows), font=title_font, fill="#191919")
draw.text((24, 56), "%d of %d layouts pass all 7 layout checks. Green: certified. Orange: not certified. Hz is the first vibration frequency; under 100 fails." % (certified, len(rows)), font=text_font, fill="#666666")
for index, row in enumerate(rows):
    x = 20 + (index % COLUMNS) * CELL_W
    y = TOP + (index // COLUMNS) * CELL_H
    picture = Image.open(os.path.join(PICTURES, "flown-" + row["sentence_id"] + ".png")).convert("RGB")
    scale = min((CELL_W - 12) / picture.width, PICTURE_H / picture.height)
    picture = picture.resize((int(picture.width * scale), int(picture.height * scale)))
    draw.rectangle((x + 6, y, x + CELL_W - 6, y + PICTURE_H), fill=picture.getpixel((2, 2)))
    sheet.paste(picture, (x + 6 + (CELL_W - 12 - picture.width) // 2, y + (PICTURE_H - picture.height) // 2))
    passed = row["certified"] == "True"
    draw.ellipse((x + 8, y + PICTURE_H + 12, x + 20, y + PICTURE_H + 24), fill="#00b894" if passed else "#f47230")
    draw.text((x + 26, y + PICTURE_H + 8), names[row["satellite"]], font=name_font, fill="#191919")
    frequency = "" if not row["f1_hz"] else ", %d Hz" % round(float(row["f1_hz"]))
    draw.text((x + 8, y + PICTURE_H + 34), "%s parts, %s %% full%s" % (row["parts"], row["fill_pct"], frequency), font=text_font, fill="#666666")
sheet.save(os.path.join(HERE, "flown_layouts_sheet.png"))
print("wrote sheet with", len(rows), "designs")
