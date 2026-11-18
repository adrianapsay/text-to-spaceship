"""Text-to-Spaceship as tools for Claude (Model Context Protocol, stdio).

Claude Code or Claude Desktop starts this process and calls its tools; each tool is one call into core.T2S, which
talks to the running app over HTTP. The app must already be running (./start.sh); the browser shows every change.
The research tools (research.Research) read Dadmehr's benchmark and parts library from disk and need no app.

    uv run --directory backend python run_mcp.py          (what .mcp.json runs)
"""
from __future__ import annotations

from typing import Any

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from .core import T2S, T2SError
from .research import Research

INSTRUCTIONS = """\
Text-to-Spaceship designs a CubeSat from a mission description and packs its parts into the frame.

Usual order: start_design (the user's own words) -> answer_question for what matters to the user, or accept_defaults
for the rest -> get_design (picks, checks, problems) -> fix problems with choose_part (search_catalog to find parts)
-> send_to_layout -> run_layout -> get_layout. The browser at the app's address shows each step.

Keep the app's units and terms (GSD, sun-synchronous orbit, energy margin) and say where values come from. Results
are conceptual designs from published data: never call a design flight-ready. When a check fails, say which and why
before changing anything, and ask the user before choices that trade one requirement for another.

Research data, read-only and without the app: query_nesting_benchmark (Dadmehr's 18-algorithm packing benchmark,
volume density on random part sets) and search_parts_library / get_library_part (his 436-part library). Say which
source a number comes from: the nesting benchmark is not the app's Benchmarks page, and library parts are not
Builder catalog components (they cannot go in a Builder slot). Quote confidence intervals and say when the leader is
tied with others."""

mcp = MCPServer("text-to-spaceship", instructions=INSTRUCTIONS)
api = T2S()
research = Research()

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
EDIT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)


async def _do(fn, *args, **kwargs) -> Any:
    """Run a blocking T2S call off the event loop; the app's refusal becomes the tool's error message."""
    try:
        return await anyio.to_thread.run_sync(lambda: fn(*args, **kwargs))
    except T2SError as exc:
        raise ToolError(str(exc)) from exc


# ============================================================================================ app
@mcp.tool(annotations=READ)
async def app_status() -> dict:
    """What the app is working on now: the project, its CubeSat size and envelope, how many parts it has, and
    whether the layout search is running (with its running time and the recommended minimum)."""
    return await _do(api.status)


# ============================================================================================ Builder
@mcp.tool(annotations=READ)
async def list_designs() -> list[dict]:
    """The Builder designs saved in the app (id, name, last change)."""
    return await _do(api.designs)


@mcp.tool(annotations=EDIT)
async def start_design(statement: str, name: str | None = None) -> dict:
    """Start a new CubeSat design from a mission statement in plain words, e.g. "a 3U CubeSat that images
    California wildfires". Returns what the app understood from the words, the next question of its questionnaire
    (with options, unit, range and the default it would assume, with why) and which questions are still open."""
    return await _do(api.start_design, statement, name)


@mcp.tool(annotations=EDIT)
async def answer_question(design_id: str, qid: str, value: Any = None, unknown: bool = False) -> dict:
    """Answer one questionnaire question (qid from next_question or still_open). value is an option's `value`,
    a number in the question's unit, or a list for multi-choice. unknown=True means "I don't know": the app then
    uses its stated default. Returns the next question; later questions adapt to the answers."""
    return await _do(api.answer, design_id, qid, value, unknown)


@mcp.tool(annotations=EDIT)
async def accept_defaults(design_id: str) -> dict:
    """Answer every open question with the app's default (each is an ASSUMED design choice with a reason).
    Returns all requirements with where each came from: the statement, the user, or a default."""
    return await _do(api.accept_defaults, design_id)


@mcp.tool(annotations=READ)
async def get_requirements(design_id: str) -> dict:
    """A design's requirements so far, the next open question and how complete the questionnaire is."""
    return await _do(api.requirements, design_id)


@mcp.tool(annotations=READ)
async def get_design(design_id: str, detail: str | None = None) -> dict:
    """The design's architecture as it is now: CubeSat size and why, the orbit, the part chosen for each slot with
    the reason, and the checks (overall verdict, counts, and every failing or unknown check with its fix).
    detail gives more: "checks" (all checks), "calcs" (every calculation with equation and inputs), "trade"
    (each CubeSat size compared), or "slot:<slot id>" (one slot with its alternatives and why each lost)."""
    return await _do(api.design, design_id, detail)


@mcp.tool(annotations=READ)
async def search_catalog(category: str | None = None, text: str | None = None) -> dict:
    """Search the component catalog. category is a catalog category id (e.g. camera, adcs_unit, reaction_wheel,
    battery, radio, structure); text matches maker, product, description and size (all words must match).
    Returns compact rows: mass, dimensions, power, price and CAD availability as published."""
    return await _do(api.catalog, category, text)


@mcp.tool(annotations=READ)
async def get_component(component_id: str) -> dict:
    """One catalog component in full: every published value with its source, and which values the maker does not
    publish."""
    return await _do(api.component, component_id)


@mcp.tool(annotations=EDIT)
async def choose_part(design_id: str, slot: str, component_id: str | None, qty: int = 1) -> dict:
    """Put a catalog component in a design slot (slot ids are in get_design's picks and empty_slots), or
    component_id=None to leave the slot empty. Returns the design again so the effect on the checks is visible."""
    return await _do(api.choose_part, design_id, slot, component_id, qty)


@mcp.tool(annotations=EDIT)
async def send_to_layout(design_id: str) -> dict:
    """Send the design's parts to the layout optimiser as a new project and switch the app to it (the browser
    reloads onto it). Refused, with the reason, when a part cannot fit the CubeSat size. Returns the parts sent,
    the parts not packed, and the warnings."""
    return await _do(api.send, design_id, True)


# ============================================================================================ layout
@mcp.tool(annotations=EDIT)
async def run_layout(max_seconds: float | None = None) -> dict:
    """Run the layout search on the current project, then pause it and return the best layout. The search never
    stops by itself: without max_seconds it runs the app's recommended minimum for this CubeSat size (capped at
    300 s of search). Takes that long to answer; analysing newly sent parts first adds time."""
    return await _do(api.run, max_seconds)


@mcp.tool(annotations=READ)
async def get_layout(layout_id: str | None = None) -> dict:
    """A layout of the current project (the best validated one by default): status, the algorithm that found it,
    its metrics and score, and any engineering violations."""
    return await _do(api.layout, layout_id)


# ============================================================================================ research (Dadmehr's data)
@mcp.tool(annotations=READ)
async def query_nesting_benchmark(category: str | None = None, k: int | None = None, algorithm: str | None = None,
                                  top: int = 5, order_study: bool = False) -> dict:
    """Dadmehr's offline nesting benchmark: 18 packing algorithms on random sets of k parts (k = 10, 20, 30) from six
    shape categories (cuboids, simple/complex convex, simple/complex concave, real shapes), scored by volume density
    with 99% confidence intervals. No filter: every algorithm's mean rank, wins and mean score over all groups.
    category and/or k: the top `top` algorithms of each matching group (with aspect ratio, centre-of-mass offset,
    minimum gap, seconds per packing). algorithm: its explanation card (what, how, strengths, weaknesses, cost) and
    where it ranks in every group. order_study=True adds the placement-order study's findings (markdown).
    Read-only; works without the app."""
    return await _do(research.nesting_benchmark, category, k, algorithm, top, order_study)


@mcp.tool(annotations=READ)
async def search_parts_library(text: str | None = None, category: str | None = None, max_mass_g: float | None = None,
                               fits_within_mm: list[float] | None = None, source_type: str | None = None,
                               limit: int = 25) -> dict:
    """Search Dadmehr's satellite parts library (436 real CubeSat parts with STEP/STL geometry). text: words that
    must all appear in the name, vendor, model or subcategory (e.g. "reaction wheel", "gomspace battery").
    category: adcs, power, comms, avionics, payload, propulsion, structures, thermal, mechanisms, harness, fasteners,
    stock. max_mass_g; fits_within_mm=[x, y, z] keeps parts that fit that box in some orientation; source_type:
    datasheet, standard, derived or unverified. No filter: the count per category. Read-only."""
    return await _do(research.search_parts, text, category, max_mass_g, fits_within_mm, source_type, limit)


@mcp.tool(annotations=READ)
async def get_library_part(part_id: str) -> dict:
    """One part of the parts library in full: mass and size with notes, electrical, thermal, RF, ADCS or propulsion
    data, interfaces, cost, availability, where each number came from (source, document, access date), and the
    folder holding its STEP/STL files. Read-only."""
    return await _do(research.part, part_id)


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
