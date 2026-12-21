"""One catalogue part four ways: the maker's photo, the simple shape the packer uses, the detailed model, and three
numbers from its datasheet. No text smaller than a title.
    python make_cards.py <folder of rendered tiles> <folder of part folders>
The tiles come from ../art/part.html. The photos are the makers' own, found by image search: check each one's
photo_source.txt and ask before publishing.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "images")
PARTS = [("payload/gomspace_nanocam_c1u_35mm", "camera"), ("adcs/aac_rw400_50", "wheel"), ("adcs/arcsec_sagitta", "star_tracker"), ("propulsion/enpulsion_nano_r3", "thruster"), ("power/gomspace_nanopower_bpx_100wh", "battery"), ("payload/simera_triscape100", "imager")]
THEMES = {"light": {"bg": (243, 242, 238), "ink": (25, 25, 25), "tile": (255, 255, 255)}, "dark": {"bg": (16, 18, 22), "ink": (242, 242, 242), "tile": (255, 255, 255)}}


def bold(size):
    return ImageFont.truetype("/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf", size)


def rounded(image, radius):
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.size[0], image.size[1]), radius=radius, fill=255)
    return mask


def photo_tile(path, size):
    tile = Image.new("RGB", (size, size), (255, 255, 255))
    photo = Image.open(path).convert("RGB")
    scale = min(size * 0.84 / photo.size[0], size * 0.84 / photo.size[1])
    photo = photo.resize((int(photo.size[0] * scale), int(photo.size[1] * scale)), Image.LANCZOS)
    tile.paste(photo, ((size - photo.size[0]) // 2, (size - photo.size[1]) // 2))
    return tile


def card(tiles_folder, parts_folder, part, name, theme_name, words):
    theme = THEMES[theme_name]
    image = Image.new("RGB", (2400, 1500), theme["bg"])
    draw = ImageDraw.Draw(image)
    size = 700
    gap = 75
    left = (2400 - 3 * size - 2 * gap) // 2
    top = 190 if words else 400
    tiles = [photo_tile(os.path.join(parts_folder, part, "reference_photo.jpg"), size),
             Image.open(os.path.join(tiles_folder, "%s_simple_%s.png" % (name, theme_name))).convert("RGB").resize((size, size), Image.LANCZOS),
             Image.open(os.path.join(tiles_folder, "%s_detail_%s.png" % (name, theme_name))).convert("RGB").resize((size, size), Image.LANCZOS)]
    for index, tile in enumerate(tiles):
        image.paste(tile, (left + index * (size + gap), top), rounded(tile, 44))
    if words:
        for index, word in enumerate(["Real", "Simple", "Detailed"]):
            x = left + index * (size + gap)
            draw.text((x + (size - draw.textlength(word, font=bold(96))) / 2, top + size + 36), word, font=bold(96), fill=theme["ink"])
        data = json.load(open(os.path.join(parts_folder, part, "part.json")))
        dims = data["dimensions_mm"]
        mass = data["mass_g"]
        facts = ["%.1f kg" % (mass / 1000.0) if mass >= 1000 else "%d g" % round(mass), "%d \u00d7 %d \u00d7 %d mm" % (round(dims["x"]), round(dims["y"]), round(dims["z"]))]
        power = ((data.get("electrical") or {}).get("power_W") or {})
        watts = power.get("nominal") or power.get("peak")
        if watts:
            facts.append("%g W" % watts)
        line = "     ".join(facts)
        draw.text(((2400 - draw.textlength(line, font=bold(110))) / 2, top + size + 220), line, font=bold(110), fill=theme["ink"])
    image.save(os.path.join(OUT, "t2s_part_%s_%s%s.jpg" % (name, theme_name, "" if words else "_no_text")), quality=93)


def wall(tiles_folder, theme_name, kind):
    theme = THEMES[theme_name]
    image = Image.new("RGB", (2400, 1500), theme["bg"])
    size = 640
    left = (2400 - 3 * size - 2 * 60) // 2
    top = (1500 - 2 * size - 60) // 2
    for index, (part, name) in enumerate(PARTS):
        tile = Image.open(os.path.join(tiles_folder, "%s_%s_%s.png" % (name, kind, theme_name))).convert("RGB").resize((size, size), Image.LANCZOS)
        image.paste(tile, (left + (index % 3) * (size + 60), top + (index // 3) * (size + 60)), rounded(tile, 40))
    image.save(os.path.join(OUT, "t2s_parts_six_%s_%s_no_text.jpg" % (kind, theme_name)), quality=93)


def main():
    tiles_folder, parts_folder = sys.argv[1], sys.argv[2]
    os.makedirs(OUT, exist_ok=True)
    for part, name in PARTS:
        for theme_name in THEMES:
            card(tiles_folder, parts_folder, part, name, theme_name, True)
            card(tiles_folder, parts_folder, part, name, theme_name, False)
    for theme_name in THEMES:
        wall(tiles_folder, theme_name, "detail")
        wall(tiles_folder, theme_name, "simple")


if __name__ == "__main__":
    main()
