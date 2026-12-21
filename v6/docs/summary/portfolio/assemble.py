"""Assembles the numbered portfolio pictures as JPG files.
    python v6/docs/summary/portfolio/assemble.py <raw screenshots> <graphics> <sheet pictures> <out folder>
Raw screenshots are 3200 x 1800 page pictures (see CAPTIONS.md for how they were taken)."""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
EVENING = os.path.join(V6, "experiments", "2026-12-19")
RAW, GRAPHICS, SHEET, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
BACKGROUND = (235, 234, 229)


def save(image, name, width=2000):
    image = image.convert("RGB")
    if image.width > width:
        image = image.resize((width, int(image.height * width / image.width)), Image.LANCZOS)
    image.save(os.path.join(OUT, name + ".jpg"), quality=90)
    print(name, image.size)


def raw(name):
    return Image.open(os.path.join(RAW, name + ".png"))


def render(name, box=(800, 260, 2400, 1500)):
    return raw(name).crop(box)


lineup_names = [("n2_layout", "3U weather"), ("n1_layout", "3U internet of things"), ("t1_layout", "6U Earth imager"), ("n5_layout", "6U hyperspectral"), ("n4_layout", "12U technology demo")]
tiles = [render(name, (1050, 300, 2150, 1500)) for name, label in lineup_names]
lineup = Image.new("RGB", (sum(tile.width for tile in tiles), tiles[0].height + 150), BACKGROUND)
draw = ImageDraw.Draw(lineup)
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 46)
x = 0
for tile, (name, label) in zip(tiles, lineup_names):
    lineup.paste(tile, (x, 0))
    draw.text((x + tile.width / 2, tiles[0].height + 50), label, font=font, fill=(60, 60, 60), anchor="mm")
    x += tile.width
save(lineup, "t2s_01_lineup", 2400)
save(raw("home"), "t2s_02_front_page")
save(raw("t1_layout"), "t2s_03_page_6u_imager")
save(raw("n4_layout"), "t2s_04_page_12u")
save(raw("n3_vibration"), "t2s_05_vibration")
save(raw("n3_stress"), "t2s_06_stress")
save(raw("t9_thermal"), "t2s_07_thermal_drawer")
save(raw("t5_requirements"), "t2s_08_requirements_drawer")
save(raw("t6_impossible"), "t2s_09_says_no_1u")
save(raw("n9_layout"), "t2s_10_says_no_moon")
save(render("n2_layout"), "t2s_11_render_3u")
save(render("n4_layout"), "t2s_12_render_12u")
save(render("n5_layout"), "t2s_13_render_6u")
save(Image.open(os.path.join(GRAPHICS, "g_pipeline.png")), "t2s_14_pipeline")
save(Image.open(os.path.join(os.path.dirname(HERE), "timeline.png")), "t2s_15_versions")
save(Image.open(os.path.join(GRAPHICS, "g_stack_change.png")), "t2s_16_stack_change")
save(Image.open(os.path.join(EVENING, "flown_layouts", "flown_layouts_sheet.png")), "t2s_17_layouts_21_flown", 2140)
save(Image.open(os.path.join(GRAPHICS, "g_tuned_held_out.png")), "t2s_18_tuned_held_out")
save(Image.open(os.path.join(EVENING, "figures", "mass_against_flown.png")), "t2s_19_mass_against_flown")
save(Image.open(os.path.join(EVENING, "figures", "where_the_mass_goes.png")), "t2s_20_where_the_mass_goes")
save(Image.open(os.path.join(EVENING, "figures", "attitude_grid.png")), "t2s_21_attitude_grid")
save(Image.open(os.path.join(EVENING, "figures", "ratios_by_measure.png")), "t2s_22_ratios_by_measure")
save(Image.open(os.path.join(GRAPHICS, "g_frequency_mass.png")), "t2s_23_frequency_mass")
save(Image.open(os.path.join(GRAPHICS, "g_references.png")), "t2s_24_references_disagree")
save(Image.open(os.path.join(GRAPHICS, "g_experiment.png")), "t2s_25_experiment")
save(Image.open(os.path.join(EVENING, "images", "flown_s13_raincube_50hz.png")), "t2s_26_flown_sentence_50hz")
save(Image.open(os.path.join(EVENING, "images", "flown_s06_dove_not_certified.png")), "t2s_27_flown_sentence_not_certified")
pair_names = ["flown-s01", "flown-s13", "flown-s05", "flown-s20"]
pairs = [Image.open(os.path.join(SHEET, name + ".png")).convert("RGB") for name in pair_names if os.path.exists(os.path.join(SHEET, name + ".png"))]
strip = Image.new("RGB", (sum(p.width for p in pairs), max(p.height for p in pairs)), BACKGROUND)
x = 0
for p in pairs:
    strip.paste(p, (x, 0))
    x += p.width
save(strip, "t2s_28_four_flown_layouts")
