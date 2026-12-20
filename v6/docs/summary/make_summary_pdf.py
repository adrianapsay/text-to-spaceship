"""Builds T2S-summary.pdf from the figures already in the repository.
    python v6/docs/summary/make_timeline.py
    python v6/docs/summary/make_summary_pdf.py
"""
import os

from PIL import Image as PilImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(HERE))
EVENING = os.path.join(V6, "experiments", "2026-12-19")
INK = colors.HexColor("#191919")
MUTED = colors.HexColor("#666666")
BLUE = colors.HexColor("#257de0")
WIDTH = letter[0] - 1.7 * inch

title = ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=25, leading=29, textColor=INK, spaceAfter=4)
subtitle = ParagraphStyle("subtitle", fontName="Helvetica", fontSize=11.5, leading=16, textColor=MUTED, spaceAfter=10)
heading = ParagraphStyle("heading", fontName="Helvetica-Bold", fontSize=13.5, leading=17, textColor=INK, spaceBefore=12, spaceAfter=5)
body = ParagraphStyle("body", fontName="Helvetica", fontSize=9.8, leading=13.6, textColor=INK, spaceAfter=7, alignment=TA_LEFT)
bullet = ParagraphStyle("bullet", parent=body, leftIndent=13, bulletIndent=2, spaceAfter=3)
caption = ParagraphStyle("caption", fontName="Helvetica", fontSize=8.6, leading=11.6, textColor=MUTED, spaceBefore=3, spaceAfter=10)
cell = ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
cell_bold = ParagraphStyle("cell_bold", parent=cell, fontName="Helvetica-Bold")
big = ParagraphStyle("big", fontName="Helvetica-Bold", fontSize=19, leading=22, textColor=BLUE)
small = ParagraphStyle("small", fontName="Helvetica", fontSize=8.6, leading=11.2, textColor=MUTED)


def picture_parts(path, width, text):
    size = PilImage.open(path).size
    return [Image(path, width=width, height=width * size[1] / size[0]), Paragraph(text, caption)]


def picture(path, width, text):
    return KeepTogether(picture_parts(path, width, text))


def bullets(lines):
    return [Paragraph(line, bullet, bulletText="\u2022") for line in lines]


def grid(rows, widths, header=True):
    data = []
    for row_index, row in enumerate(rows):
        data.append([Paragraph(text, cell_bold if (header and row_index == 0) or column_index == 0 else cell) for column_index, text in enumerate(row)])
    table = Table(data, colWidths=widths, hAlign="LEFT")
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#dddddd")), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 0)]
    if header:
        style.append(("LINEBELOW", (0, 0), (-1, 0), 0.9, INK))
    table.setStyle(TableStyle(style))
    return table


def numbers(items):
    row_top = [Paragraph(value, big) for value, label in items]
    row_bottom = [Paragraph(label, small) for value, label in items]
    table = Table([row_top, row_bottom], colWidths=[WIDTH / len(items)] * len(items), hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    return table


def footer(canvas, document):
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.85 * inch, 0.5 * inch, "Text to Spaceship. UC Berkeley MEng capstone, 2026 to 2027. Conceptual design only, not flight-qualified.")
    canvas.drawRightString(letter[0] - 0.85 * inch, 0.5 * inch, str(document.page))


story = []
story.append(Paragraph("Text to Spaceship", title))
story.append(Paragraph("Type one sentence about a satellite mission. Get back a CubeSat design made of real parts, packed in 3D, and checked. Then find out how wrong it is.", subtitle))
story.append(Paragraph("Dadmehr Ghasemfar. UC Berkeley MEng capstone with Adrian Apsay, Huai-Yi Wang and Sebastian Shunda. Advisor: Douglas McGowan. Faculty: Kosa Goucher-Lambert. Status as of December 20, 2026.", small))
story.append(Spacer(1, 10))
story.append(picture(os.path.join(EVENING, "images", "page_n4.png"), WIDTH * 0.74, "The page for one sentence: a 12U with electric propulsion. Every colour is a subsystem, every tile at the bottom is a check. This one fails four, and the page says so."))

story.append(Paragraph("The idea", heading))
story.append(Paragraph("The first week of a satellite project is mostly spreadsheets. Which radio, which battery, does it fit, does it survive launch. We wanted to see how much of that week a program can do from a single plain sentence, and to be honest about where it gets things wrong.", body))
story.append(Paragraph("So the tool has two rules. Every part is a real commercial part with published data. And every result is labelled: passes, fails, estimate, no published data, or not checked. Missing data never counts as a pass.", body))

story.append(Paragraph("How it works", heading))
story.extend(bullets([
    "<b>Read.</b> Rules pull the size, orbit, lifetime, payload and launch out of the sentence. Anything assumed is listed as assumed.",
    "<b>Pick.</b> A picker chooses parts from a catalog of 529. A fix loop swaps any part that fails a fit, voltage or data check, and logs each swap.",
    "<b>Budget.</b> Power in the worst case, battery through four orbits, hot and cold thermal cases, orbit life across the solar cycle, radiation dose.",
    "<b>Pack.</b> Boards go in a stack on four rods, the way CubeSats are built. A search places everything else. An exact-mesh collision check has to pass before a layout is called certified.",
    "<b>Shake.</b> A finite element model applies launch loads and finds the first vibration frequency. Under 100 Hz fails.",
]))

story.append(PageBreak())
story.append(Paragraph("Seven versions in three months", heading))
story.append(picture(os.path.join(HERE, "timeline.png"), WIDTH, "Filled circles are the versions I led. V1 to V4 are the team's foundation, and V4 is Adrian's."))
story.append(grid([
    ["Version", "What it added", "Why it mattered"],
    ["V1", "A packing optimiser for parts in a CubeSat frame. Genetic and local searches (BRKGA, late-acceptance hill climbing, NSGA-II) propose layouts. A separate validator proves on the true meshes that nothing collides.", "Search can be sloppy if the proof is strict. A 1,480-run benchmark picks the algorithm."],
    ["V2", "Brackets became part of the packing. Each part has to reach a wall or rail, and its bracket competes for space like a part.", "A layout that fits but cannot be bolted down is not a layout."],
    ["V3", "The CubeSat Builder: a questionnaire, 70 real parts with sources, and the analysis behind every number.", "First time the tool chose the parts, not just packed them."],
    ["V4", "Adrian's rebuild: a mission brief in, a certified layout out, and every step exposed as a tool an AI agent can call. Cable routing and a radiation model.", "Made the pipeline something agents and people can both drive."],
    ["V5", "One sentence in. A reader for stated numbers, 459 more parts from the team library, a fix loop, and a page built around the 3D model.", "No form to fill in. But it worked by patching V4 while it ran."],
    ["V6", "V5 merged into V4 properly, its checks turned into tools, and the first scoring against satellites that actually flew.", "One pipeline, and the first honest ruler."],
    ["V7", "The satellite modelled as a stack of boards on rods, the payload packed as a block, and the launch-load check on every design.", "Certified layouts went from 6 of 11 test missions to 12 of 12. Volume used went from 16 % to 38 %."],
], [0.6 * inch, 3.45 * inch, WIDTH - 4.05 * inch]))
story.append(Spacer(1, 8))
story.append(picture(os.path.join(EVENING, "images", "page_n3_vibration.png"), WIDTH * 0.50, "The vibration view for a 6U laser communication satellite. The first mode is at 62 Hz, under the 100 Hz guide, so the Structure tile is red."))

story.append(PageBreak())
story.append(Paragraph("The test: 21 satellites that flew", heading))
story.append(Paragraph("A design tool that only passes its own tests has proved nothing. So I wrote one plain sentence for each of 21 CubeSats that reached orbit, saying only what a customer would know, and compared the tool's design with published figures for the real one. Seven were used while tuning. Fourteen were held out, and the last twelve were committed to the repository before the tool ever saw them.", body))
story.append(numbers([("0.98", "design mass over flown,<br/>on the 7 tuned on"), ("0.72", "the same, on 12<br/>never seen"), ("5 of 17", "attitude control<br/>class matches"), ("20 of 21", "layouts pass every<br/>layout check")]))
story.append(Spacer(1, 10))
mass_left = picture_parts(os.path.join(EVENING, "figures", "mass_against_flown.png"), WIDTH * 0.47, "Design mass over flown mass. The tuned set sits on the line. The held-out sets do not. The tuned number flattered the tool, which is the reason to hold a set out.")
mass_right = picture_parts(os.path.join(EVENING, "figures", "where_the_mass_goes.png"), WIDTH * 0.47, "Mass by subsystem for all 21 designs. The black mark is the satellite that flew.")
mass_pair = Table([[mass_left, mass_right]], colWidths=[WIDTH * 0.5, WIDTH * 0.5])
mass_pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, 0), 10)]))
story.append(mass_pair)
story.append(Paragraph("Why it comes out light", heading))
story.append(Paragraph("Breaking the mass down by subsystem gave the answer. Everything except the payload weighs nearly the same in every design of a given size, while real satellites of one size differ by a factor of two. The catalog also holds few science instruments, so 17 of 21 payloads were placeholder blocks. And the tool sums part masses with no allowance for harness, fasteners or growth.", body))

story.append(PageBreak())
story.append(Paragraph("What else the comparison found", heading))
left = picture_parts(os.path.join(EVENING, "figures", "attitude_grid.png"), WIDTH * 0.36, "Attitude control. 11 of 17 flew a star tracker. The tool chose one on 5.")
right = picture_parts(os.path.join(EVENING, "figures", "ratios_by_measure.png"), WIDTH * 0.50, "Every scored ratio. Solar power and load come out near half of flown, on the few satellites whose sources state them.")
pair = Table([[left, right]], colWidths=[WIDTH * 0.40, WIDTH * 0.60])
pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, 0), 8)]))
story.append(pair)
story.append(picture(os.path.join(EVENING, "flown_layouts", "flown_layouts_sheet.png"), WIDTH * 0.80, "All 21 sentences laid out and checked for launch loads, about four minutes each. One fails: the picker chose a telescope bigger than the frame, and the page says so."))
story.extend(bullets([
    "<b>The layout step holds up.</b> 20 of 21 real-mission sentences get a layout that passes all seven layout checks.",
    "<b>6U frames come out soft.</b> Every 3U is above 349 Hz. Five of eight 6U are under 100 Hz, as low as 50 Hz. Real 6U satellites pass vibration testing, so the frame model is the suspect.",
    "<b>Different missions, same satellite.</b> 21 sentences gave 18 distinct part lists. Three pairs of missions got identical designs.",
    "<b>It repeats.</b> Every sentence designed twice under different random seeds gave the same parts, layout and frequency. That took fixing a tie that Python's set order used to break.",
    "<b>The references disagree too.</b> Two public sources agree within 10 % on only 8 of 18 flown masses. A median over a set means something. One satellite's ratio does not.",
]))

story.append(PageBreak())
story.append(Paragraph("Where it stands", heading))
story.append(grid([
    ["Piece", "State"],
    ["The tool", "V7 works end to end from the command line, as tools for an AI agent, and on a web page. Not deployed publicly yet."],
    ["Tests", "V6: 59 pass. V4 fast suite: 469 pass, 1 known failure."],
    ["Evidence", "21 flown satellites scored, each with its source and data file. A third set of 10 is sealed and has not been run."],
    ["Known wrong", "Bus mass model, star tracker selection, power sizing, 6U frame stiffness, a thin payload catalog, and a reader that misses some payload details."],
    ["Writing", "A list of 29 related works, a conference abstract draft, a paper outline and a method section draft."],
], [1.2 * inch, WIDTH - 1.2 * inch]))
story.append(Paragraph("What comes next", heading))
story.append(Paragraph("The experiment I most want to run is already frozen in the repository. Give the same 21 sentences to three designers: the rule-based picker, an AI agent that can call the tool's checks, and an AI agent with no checks at all. Score all three against what flew. That separates what the model contributes from what the tools contribute, which most evaluations of AI design tools mix together.", body))
story.extend(bullets([
    "<b>January.</b> Run the two agent arms in sessions that have never seen the flown data. Have a second person confirm the scores.",
    "<b>January.</b> Fix the mass model, the star tracker rule and the 6U frame, then score once on the sealed third set.",
    "<b>February.</b> Submit: the Small Satellite Conference abstract is due February 2, and ASME IDETC is the target for the full paper.",
    "<b>Spring.</b> Deploy the tool on Berkeley compute, publish the project site, and put it in front of people who design CubeSats.",
]))
story.append(Paragraph("What I took from it", heading))
story.append(Paragraph("Most of the code was written by AI agents. My job was the part they cannot do for themselves: deciding what counts as evidence, refusing \"it passes its own tests\" as an answer, and reading results for what is missing. The most useful thing I built was not a feature. It was the held-out set, because it caught my own tuning.", body))
story.append(Spacer(1, 6))
story.append(Paragraph("Everything here is conceptual design from published data and simplified physics. Flown values were read from public mission pages and have not all been confirmed by hand. V1 to V4 are the team's work. Numbers and figures come from the repository folder v6/experiments/2026-12-19.", small))

document = SimpleDocTemplate(os.path.join(HERE, "T2S-summary.pdf"), pagesize=letter, leftMargin=0.85 * inch, rightMargin=0.85 * inch, topMargin=0.75 * inch, bottomMargin=0.8 * inch, title="Text to Spaceship: project summary", author="Dadmehr Ghasemfar")
document.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", os.path.join(HERE, "T2S-summary.pdf"))
