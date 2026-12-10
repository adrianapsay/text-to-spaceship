"""V4 as tools for Claude (Model Context Protocol, stdio): the server "t2s-v4".

Each tool is one service operation (t2s_v4.service.call), so MCP, REST (/api/v4) and the CLI (t2s4) give the same
answers. Unlike V3's MCP server this one needs no running app: it imports V4 in process, packs in its own process
pools and writes only under v4/data/ (T2S_V4_DATA moves it). Runs keep going in this process between tool calls;
get_run follows them.

    v4/t2s4-mcp                                                     (what v4/mcp.json and .mcp.json run)
    cd backend && PYTHONPATH=../v4/server uv run --frozen python -m t2s_v4.mcp_server

Tool inputs are strict (unknown fields are refused) and carry units in their names. Misuse comes back as a tool
error whose text is the service's JSON error payload {error: {code, message, valid_values?}}.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Annotated, Any, Literal

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from pydantic import ConfigDict, Field

from . import activity
from . import contract as C
from . import paths

paths.ensure_import_paths()

from . import service  # noqa: E402
from .engine import pool  # noqa: E402

SERVER_NAME = "t2s-v4"

WATCH_URL = (os.environ.get("T2S_V4_UI_URL") or "http://127.0.0.1:8769").strip().rstrip("/") + "/"

INSTRUCTIONS = """\
T2S V4 turns a mission brief (t2s-brief/1 JSON) into CubeSat layouts, or layouts in any rectangular box, and certifies
them. Certified means every hard
check passed, decided by one deterministic gate; you propose, the engine checks. Results are concept-level designs
from published catalog data: never call one flight-ready or flight-qualified.

Usual order: validate_brief -> start_run (the brief's parts, plus V3's Builder picks for any required subsystem
the brief names no part for; V1 and V4 packers x seeds 1-3 at the brief's size) -> get_run with since_seq = the
last_seq you saw and wait_s up to 30, repeated until status is done -> compare_variants (certified first, then most
checks passed, then fill). get_variant shows one variant's geometry (placements with world boxes, part sizes and roles,
the envelope), which you need before proposing poses. If the verdict is certified, get_outputs gives the BOM of
best_variant_id. If not, certify_layout lists each failure with measured, limit, unit, parts and a hint;
explain_check gives the rule, the source of the limit and the fix direction. To try again: generate_variants (more seeds or another size) or propose_layout (other
catalog parts, or your own poses), then certify_layout on the new variant. generate_build_log writes the run's
story as one static page.

Say "N of M checks pass" for an uncertified variant and never round it up. Keep units and the exact labels
(VALIDATED, ENGINEERING-CONSTRAINED, IDEALIZED, "simplified shape", "Not checked yet"). A run that ends "No certified
layout" is an answer: report it with its reason. Resources: t2s-v4://brief-schema, t2s-v4://catalog,
t2s-v4://checks, t2s-v4://form-factors.

Custom container (other teams: a UAV avionics bay, a lab case): give the brief "container": {"inner_mm": [x, y, z],
"wall_mm"?, "name"?, "com_box_mm"?} with "form_factor": "choose". Sides are 10 mm to 20,000 mm; parts pack from the -z
face. The run's form factor is then "custom": the same packers and collision certifier, inside a plain box with no
CubeSat frame. The checks are the geometry (placed, no overlap, the part gap, inside the box), the container check,
the brief's own limits, and the centre-of-mass box when the brief gives one; the CubeSat checks (Stage 2 frame,
mounting, CDS box) do not apply and are listed in not_checked_yet. Never call such a layout a CubeSat certification."""

INSTRUCTIONS += ("\n\nA minimal brief (the full schema is the resource t2s-v4://brief-schema): "
                 '{"format": "t2s-brief/1", "id": "plane-bay", "title": "Our avionics bay", '
                 '"category": "custom_container", "difficulty": 1, "mission_summary": "Arrange the avionics bay.", '
                 '"form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "com_box_mm": [15, 15, 60]}, '
                 '"required_parts": [{"catalog_id": "xiphos-q7"}, {"stl_path": "v4/data/user-parts/team/battery.stl", '
                 '"mass_g": 300, "name": "Battery"}], "constraints": {"max_mass_kg": 2.0, "min_clearance_mm": 3.0}, '
                 '"expected": {"feasible": true, "reason": "Your own guess, for the record."}}. For a CubeSat use '
                 '"category": "simple" and "form_factor": "3U", "6U" or "12U" with no container. The user\'s limits '
                 "go in the brief: the gap between parts is constraints.min_clearance_mm (default 2.2 mm), the mass "
                 "limit constraints.max_mass_kg, a centre-of-mass box container.com_box_mm (half-widths). A user STL "
                 "part must be a file inside the T2S folder (copy it under v4/data/user-parts/), in millimetres.")

INSTRUCTIONS += ("\n\nCustom bracket, adapter plate or standoff (Phase 5): generate_part runs your build123d script "
                 "sandboxed and checks the part (one valid watertight solid, minimum wall, print volume, envelope). "
                 "Fix the failures it lists and call it again until valid; a valid part comes with a brief user part "
                 "(stl_path, mass_g, name).")
INSTRUCTIONS += ("\n\nWhen the user wants to know how the parts were packed, call get_steps on the variant (usually "
                 "best_variant_id) and explain it to them yourself, in plain words. Its default answer is a summary "
                 "small enough to read at once: the layout's name, the packer's rule (said once), the order the parts "
                 "went in with each part's name and one sentence on what it rests on and beside, the used length after "
                 "it and its bracket, the centre-of-mass shift if any, and the search in brief (evaluations, "
                 "improvements, first and last score). Walk the user through that order step by step, keeping the "
                 "units, and give them view_url to watch it. For one part's pose, what it touches and its bracket, ask "
                 "detail \"frames\" with start = its step; for the poses of the better layouts the search found, "
                 "detail \"improvements\"; they come 5 frames or 2 improvements a page. A proposed layout with its "
                 "own poses has no steps. The packer does not record the corners it rejected, so do not claim one was "
                 "better than another.")
INSTRUCTIONS += ("\n\nstart_run and get_run return view_url, the V4 app's page for the run "
                 "(${T2S_V4_UI_URL:-http://127.0.0.1:8769}/?run=<run_id>), where the user can watch it pack step by "
                 "step. Give it to the user, and say plainly that it works only while the V4 app (its API and screen) "
                 "is running on the same data folder as this server; if it is not running, the link shows nothing.")
INSTRUCTIONS += ("\n\nThe person may be watching the V4 app's live screen at " + WATCH_URL + ", which shows each call "
                 "you make here as it happens (with your reason) and the layout as the packer builds it. At the start of a "
                 "design session, give the person that link once, saying it works while the V4 app runs on the same "
                 "data folder as this server. Every tool takes an optional `reason`: fill it on each call with "
                 "one short sentence in your own words on why you are making the call, e.g. \"Asking for a longer search "
                 "because every layout left the camera out.\" It is shown to the person, never used in the design.")
INSTRUCTIONS += ("\n\nPackers. Name them to people by their plain names, never by id: start_run packs with the Builder "
                 "(V1, builds layouts part by part, the baseline) and the Search (V4, breeds part orders and polishes "
                 "the best) by default. The Breeder (V2), Climber (V3), Relay (V5), Parallel (V6) and Trade-off (V9) "
                 "packers also run, through start_run's or generate_variants' `packers` (ids). The Mixed relay (V5m), "
                 "Drop relay (V7) and Solver (CP-SAT) do not run here, and list_packers says why. list_packers answers "
                 "one line per packer (what it does, its benchmark mean rank with the spread, how it did in a run "
                 "with run_id); give it `packer` for one packer's full evidence (the packer benchmark, this app's "
                 "brief benchmark, Dadmehr's nesting benchmark as context only). No recorded decision explains the "
                 "default pair; list_packers gives the reason the evidence supports, marked as inferred, so say that "
                 "if asked. When you pick packers, say why in `reason` (e.g. \"Adding the Trade-off packer, best mean "
                 "rank in the packer benchmark, though never tested inside a frame.\"). Quote a number with its "
                 "source and spread, and say when packers are tied. A packer's rank is never a verdict; only the "
                 "certifier certifies a layout.")
INSTRUCTIONS += ("\n\nChoosing packers with the user. When the user has not named packers, call recommend_packers "
                 "with the brief before start_run. If its `ask` is null, make the call in `plan` and give its "
                 "`reason` sentence as the call's `reason`; tell the user in one plain sentence which kinds of packer "
                 "you are running and why, in goals, not algorithm names (those stay one click away in list_packers "
                 "and the live view). If `ask` is not null, ask the user that one question in the conversation, "
                 "with its options in plain words, then follow the chosen option's `plan` and give its `reason`. "
                 "Ask at most one packing question per design session unless the user invites more: pass "
                 "asked_already true once you have asked. If the user said what they want (a quick answer, a "
                 "thorough search, a comparison of packers), pass it as `goal` and do not ask. After a run with no "
                 "certified layout, call recommend_packers with run_id: a null `plan` and null `ask` means no packer "
                 "can fix it, so report why. Never invent evidence: quote only what `evidence` says, with its source; "
                 "say ties are ties, and that the default pair has no recorded reason when asked why. Use each evidence item's "
                 "plain `says` with people; its `numbers` (A12, Holm p, medians) are for when they ask for them, and "
                 "the packers go by their plain names (`plan.names`), not their ids.")
INSTRUCTIONS += ("\n\nThe pipeline. A certified layout is not a verified design. After a run, call get_pipeline: it "
                 "reads the team's six stages (prompt, requirements, subsystems, layout, verification, build package) "
                 "and says what passes, what fails, what cannot be decided because a maker publishes no data "
                 "(unproven) and what nothing checks yet (not_checked, e.g. structure and vibration). Tell the user "
                 "the headline and the failing items with their fixes before changing anything; a failure in "
                 "subsystems or verification means choosing other parts (list_catalog), which trades one requirement "
                 "for another, so ask first. Before packing, check_design gives the same stages for a brief, so a part "
                 "that cannot meet the mission is changed before any packing time is spent. Never call the design "
                 "verified: it stays a conceptual design. Structure and vibration: call check_structure on the "
                 "layout (wait_s 120); it runs V3's finite-element checks (the whole satellite's natural frequency "
                 "and launch stresses, and any bracket that needs designing) and get_pipeline then shows them.")
INSTRUCTIONS += ("\n\nFrom a sentence (V6). When the person describes a mission in their own words, read_sentence shows "
                 "what fixed code reads from it, the real parts it picks and a brief, in seconds; start_design runs "
                 "the whole flow (parts, packing, structure, build package) in the background, followed with "
                 "get_design. One discipline at a time: check_power, check_battery, check_thermal, check_orbit_life "
                 "and check_radiation give that discipline's items on a run, each with its equation, inputs and "
                 "source, so you can read one, explain it and decide the next step without reading the whole "
                 "pipeline. Items whose source starts with 'V6 estimate' are first estimates: say so, and never count "
                 "them toward certification. When the energy margin is short or parts were left out, "
                 "what_would_work gives options (a bigger size, the payload on less of each orbit); offer them and "
                 "ask before acting, since each trades one requirement for another.")
from . import hosted as _hosted  # noqa: E402

mcp = MCPServer(SERVER_NAME, title="Text-to-Spaceship V4", instructions=INSTRUCTIONS, version="3b",
                **_hosted.server_auth_kwargs())

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
# get_outputs writes bom.json once (and an output.made event); calling it again changes nothing.
WRITE_ONCE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)

# Seconds a tool may take before it answers with a time-limit error. Runs themselves go on in the background;
# these bound one call. get_run gets its own wait_s on top.
TIME_LIMIT_S = {
    "validate_brief": 30.0, "start_run": 120.0, "generate_variants": 120.0, "propose_layout": 120.0,
    "certify_layout": 120.0, "compare_variants": 30.0, "explain_check": 30.0, "get_run": 15.0, "get_outputs": 30.0,
    "get_variant": 30.0,
    "generate_build_log": 60.0, "list_catalog": 30.0, "list_packers": 30.0, "recommend_packers": 30.0,
}
TIME_LIMIT_S["generate_part"] = 60.0      # plus the call's own timeout_s (the sandboxed run)
TIME_LIMIT_S["get_steps"] = 30.0
TIME_LIMIT_S["get_pipeline"] = 60.0
TIME_LIMIT_S["check_design"] = 60.0
TIME_LIMIT_S["check_structure"] = 330.0     # its own wait_s is at most 300 s
TIME_LIMIT_S["attribute_constraints"] = 630.0
TIME_LIMIT_S["export_package"] = 120.0
TIME_LIMIT_S["read_sentence"] = 120.0
TIME_LIMIT_S["route_harness"] = 60.0
for _op in C.DISCIPLINE_OPS:
    TIME_LIMIT_S[_op] = 120.0          # the first call on a run also computes its radiation dose (under a minute)
TIME_LIMIT_S["what_would_work"] = 180.0
TIME_LIMIT_S["start_design"] = 30.0
TIME_LIMIT_S["get_design"] = 15.0       # plus its own wait_s (at most 30 s)
if os.environ.get("T2S_V4_MCP_TIME_SCALE"):
    TIME_LIMIT_S = {k: v * float(os.environ["T2S_V4_MCP_TIME_SCALE"]) for k, v in TIME_LIMIT_S.items()}

Reason = Annotated[str | None, Field(max_length=1000, description=activity.REASON_DESC)]
RunId = Annotated[str, Field(description="Run id from start_run, e.g. run-20261115-120000-ab12.", min_length=1)]
VariantId = Annotated[str, Field(description="Variant id from get_run or compare_variants, e.g. v4-s1, v1-s2-6u, p1.",
                                 min_length=1)]
BriefArg = Annotated[dict[str, Any] | str, Field(
    description="The brief: a t2s-brief/1 JSON object, its JSON text, or a file path (relative to the repo root), "
                "e.g. benchmarks/briefs/simple-3u-amateur-relay.json. For any rectangular box instead of a CubeSat, "
                "add \"container\": {\"inner_mm\": [x, y, z]} (mm) with \"form_factor\": \"choose\", e.g. "
                "benchmarks/briefs/custom-container-uav-avionics-bay.json. Schema: resource t2s-v4://brief-schema.")]


HOSTED_WAIT_S = 120.0


def _error_result(payload: dict) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(payload))], structured_content=payload,
                          is_error=True)


async def _do(name: str, args: dict[str, Any], extra_s: float = 0.0, reason: str | None = None) -> Any:
    """One service operation off the event loop, within its time limit, logged in the activity feed as "mcp" with
    the agent's reason. A service error payload becomes the tool's error result (its JSON text), so the caller sees
    code, message and valid_values."""
    if _hosted.hosted() and isinstance(args.get("wait_s"), (int, float)) and args["wait_s"] > HOSTED_WAIT_S:
        extra_s -= min(extra_s, args["wait_s"] - HOSTED_WAIT_S)
        args = {**args, "wait_s": HOSTED_WAIT_S}      # claude.ai stops waiting for a tool call after 300 s
    limit = TIME_LIMIT_S[name] + extra_s
    args = {k: v for k, v in args.items() if v is not None}
    with anyio.move_on_after(limit) as scope:
        out = await anyio.to_thread.run_sync(lambda: service.call(name, args, via="mcp", reason=reason),
                                             abandon_on_cancel=True)
    if scope.cancelled_caught:
        raise ToolError(f"{name} did not answer within {limit:g} s. A run keeps going in the background; call get_run "
                        "to follow it.")
    if "error" in out:
        return _error_result(out)
    return out


# ============================================================================================ tools
@mcp.tool(annotations=READ)
async def validate_brief(brief: BriefArg, reason: Reason = None) -> C.ValidateBriefOut:
    """Use first, on any brief: whether it is valid (errors with paths), its sha256, whether V4 can run it
    (unsupported_reason, e.g. library parts or 1U-2U, is not a failure) and packs_in (a CubeSat size or the brief's
    custom container)."""
    return await _do("validate_brief", {"brief": brief}, reason=reason)


@mcp.tool(annotations=WRITE)
async def start_run(
    brief: BriefArg,
    budget_evals: Annotated[int, Field(ge=1, le=C.MAX_BUDGET_EVALS,
                                       description="Packing budget per variant in box-decode equivalents (V3 runner "
                                                   "default 2000, at most 50000). Not seconds.")] = 2000,
    wall_limit_s: Annotated[float, Field(gt=0, le=C.MAX_WALL_LIMIT_S,
                                         description="Hard wall-time guard per variant, seconds (at most 600); a "
                                                     "variant that hits it is recorded timed_out, never "
                                                     "certified.")] = 120.0,
    feedback: Annotated[Literal["structured", "plain"], Field(
        description="structured: failures carry measured, limit, unit, parts and hint. plain: check and one "
                    "sentence only.")] = "structured",
    packers: Annotated[list[C.Packer] | None, Field(min_length=1, description=(
        "Packer ids to run, seeds 1-3 each (default V1 and V4, the Builder and the Search). V1 the Builder, V2 the "
        "Breeder, V3 the Climber, V4 the Search, V5 the Relay, V6 the Parallel packer, V9 the Trade-off packer; "
        "list_packers says what each does and its benchmark evidence. Say why you chose them in reason."))] = None,
    reason: Reason = None,
) -> C.StartRunOut:
    """Use to design from a valid brief: its parts plus V3's Builder picks for required subsystems it names no part
    for, packed by the Builder and Search (or your packers) x seeds 1-3 at its size (a brief "container": exactly
    its parts, in that box). Returns run_id at once; follow it with get_run."""
    return await _do("start_run", {"brief": brief, "budget_evals": budget_evals, "wall_limit_s": wall_limit_s,
                                   "feedback": FIXED_FEEDBACK or feedback, "packers": packers}, reason=reason)


@mcp.tool(annotations=WRITE)
async def generate_variants(
    run_id: RunId,
    form_factor: Annotated[Literal["3U", "6U", "12U", "custom"], Field(
        description="CubeSat size to pack in; a size other than the brief's fails its form_factor check. 'custom' for "
                    "(and only for) a run whose brief gives a custom container.")],
    seeds: Annotated[int, Field(ge=1, le=5, description="Seeds per packer (1 to 5).")] = 3,
    packers: Annotated[list[C.Packer], Field(min_length=1, description=(
        "Packer ids to run: V1 the Builder, V2 the Breeder, V3 the Climber, V4 the Search, V5 the Relay, V6 the "
        "Parallel packer, V9 the Trade-off packer (list_packers says how each works and how it did in the "
        "benchmarks). Explain your choice in reason."))] = ["V1", "V4"],  # noqa: B006
    budget_evals: Annotated[int, Field(ge=1, le=C.MAX_BUDGET_EVALS,
                                       description="Packing budget per variant, box-decode equivalents (at most "
                                                   "50000).")] = 2000,
    reason: Reason = None,
) -> C.GenerateVariantsOut:
    """Use when a run found no certified layout and more seeds, another packer or another size might: adds variants
    to the run in the background (ids like v4-s4 or v4-s1-6u); follow them with get_run."""
    return await _do("generate_variants", {"run_id": run_id, "form_factor": form_factor, "seeds": seeds,
                                           "packers": packers, "budget_evals": budget_evals}, reason=reason)


class PartQtyArg(C.PartQty):
    model_config = ConfigDict(extra="forbid", title="PartQty")


class PoseArg(C.Pose):
    model_config = ConfigDict(extra="forbid", title="Pose")


@mcp.tool(annotations=WRITE)
async def propose_layout(
    run_id: RunId,
    parts: Annotated[list[PartQtyArg], Field(min_length=1, description="Catalog parts to pack, each {part_id: "
                                                                         "catalog id, qty}. The frame is added when "
                                                                         "none is given.")],
    poses: Annotated[list[PoseArg] | None, Field(description="Optional: one pose per packed unit, {part_id, orient "
                                                               "(0-23 into ROTATIONS), position_mm [x, y, z] from the "
                                                               "envelope centre}. Unit ids are the catalog id, or "
                                                               "<catalog_id>.<n> when qty > 1. Omit to let the V4 "
                                                               "packer (seed 1) place them.")] = None,
    reason: Reason = None,
) -> C.ProposeLayoutOut:
    """Use to try your own part set or your own placement: returns a new variant id (p1, p2 ...); with poses the
    layout is only checked, without them the engine packs it. Then certify_layout on it."""
    return await _do("propose_layout", {"run_id": run_id, "parts": [p.model_dump() for p in parts],
                                        "poses": [p.model_dump() for p in poses] if poses is not None else None},
                     reason=reason)


@mcp.tool(annotations=READ)
async def certify_layout(run_id: RunId, variant_id: VariantId, reason: Reason = None) -> C.CertifyLayoutOut:
    """Use to get the verdict on one finished variant: certified (only when every check passes, from the one
    gate), N of M checks pass, every check, and each failure with measured, limit, unit, parts and hint."""
    return await _do("certify_layout", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def compare_variants(run_id: RunId, reason: Reason = None) -> C.CompareVariantsOut:
    """Use to rank a run's variants: certified first, then most checks passed, then fill, with mass,
    centre-of-mass offset and smallest clearance (exact only when settled at level G4)."""
    return await _do("compare_variants", {"run_id": run_id}, reason=reason)


@mcp.tool(annotations=READ)
async def explain_check(
    run_id: RunId, variant_id: VariantId,
    check: Annotated[str, Field(min_length=1, description="Check name from certify_layout, e.g. layout_validated, "
                                                          "max_mass_kg, com_offset_max_mm. Rules: resource "
                                                          "t2s-v4://checks.")],
    reason: Reason = None,
) -> C.ExplainCheckOut:
    """Use before fixing a failed check: its rule, what was measured against which limit (with unit and source),
    the parts involved and a hint (axis plus mm, or a direction for an overlap)."""
    return await _do("explain_check", {"run_id": run_id, "variant_id": variant_id, "check": check}, reason=reason)


@mcp.tool(annotations=READ)
async def get_run(
    run_id: RunId,
    since_seq: Annotated[int | None, Field(ge=0, description="Only events with seq greater than this; pass the "
                                                             "last_seq of the previous call.")] = None,
    wait_s: Annotated[float, Field(ge=0, le=30, description="Long-poll: wait up to this many seconds for a new event "
                                                            "(0 to 30).")] = 0.0,
    reason: Reason = None,
) -> C.GetRunOut:
    """Use to follow a run: status (running or done), verdict, best_variant_id and the new events (variants packed,
    check results, verdicts, notes). Repeat with since_seq = last_seq until status is done."""
    return await _do("get_run", {"run_id": run_id, "since_seq": since_seq, "wait_s": wait_s}, extra_s=wait_s,
                     reason=reason)


@mcp.tool(annotations=READ)
async def get_variant(run_id: RunId, variant_id: VariantId, reason: Reason = None) -> C.GetVariantOut:
    """Use to see one variant's geometry before proposing poses: placements (orient, position_mm, world box), pairs,
    checks and failures, plus each part's size, box and role, and the envelope (mm, origin at its centre)."""
    return await _do("get_variant", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def get_steps(
    run_id: RunId, variant_id: VariantId,
    detail: Annotated[Literal["summary", "frames", "improvements"], Field(
        description="summary (default): the order the parts went in, each with its name and one plain sentence on "
                    "why it sits there, the rule, the centre-of-mass shift and the search in brief. frames: a page of "
                    "full placement frames (pose, what it touches, bracket). improvements: a page of the search's "
                    "better layouts, every pose.")] = "summary",
    start: Annotated[int | None, Field(ge=1, description="frames / improvements only: the first on the page, "
                                                         "1-based (default 1).")] = None,
    count: Annotated[int | None, Field(ge=1, le=C.STEPS_PAGE_MAX, description="frames / improvements only: how "
                                                                               "many; a page holds at most 5 frames "
                                                                               "or 2 improvements (the default).")
                     ] = None,
    reason: Reason = None,
) -> C.GetStepsViewOut:
    """Use to explain how a packed variant's parts were packed: by default the placement order, one plain sentence
    per part, and the search in brief, small enough to read at once. Pages of the full recorded frames or search
    improvements on request."""
    return await _do("get_steps", {"run_id": run_id, "variant_id": variant_id, "detail": detail, "start": start,
                                   "count": count}, reason=reason)


@mcp.tool(annotations=WRITE_ONCE)
async def get_outputs(
    run_id: RunId, variant_id: VariantId,
    kind: Annotated[Literal["bom"], Field(description="Output kind; bom (bill of materials) in 3b.")] = "bom",
    reason: Reason = None,
) -> C.GetOutputsOut:
    """Use when a variant is the answer: its bill of materials (catalog id, qty, unit and line mass in kg, vendor,
    source URL, role), written to the run folder as bom.json."""
    return await _do("get_outputs", {"run_id": run_id, "variant_id": variant_id, "kind": kind}, reason=reason)


# Writes one index.html outside the run folder; the same run files give the same page, and it never overwrites a
# file it did not make.
BUILD_LOG = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)


@mcp.tool(annotations=BUILD_LOG)
async def generate_build_log(
    run_id: Annotated[str, Field(min_length=1, description="Run id from start_run, or a run folder path relative to "
                                                           "the repo root, e.g. v4/fixtures/run-sample.")],
    out_dir: Annotated[str | None, Field(description="Folder for index.html, under <V4 data>/buildlogs/ or v4/out/. "
                                                     "Default <V4 data>/buildlogs/<run_id>/.")] = None,
    reason: Reason = None,
) -> C.GenerateBuildLogOut:
    """Use when a run is done and someone wants its story: writes one static index.html (brief, parts and sources,
    every packing attempt with its failures and fixes, the verdict, BOM, open items) and returns its path."""
    return await _do("generate_build_log", {"run_id": run_id, "out_dir": out_dir}, reason=reason)


@mcp.tool(annotations=WRITE)
async def generate_part(
    kind: Annotated[Literal["bracket", "adapter_plate", "panel_standoff"], Field(
        description="What the part is for: bracket, adapter_plate or panel_standoff.")],
    script: Annotated[str, Field(min_length=1, max_length=100_000, description=(
        "build123d script that assigns `result` (a Part or Solid), in mm. Imports: build123d, math, typing only; "
        "no open/exec/eval/getattr, no dunders, no import_*/export_* (the runner exports). Parameterize, sketch in "
        "2D then extrude, fillet last."))],
    material: Annotated[str, Field(description="pla, petg, abs, pa12, alsi10mg, ti6al4v (printed) or al6061, "
                                               "al7075, ss316l (machined); sets density and the print check.")] = "pla",
    run_id: Annotated[str | None, Field(description="Optional run to note the part in.")] = None,
    name: Annotated[str | None, Field(max_length=120, description="What to call the part.")] = None,
    timeout_s: Annotated[float, Field(gt=0, le=300, description="Wall-clock limit for the sandboxed run, s.")] = 60.0,
    memory_mb: Annotated[int, Field(ge=512, le=8192, description="Memory limit for the sandboxed run, MB.")] = 2048,
    min_wall_mm: Annotated[float, Field(ge=0, description="Smallest allowed wall thickness, mm.")] = 1.0,
    envelope_mm: Annotated[list[float] | None, Field(min_length=3, max_length=3, description=(
        "Largest allowed size [x, y, z], mm, any axis-aligned orientation."))] = None,
    print_volume_mm: Annotated[list[float], Field(min_length=3, max_length=3, description=(
        "Printer build volume [x, y, z], mm (additive materials only)."))] = [250.0, 210.0, 210.0],  # noqa: B006
    additive: Annotated[bool | None, Field(description="Printed? Default: the material's usual process.")] = None,
    reason: Reason = None,
) -> C.GeneratePartOut:
    """Use to make a custom bracket, adapter plate or standoff: runs your build123d script sandboxed and returns
    part_id, valid, each check, failures with hints, files and, if valid, a brief user part (stl_path, mass_g)."""
    return await _do("generate_part", {"kind": kind, "script": script, "material": material, "run_id": run_id,
                                       "name": name, "timeout_s": timeout_s, "memory_mb": memory_mb,
                                       "min_wall_mm": min_wall_mm, "envelope_mm": envelope_mm,
                                       "print_volume_mm": print_volume_mm, "additive": additive}, extra_s=timeout_s,
                     reason=reason)


@mcp.tool(annotations=READ)
async def list_catalog(
    category: Annotated[str | None, Field(max_length=40, description="Only this catalog category, e.g. camera, "
                                                                     "radio, battery, structure.")] = None,
    query: Annotated[str | None, Field(max_length=100, description="Words that must all appear (any case) in the "
                                                                   "catalog id, name, vendor or category.")] = None,
    reason: Reason = None,
) -> C.ListCatalogOut:
    """Use to find catalog ids for a brief's required_parts: each part's category, the jobs (subsystems) it can do,
    role (packed, external, frame), mass_kg, dims_mm and whether V4 can pack it. Published values only."""
    return await _do("list_catalog", {"category": category, "query": query}, reason=reason)


@mcp.tool(annotations=READ)
async def recommend_packers(
    brief: Annotated[dict[str, Any] | str | None, Field(description=(
        "The brief, before start_run: a t2s-brief/1 object, its JSON text or a file path. Give this or run_id."))
                     ] = None,
    run_id: Annotated[str | None, Field(description="A finished run, to decide whether another packer, more tries or "
                                                    "another size might help. Give this or brief.")] = None,
    goal: Annotated[C.Goal | None, Field(description=(
        "Only when the user said it. quick: the usual search. thorough: the best packers for this kind of problem "
        "with a longer search. compare: every packer that runs here."))] = None,
    asked_already: Annotated[bool, Field(description="True when you already asked the user a packing question in "
                                                     "this session; then ask stays null.")] = False,
    reason: Reason = None,
) -> C.RecommendPackersOut:
    """Use before start_run when the user has not named packers, and after a run with no certified layout: the
    packers to run (plan), a plain reason sentence, the evidence with its sources, and ask, null or one question."""
    return await _do("recommend_packers", {"brief": brief, "run_id": run_id, "goal": goal,
                                           "asked_already": asked_already or None}, reason=reason)


@mcp.tool(annotations=READ)
async def list_packers(
    run_id: Annotated[str | None, Field(description="Also say how each packer did in this run.")] = None,
    packer: Annotated[C.CatalogPacker | None, Field(description="One packer's id (e.g. V9) for its full evidence; "
                                                                "without it, one line per packer.")] = None,
    detail: Annotated[Literal["summary"], Field(description="summary: one line per packer, small enough to read at "
                                                            "once. The whole catalog is REST's and the CLI's.")
                      ] = "summary",
    reason: Reason = None,
) -> C.ListPackersSummaryOut:
    """Use before choosing packers or to explain how a layout was found: one line per packer (plain name, what it
    does, whether it runs here, benchmark mean rank with spread), why the Builder and Search are the default
    (inferred), the sources. `packer` gives one in full."""
    return await _do("list_packers", {"run_id": run_id, "packer": packer, "detail": detail}, reason=reason)


@mcp.tool(annotations=READ)
async def get_pipeline(
    run_id: RunId,
    variant_id: Annotated[str | None, Field(description="The layout to verify; the run's best when left out.")] = None,
    detail: Annotated[Literal["summary"], Field(description="summary: each stage's status and sentence, and only "
                                                            "the items that fail or have no data. The full record "
                                                            "is REST's and the CLI's.")] = "summary",
    reason: Reason = None,
) -> C.GetPipelineOut:
    """Use after a run to say where the design stands: six stages from prompt to build package, each given, pass,
    fail, unproven (no published data) or not_checked, with the failing items, their fixes and where a failure
    sends the design back."""
    return await _do("get_pipeline", {"run_id": run_id, "variant_id": variant_id, "detail": detail}, reason=reason)


@mcp.tool(annotations=READ)
async def check_design(
    brief: BriefArg,
    detail: Annotated[Literal["summary"], Field(description="summary: each stage's status and sentence, and only "
                                                            "the items that fail or have no data.")] = "summary",
    reason: Reason = None,
) -> C.GetPipelineOut:
    """Use before start_run, in the team's order: the same six stages for a brief's parts with nothing packed yet.
    Subsystem, power, link, thermal and orbit checks run now; the layout and its fit checks wait for a run."""
    return await _do("check_design", {"brief": brief, "detail": detail}, reason=reason)



@mcp.tool(annotations=WRITE_ONCE)
async def check_structure(
    run_id: RunId,
    variant_id: Annotated[str | None, Field(description="The layout; the run's best when left out.")] = None,
    environment: Annotated[C.LaunchEnvironment, Field(description="Launch levels: gevs (NASA GSFC-STD-7000B, the "
                                                                  "default while no launch is chosen), spacex, "
                                                                  "nanoracks.")] = "gevs",
    wait_s: Annotated[float, Field(ge=0.0, le=300.0, description="Wait up to this long for the result (about a "
                                                                 "minute for a 6U layout).")] = 120.0,
    rerun: Annotated[bool, Field(description="Run again even if this layout has a result.")] = False,
    reason: Reason = None,
) -> C.CheckStructureOut:
    """Use after packing: V3's finite-element checks of the layout (first natural frequency, frame, mount and screw
    margins under launch loads, any bracket it needs). Starts the check or returns its result; call again while
    running. `checked_by` names the method and software."""
    return await _do("check_structure", {"run_id": run_id, "variant_id": variant_id, "environment": environment,
                                         "wait_s": wait_s, "rerun": rerun}, reason=reason)



@mcp.tool(annotations=WRITE_ONCE)
async def attribute_constraints(
    run_id: RunId,
    wait_s: Annotated[float, Field(ge=0.0, le=600.0, description="Wait up to this long for the result (a few "
                                                                 "minutes).")] = 0.0,
    rerun: Annotated[bool, Field(description="Measure again even if the run has a result.")] = False,
    reason: Reason = None,
) -> C.AttributeConstraintsOut:
    """Use to say what limits a run's layouts: re-runs the search with each family of layout rules relaxed in turn
    (same seed and budget) and says which rule costs the most length, against the noise between two seeds."""
    return await _do("attribute_constraints", {"run_id": run_id, "wait_s": wait_s, "rerun": rerun}, reason=reason)



@mcp.tool(annotations=WRITE_ONCE)
async def export_package(
    run_id: RunId,
    variant_id: Annotated[str | None, Field(description="The layout; the run's best when left out.")] = None,
    reason: Reason = None,
) -> C.ExportPackageOut:
    """Use for the build package: one ZIP for Autodesk Fusion with the placed meshes, transforms, the app's results,
    the fit proof and a draft import script. Prepared only: nothing is run in Fusion; say so."""
    return await _do("export_package", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def read_sentence(
    sentence: Annotated[str, Field(min_length=3, max_length=2000, description="What the satellite should do, in "
                                                                              "plain words.")],
    size_u: Annotated[float | None, Field(description="The CubeSat size in U; read from the sentence when left "
                                                      "out.")] = None,
    reason: Reason = None,
) -> C.ReadSentenceOut:
    """Use first, on a mission sentence: fixed code reads it, picks real catalog parts, swaps parts a check rules
    out and returns a brief for start_run, with what it read, what it could not use and the checks that fail."""
    return await _do("read_sentence", {"sentence": sentence, "size_u": size_u}, reason=reason)


@mcp.tool(annotations=WRITE_ONCE)
async def route_harness(
    run_id: RunId,
    variant_id: Annotated[str | None, Field(description="The layout; the run's best when left out.")] = None,
    reason: Reason = None,
) -> C.RouteHarnessOut:
    """Use after packing: routes a cable for each power and data link (from the parts' published voltages and
    interfaces) through the frame's free space and harness channel. Gives each route, its length and the busiest
    point of the channel. Fast."""
    return await _do("route_harness", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


TOOLS = tuple(service.FUNCTIONS)



# ---------------------------------------------------------------- V6's checks and design flow (one tool each)
OptVariant = Annotated[str | None, Field(description="The layout; the run's best when left out.")]


@mcp.tool(annotations=READ)
async def check_power(run_id: RunId, variant_id: OptVariant = None, reason: Reason = None) -> C.DisciplineCheckOut:
    """Use to check a run's power: the energy budget and margin, every load on at once, and the budget with parts
    that publish no power added back. Each item has its equation, inputs and source; 'V6 estimate' items are first
    estimates."""
    return await _do("check_power", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def check_battery(run_id: RunId, variant_id: OptVariant = None, reason: Reason = None) -> C.DisciplineCheckOut:
    """Use to check a run's battery: depth of discharge per eclipse against the cell maker's maximum, the charge
    cycles the mission needs, and the charge through four orbits on the worst day, each with its inputs."""
    return await _do("check_battery", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def check_thermal(run_id: RunId, variant_id: OptVariant = None, reason: Reason = None) -> C.DisciplineCheckOut:
    """Use to check a run's temperatures: the Builder's orbit-average balance and V6's cold and hot cases against
    each part's published operating range, each with its inputs. Not for a custom box."""
    return await _do("check_thermal", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def check_orbit_life(run_id: RunId, variant_id: OptVariant = None,
                           reason: Reason = None) -> C.DisciplineCheckOut:
    """Use to check how long the orbit lasts: the Builder's lifetime against the mission, and V6's orbit life for
    a quiet, moderate and active Sun (ECSS-E-ST-10-04C densities), each with its inputs."""
    return await _do("check_orbit_life", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def check_radiation(run_id: RunId, variant_id: OptVariant = None,
                          reason: Reason = None) -> C.DisciplineCheckOut:
    """Use to check radiation: the mission's total dose behind the frame's walls (AE8/AP8, ESP, SHIELDOSE-2) and
    each part's published rating against twice it. The first call on a run takes up to a minute."""
    return await _do("check_radiation", {"run_id": run_id, "variant_id": variant_id}, reason=reason)


@mcp.tool(annotations=READ)
async def what_would_work(run_id: RunId, reason: Reason = None) -> C.WhatWouldWorkOut:
    """Use when a run's energy margin is short or parts were left out: V6 reruns the Builder on the mission sentence
    to find what would work (a bigger size, the payload on less of each orbit). Nothing changes; offer the options
    and ask first."""
    return await _do("what_would_work", {"run_id": run_id}, reason=reason)


@mcp.tool(annotations=WRITE)
async def start_design(
    sentence: Annotated[str, Field(min_length=3, max_length=600, description="What the satellite (or box) should do, "
                                                                             "in plain words.")],
    size_u: Annotated[float | None, Field(description="The CubeSat size in U; read from the sentence when left "
                                                      "out.")] = None,
    launch: Annotated[C.LaunchEnvironment | None, Field(description="Launch levels for the structure check; read "
                                                                    "from the sentence when left out, else gevs.")] = None,
    structure: Annotated[bool, Field(description="Run the structure check (adds 1 to 4 minutes).")] = True,
    parts: Annotated[list[dict[str, Any]] | None, Field(max_length=60, description=(
        "Your own part list, when you are the designer: [{catalog_id, qty, slot}] as a brief's required_parts (start "
        "from the brief read_sentence gives). The flow then checks, packs and draws these parts and swaps "
        "none."))] = None,
    reason: Reason = None,
) -> C.DesignOut:
    """Use to run V6's whole flow on a mission sentence in the background: parts, packing, the structure check and
    the build package. 5 to 10 minutes for a satellite, one design at a time. Follow it with get_design. With parts,
    the flow runs on the part list you chose instead of picking its own."""
    return await _do("start_design", {"sentence": sentence, "size_u": size_u, "launch": launch,
                                      "structure": structure, "parts": parts}, reason=reason)


@mcp.tool(annotations=READ)
async def get_design(
    design_id: Annotated[str, Field(min_length=1, description="The id start_design returned.")],
    wait_s: Annotated[float, Field(ge=0.0, le=30.0, description="Wait up to this long for it to finish.")] = 0.0,
    reason: Reason = None,
) -> C.DesignOut:
    """Use to follow a start_design run: its steps so far, and when done its run_id, size, whether the best layout
    is certified, the structure check and the next calls. Call again with wait_s up to 30 until status is done."""
    return await _do("get_design", {"design_id": design_id, "wait_s": wait_s}, reason=reason,
                     extra_s=wait_s)


def _make_strict() -> None:
    """Refuse unknown argument names (the SDK's argument models ignore them) and say so in each input schema."""
    for name in TOOLS:
        tool = mcp._tool_manager.get_tool(name)
        base = tool.fn_metadata.arg_model
        strict = type(base.__name__, (base,), {"model_config": ConfigDict(extra="forbid",
                                                                          arbitrary_types_allowed=True),
                                               "__module__": base.__module__})
        tool.fn_metadata.arg_model = strict
        tool.parameters = strict.model_json_schema(by_alias=True)


_make_strict()

# Interface experiments (docs/agent/evidence/phase3/tool-design/) compare structured and plain failure feedback with
# the same model. T2S_V4_MCP_FEEDBACK=structured|plain fixes the mode for every start_run of this server and takes the
# `feedback` parameter out of start_run's schema, so the model cannot pick the other mode.
FIXED_FEEDBACK: str | None = None


def fix_feedback(mode: str | None) -> None:
    """Fix (or with None, free again) the feedback mode of start_run, as T2S_V4_MCP_FEEDBACK does at start."""
    global FIXED_FEEDBACK
    if mode not in (None, "structured", "plain"):
        raise ValueError(f"T2S_V4_MCP_FEEDBACK must be structured or plain, not {mode!r}.")
    FIXED_FEEDBACK = mode
    tool = mcp._tool_manager.get_tool("start_run")
    schema = tool.fn_metadata.arg_model.model_json_schema(by_alias=True)
    if mode is not None:
        schema["properties"].pop("feedback", None)
    tool.parameters = schema


if os.environ.get("T2S_V4_MCP_FEEDBACK"):
    fix_feedback(os.environ["T2S_V4_MCP_FEEDBACK"])


# ============================================================================================ resources
def _json(obj: Any) -> str:
    return json.dumps(obj, indent=1)


@mcp.resource("t2s-v4://brief-schema", name="brief-schema", title="Brief schema (t2s-brief/1)",
              mime_type="application/schema+json",
              description="JSON Schema of a mission brief, as validate_brief and start_run take it.")
def brief_schema() -> str:
    return (paths.REPO / "benchmarks" / "schema" / "brief.schema.json").read_text(encoding="utf-8")


def catalog_rows() -> list[dict]:
    from t2s.builder import catalog as K
    rows = []
    for c in K.components():
        dims = K.dims_mm(c)
        rows.append({"catalog_id": c["id"], "category": c["category"], "name": f"{c['manufacturer']} {c['product']}",
                     "mass_kg": K.mass_kg(c), "dims_mm": list(dims) if dims else None,
                     "cad": (c.get("cad") or {}).get("available", "unknown"),
                     "v4_can_pack": c["category"] == "structure" or dims is not None})
    return rows


@mcp.resource("t2s-v4://catalog", name="catalog", title="Builder catalog (compact)", mime_type="application/json",
              description="Every Builder catalog part: catalog_id, category, name, mass_kg, dims_mm, CAD "
                          "availability and whether V4 can pack it. Published values only; null means not published.")
def catalog() -> str:
    return _json({"source": "V3 Builder catalog (backend/src/t2s/builder/catalog/data), compiled 2026-10-25 from "
                            "makers' pages and datasheets", "parts": catalog_rows()})


@mcp.resource("t2s-v4://catalog/{catalog_id}", name="catalog-part", title="One catalog part in full",
              mime_type="application/json",
              description="One Builder catalog entry with every published value and its source.")
def catalog_part(catalog_id: str) -> str:
    from t2s.builder import catalog as K
    c = K.by_id(catalog_id)
    if c is None:
        raise ValueError(f"{catalog_id} is not in the Builder catalog; see t2s-v4://catalog.")
    return _json({k: v for k, v in c.items() if not k.startswith("_")})


def check_rules() -> dict:
    from .service.core import CUSTOM_RULE_TEXT, RULE_TEXT
    return {
        "certified": "Certified means every hard check passed. certify_layout builds the benchmark runner's Outcome "
                     "and reads `certified` from benchmarks.runner.score(); nothing else can mark a layout certified.",
        "checks_for_a_brief": "M = the brief's required checks (layout_validated, form_factor, container for a brief "
                              "with a custom container, required_parts, required_subsystems, and max_mass_kg, "
                              "com_offset_max_mm, min_clearance_mm when the brief sets them) + "
                              "engineering_violations + all_parts_placed.",
        "checks": [{"check": n, "rule": RULE_TEXT[n]} for n in C.CHECK_NAMES],
        "does_not_apply": "A check with `applies: false` measured nothing for that layout (engineering_violations in "
                          "a custom container whose brief gives no centre-of-mass box, min_clearance_mm with fewer "
                          "than two packed parts placed). Report it as not applicable, never as a pass. It is left "
                          "out of checks_passed and checks_total and cannot block the gate.",
        "custom_container": {
            "applies": "A brief with container (form factor 'custom'): a plain rectangular box, not a CubeSat frame.",
            "checks": [{"check": n, "rule": CUSTOM_RULE_TEXT[n]} for n in CUSTOM_RULE_TEXT],
            "not_applicable": "V3's Stage 2 frame model (corner rails, 2 mm walls, end plates, harness channel, "
                              "PC/104 stack), bracket mounting and the CDS centre-of-mass box. The run lists them in "
                              "not_checked_yet; such a layout is never a CubeSat certification."},
        "failure_payload": {"fields": ["check", "parts", "measured", "limit", "unit", "level", "hint"],
                            "hint": "{axis, mm} for clearance, containment and centre of mass; {direction} for an "
                                    "overlap (level OVERLAP). The last part in `parts` moves along the hint.",
                            "plain_feedback": "With feedback=plain a failure is only {check, sentence}."},
        "clearance": "A clearance reads 'at least X mm' unless the pair was settled at level G4 (G0-G3 give a "
                     "certified lower bound).",
        "mass_scope": "max_mass_kg counts packed parts, external hardware and the frame at catalog masses.",
        "com_scope": "com_offset_max_mm uses the centre of mass of the packed parts (frame and external hardware "
                     "excluded).",
        "not_checked_yet": list(C.NOT_CHECKED_YET_BASE),
        "labels": list(C.HONESTY_LABELS),
    }


@mcp.resource("t2s-v4://checks", name="checks", title="Check rules", mime_type="application/json",
              description="The checks V4 runs, what each requires, the failure payload, and what certified means.")
def checks() -> str:
    return _json(check_rules())


def form_factor_rows() -> list[dict]:
    from t2s.core.formfactor import FORM_FACTORS
    out = []
    for ff, d in FORM_FACTORS.items():
        env = [float(v) for v in d["envelope_mm"]]
        out.append({"form_factor": ff, "envelope_mm": env, "lo_mm": [-v / 2 for v in env],
                    "hi_mm": [v / 2 for v in env], "com_box_mm": [float(v) for v in d["com_box_mm"]],
                    "mass_note_kg": d["mass_note_kg"], "drawing": d["drawing"], "v4_packs": True})
    return out


@mcp.resource("t2s-v4://form-factors", name="form-factors", title="Form factors", mime_type="application/json",
              description="CubeSat sizes V4 packs (3U, 6U, 12U): envelope, coordinate range, centre-of-mass box "
                          "and clearances, from CDS Rev 14.1. 1U to 2U are not packed. Also how a custom container "
                          "(any rectangular box, form factor 'custom') is given and checked.")
def form_factors() -> str:
    return _json({"source": "CDS Rev 14.1 (CP-CDS-R14.1), as t2s.core.formfactor",
                  "frame": "Origin at the envelope centre, millimetres. A pose rotates the part about its file origin "
                           "(orient 0-23 into t2s.core.rotations.ROTATIONS), then translates it by position_mm.",
                  "part_clearance_mm": 2.2, "wall_clearance_mm": 1.2,
                  "not_packed": ["1U", "1.5U", "2U"], "form_factors": form_factor_rows(),
                  "custom": {"form_factor": "custom", "how": "Give the brief a container {inner_mm: [x, y, z], "
                                                            "wall_mm?, name?, com_box_mm?} with form_factor 'choose'.",
                             "inner_mm_range": [10.0, 20000.0], "wall_mm_range": [0.0, 1000.0],
                             "frame": "Origin at the container centre; the inside spans -inner_mm/2 to +inner_mm/2. "
                                      "Parts pack from the -z face.",
                             "part_clearance_mm": "2.2, or the brief's larger min_clearance_mm",
                             "wall_clearance_mm": 1.2, "cubesat_frame": False,
                             "com_box_mm": "The brief's container.com_box_mm when given; no CDS box."}})


@mcp.resource("t2s-v4://packers", name="packers", title="Packers and their benchmark evidence",
              mime_type="application/json",
              description="Every packer in brief: plain name, what it does, whether it runs here, its benchmark mean "
                          "rank with the spread, and why the Builder and the Search are the default (inferred). The "
                          "list_packers tool with `packer` gives one packer's full evidence.")
def packers_resource() -> str:
    return _json(service.call("list_packers", {"detail": "summary"}))


# ============================================================================================ prompt
@mcp.prompt(name="design_from_brief", title="Design from a brief",
            description="Take a brief to a certified layout (or an honest 'No certified layout') with the t2s-v4 "
                        "tools.")
def design_from_brief(brief: str) -> str:
    return f"""Design a CubeSat layout from this mission brief with the t2s-v4 tools: {brief}

1. validate_brief. If it has errors, list them with their paths and stop. If it has an unsupported_reason, say it
   and stop.
2. recommend_packers with the brief. If it has an `ask`, ask the user that one question and follow the chosen
   option; otherwise start_run with its plan (packers, budget_evals, wall_limit_s) and its reason. Then call get_run
   with since_seq set to the last_seq you saw and wait_s 30, again and again, until status is done.
3. compare_variants. Report the verdict as the run gives it: "Certified" (all M checks pass) or "No certified
   layout" with its reason, and for each variant "N of M checks pass" (never rounded up).
4. If certified: get_outputs (bom) for best_variant_id and give the BOM with total mass.
5. If not: certify_layout on the top-ranked variant, then explain_check on each failed check. Say which check
   failed and why before changing anything. Try one fix at a time, either generate_variants (recommend_packers with
   the run_id says whether more packing can help and which packers; give its reason) or propose_layout (other catalog parts, or poses moved along the hints), then certify_layout on the new
   variant. Stop after three attempts, or when a check fails in every variant whatever the layout (then no layout of
   these parts can pass it, which is the answer).

Units and labels stay as the tools give them. Say "Conceptual design only, not flight-qualified" with the result,
and list what is "Not checked yet"."""


@mcp.prompt(name="design_as_the_designer", title="Design from a sentence, as the designer",
            description="You choose the parts; the tools check them (v6/docs/DESIGNER.md).")
def design_as_the_designer(sentence: str) -> str:
    return f"""Design a satellite for this mission as its designer: {sentence}

You choose. The tools check. The certifier and the checks decide what passes.

1. read_sentence. Say what was read and what was assumed. Its brief is a first part list: the lightest parts that
   meet each need. Treat it as a draft.
2. Go seat by seat: systems, payload, attitude, communications, computer, power, thermal, orbit, configuration,
   structure, mass. For each, ask whether the draft's part is what a team would fly (list_catalog shows the others).
   Prefer PC/104 boards, which go in the card stack; one integrated attitude unit for arcminute pointing; a second
   radio only when the data volume needs it. Change one thing at a time and write the reason down.
3. start_run with your brief, then check_power, check_battery, check_thermal, check_orbit_life, check_radiation and
   route_harness. Keep a change only if its own check improves and no other check gets worse.
4. start_design with the sentence and your parts for the structure check, the build package and the saved design.
5. Report what is certified, what fails, what has no data and what is not checked yet. No data is not a pass. Say
   "Conceptual design only, not flight-qualified".

Stop after three rounds without progress and report what blocks it."""


def _stop(signum, frame) -> None:
    raise SystemExit(128 + signum)


def main() -> None:
    # A client ends a stdio server with SIGTERM (or SIGHUP when its terminal goes); exit through `finally` so the
    # pool's workers are stopped now. Workers also end on their own when this process is gone (worker.init).
    import signal
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _stop)
    http = _hosted.http_options(sys.argv[1:])
    try:
        if http is None:
            mcp.run("stdio")
        else:
            os.environ["T2S_V4_HOSTED"] = "1"
            mcp.run("streamable-http", **http)
    finally:
        pool.shutdown(kill=True)


if __name__ == "__main__":
    main()
