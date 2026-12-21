"""Puts page screenshots in a frame under a large headline, so they read from far away.
    python v6/docs/summary/portfolio/posters/make_ui_ads.py <folder of raw 3200x1800 screenshots> <out folder>"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAW, OUT = sys.argv[1], sys.argv[2]
FONTS = "/usr/share/fonts/opentype/inter/"
W, H = 2400, 1350
ADS = [
    ("u01_home_typed", "Start with a sentence.", (47, 128, 237), (560, 420, 2640, 1010)),
    ("u05_drawer_layout", "See it packed.", (244, 114, 48), None),
    ("u03_drawer_parts", "Real parts, with reasons.", (25, 184, 143), None),
    ("u04_drawer_power", "Power, checked on the worst lap.", (242, 177, 0), None),
    ("u06_drawer_structure", "Shaken on a launch model.", (236, 111, 165), None),
    ("u07_drawer_thermal", "Hot case. Cold case.", (214, 64, 54), None),
    ("u10_view_options_exploded", "Pull it apart.", (47, 128, 237), None),
    ("u15_not_a_cubesat_rover_box", "Any box. Not only CubeSats.", (90, 100, 112), None),
    ("u12_hover_tile", "Every number explains itself.", (18, 161, 80), None),
]
for index, (name, headline, colour, crop) in enumerate(ADS):
    image = Image.new("RGB", (W, H), colour)
    draw = ImageDraw.Draw(image)
    draw.text((120, 80), headline, font=ImageFont.truetype(FONTS + "InterDisplay-Bold.otf", 128), fill=(255, 255, 255))
    shot = Image.open(os.path.join(RAW, name + ".png")).convert("RGB")
    if crop:
        shot = shot.crop(crop)
    width = W - 240
    shot = shot.resize((width, int(shot.height * width / shot.width)), Image.LANCZOS)
    shot = shot.crop((0, 0, width, min(shot.height, H - 300)))
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, shot.width, shot.height + 60), radius=36, fill=255)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((120, 316, 120 + shot.width, H + 80), radius=36, fill=(0, 0, 0, 90))
    image.paste(Image.alpha_composite(image.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(26))).convert("RGB"))
    image.paste(shot, (120, 300), mask)
    slug = headline.lower().replace(".", "").replace(",", "").replace(" ", "_")[:28].strip("_")
    image.save(os.path.join(OUT, "t2s_ui_ad_%02d_%s.jpg" % (index + 1, slug)), quality=92)
print("ui ads done")
