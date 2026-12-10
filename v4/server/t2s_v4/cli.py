"""t2s4: V4 from the terminal. Every command is one service operation (or, for `run`, a composite of them), so the
CLI, MCP and REST give the same answers. Add --json for the raw output.

    t2s4 validate <brief>
    t2s4 run <brief> [--budget N] [--wall-limit S] [--feedback structured|plain]
             [--container 600x400x300 [--container-wall-mm 10] [--container-name "Lab case"]]
    t2s4 get-run <run_id> [--since N] [--wait S]
    t2s4 compare <run_id>
    t2s4 certify <run_id> <variant_id>
    t2s4 explain <run_id> <variant_id> <check>
    t2s4 bom <run_id> <variant_id>
    t2s4 variant <run_id> <variant_id>              (read-only: placements, parts and envelope)
    t2s4 steps <run_id> <variant_id> [--detail summary|frames|improvements|full] [--start N] [--count N]
                                                    (read-only: recorded placement order and search improvements)
    t2s4 generate <run_id> --form-factor 6U [--seeds 3] [--packers V1,V4] [--budget N]   (custom for a container run)
    t2s4 propose <run_id> --parts '[{"part_id": "...", "qty": 1}]' [--poses '[...]']
    t2s4 packers [--run ID]                         (read-only: the packers and their benchmark evidence)
    t2s4 packers recommend <brief> | --run ID [--goal quick|thorough|compare] [--asked-already]
                                                    (read-only: which packers to run and why, at most one question)
    t2s4 buildlog <run_id or run folder> [--out DIR]          (Phase 4: one static index.html telling the run)
    t2s4 part generate --kind bracket --script my_part.py [--material pla] [--min-wall-mm 1] [--envelope-mm X Y Z]

`run --container XxYxZ` packs the brief's parts into a custom container (a plain box, inside size in mm, 10 mm to
20 m a side) instead of its CubeSat size: the CLI sets the brief's `container` and form_factor "choose" before
validating, so REST and MCP callers do the same by sending a brief with a container.

Every command takes --reason "one short sentence": why you are making the call, shown in the activity feed the V4
app's live screen follows (every CLI call is logged there as "cli"). It goes with every operation and never changes a result.

`run` = validate_brief, start_run, get_run until the run is done, compare_variants. Exit status: 0 when the command
answered (a run that ends "No certified layout" still exits 0: that is its answer), 1 for an error payload, 2 for an
invalid brief, 3 for a brief V4 cannot run yet.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import contract as C
from . import names
from . import paths

LABELS = "Conceptual design only, not flight-qualified."
REASON: str | None = None          # --reason, for every operation (activity.REASON_OPS)
_REASON_SENT: set[str] = set()


def _call(name: str, args: dict) -> dict:
    from . import activity, service
    # the command's --reason goes with each operation it calls once (a run's repeated get_run polls carry it once)
    reason = REASON if name in activity.REASON_OPS and name not in _REASON_SENT else None
    if reason:
        _REASON_SENT.add(name)
    return service.call(name, args, via="cli", reason=reason)


def _print_json(obj) -> None:
    print(json.dumps(obj, indent=1))


def _err(out: dict) -> bool:
    if "error" in out:
        e = out["error"]
        print(f"t2s4: {e['message']}" + (f" Valid values are {', '.join(e['valid_values'])}." if e.get(
            "valid_values") else ""), file=sys.stderr)
        return True
    return False


def _verdict_line(verdict: str, best: str | None, rows: list[dict], container: dict | None = None) -> str:
    """The run's headline. For a custom container it says, in the headline itself, that the result holds for that box
    only and is not a CubeSat certification."""
    n = sum(r["certified"] for r in rows)
    if verdict == "certified":
        r = next(r for r in rows if r["variant_id"] == best)
        if container is not None:
            size = " x ".join(f"{v:g}" for v in container["inner_mm"])
            name = f"{container['name']}, " if container.get("name") else ""
            return (f"Certified for this container only ({name}{size} mm inside), not as a CubeSat. {best} passes all "
                    f"{r['checks_total']} checks that apply ({n} of {len(rows)} variants certified).")
        return f"Certified. {best} passes all {r['checks_total']} checks ({n} of {len(rows)} variants certified)."
    if verdict == "no_certified_layout":
        return f"No certified layout. None of the {len(rows)} variants passes every check."
    return "Not checked yet."


def _checks_text(passed: int, total: int, status: str) -> str:
    """'N of M checks pass', or for a variant that never had a layout, why no check ran (never '0 of 0')."""
    if total == 0:
        if status in ("timed_out", "failed"):
            return f"{status.replace('_', ' ')} before it had a layout, so no check ran"
        return "no checks yet"
    return f"{passed} of {total} checks pass"


def _idealized_line(ids: list[str]) -> str | None:
    if not ids:
        return None
    return ("IDEALIZED boxes of catalog size (simplified shape) stand in for " + ", ".join(ids)
            + ", so their clearances are proved for the box, not the real shape.")


def _rows_text(rows: list[dict], run_id: str | None = None) -> list[str]:
    out = []
    run_peers = names.run_peers(run_id)
    for r in rows:
        mark = "Certified" if r["certified"] else ("Not certified" if r["status"] == "done" else
                                                   r["status"].replace("_", " ").capitalize())
        pk = lambda x: (x.get("packer"), x.get("seed")) if x.get("packer") else (names.parse_id(x["variant_id"]) or (None, None))  # noqa: E731
        peers = run_peers or [{"packer": pk(r2)[0], "seed": pk(r2)[1], "variant_id": r2["variant_id"]} for r2 in rows]
        p, sd = pk(r)
        name = names.layout_name(p, sd, r["variant_id"], peers) if p or names._PROPOSAL.match(r["variant_id"]) else r["variant_id"]
        bits = [f"{r['variant_id']:<8} {name:<28} {mark:<14} {_checks_text(r['checks_passed'], r['checks_total'], r['status'])}"]
        if r.get("fill_pct") is not None:
            bits.append(f"fill {r['fill_pct']:g}%")
        if r.get("mass_kg") is not None:
            bits.append(f"{r['mass_kg']:.3f} kg")
        if r.get("com_offset_mm") is not None:
            bits.append(f"CoM {r['com_offset_mm']:g} mm off centre")
        if r.get("min_clearance_mm") is not None:
            word = "exactly" if r.get("min_clearance_exact") else "at least"
            bits.append(f"smallest gap {word} {r['min_clearance_mm']:g} mm")
        out.append("  " + ", ".join(bits))
    boxes = sorted({p for r in rows for p in r.get("idealized_parts") or []})
    if _idealized_line(boxes):
        out.append("  " + _idealized_line(boxes))
    return out


def cmd_validate(a) -> int:
    out = _call("validate_brief", {"brief": a.brief})
    if a.json:
        _print_json(out)
    elif not _err(out):
        if not out["ok"]:
            print("The brief has errors.")
            for e in out["errors"]:
                print(f"  {e['path']} {e['message']}")
        elif out.get("unsupported_reason"):
            print(f"The brief is valid, but V4 cannot run it yet. {out['unsupported_reason']}")
        else:
            print(f"The brief is valid (sha256 {out['brief_sha256'][:12]}). A run packs it into "
                  f"{out.get('packs_in') or 'its size'}.")
    if "error" in out:
        return 1
    return 0 if out["ok"] and not out.get("unsupported_reason") else (2 if not out["ok"] else 3)


def parse_container(text: str) -> list[float]:
    """'600x400x300' (also X, the multiplication sign or commas) -> [600.0, 400.0, 300.0]. Range checks are the
    brief's (t2s-brief/1), so the CLI never disagrees with validate_brief."""
    import math
    import re
    bits = [b for b in re.split(r"[xX×,\s]+", text.strip()) if b]
    try:
        vals = [float(b) for b in bits]
    except ValueError:
        vals = []
    if len(vals) != 3 or not all(math.isfinite(v) for v in vals):
        raise ValueError(f"--container takes three inside sizes in mm, like 600x400x300, not {text!r}")
    return vals


def with_container(brief: str, a) -> dict | None:
    """The brief as a dict with `container` set from --container (form_factor 'choose'), or None when the brief
    itself cannot be read (validate_brief then says why)."""
    from . import briefs
    _, _, raw, _ = briefs.load(brief)
    if raw is None:
        return None
    raw = dict(raw)
    c = {"inner_mm": parse_container(a.container)}
    if a.container_wall_mm is not None:
        c["wall_mm"] = a.container_wall_mm
    if a.container_name:
        c["name"] = a.container_name
    raw["container"] = c
    raw["form_factor"] = "choose"
    return raw


def cmd_run(a) -> int:
    t0 = time.monotonic()
    if getattr(a, "container", None):
        try:
            custom = with_container(a.brief, a)
        except ValueError as exc:
            print(f"t2s4: {exc}", file=sys.stderr)
            return 2
        if custom is not None:
            a.brief = custom
    elif getattr(a, "container_wall_mm", None) is not None or getattr(a, "container_name", None):
        print("t2s4: --container-wall-mm and --container-name go with --container.", file=sys.stderr)
        return 2
    v = _call("validate_brief", {"brief": a.brief})
    if "error" in v or not v["ok"] or v.get("unsupported_reason"):
        if a.json:
            _print_json({"validate": v})
        else:
            cmd_validate(argparse.Namespace(brief=a.brief, json=False))
        return 1 if "error" in v else (2 if not v["ok"] else 3)
    if isinstance(a.brief, dict) and a.brief.get("container") and not a.json:     # said only once the box is valid
        print(f"Packing into a custom container {' x '.join(f'{x:g}' for x in a.brief['container']['inner_mm'])} "
              "mm inside (a plain box, not a CubeSat frame) instead of the brief's own size.")
    args = {"brief": a.brief, "budget_evals": a.budget, "wall_limit_s": a.wall_limit, "feedback": a.feedback}
    packers = [p.strip() for p in (getattr(a, "packers", None) or "").split(",") if p.strip()]
    if packers:
        args["packers"] = packers
    s = _call("start_run", args)
    if _err(s):
        if a.json:
            _print_json({"validate": v, "start_run": s})
        return 1
    rid = s["run_id"]
    if not a.json:
        print(f"Run {rid} started ({names.kinds_said(packers or ['V1', 'V4'])}, 3 tries each). {LABELS}")
        if s.get("view_url"):
            print(f"Watch it at {s['view_url']} (while the V4 app runs on this data folder).")
    seq, events = 0, []
    while True:
        g = _call("get_run", {"run_id": rid, "since_seq": seq, "wait_s": 30})
        if _err(g):
            return 1
        events += g["events"]
        if not a.json:
            for e in g["events"]:
                if e["kind"] in ("variant.packed", "certify.verdict", "note"):
                    print(f"  {names.plain_text(e['summary'], e.get('run_id'))}")
        seq = g["last_seq"]
        if g["status"] in ("done", "failed"):
            break
    cmp_ = _call("compare_variants", {"run_id": rid})
    rd = paths.runs_dir() / rid
    run = json.loads((rd / "run.json").read_text(encoding="utf-8"))
    wall = round(time.monotonic() - t0, 2)
    if a.json:
        _print_json({"validate": v, "start_run": s,
                     "get_run": {k: g[k] for k in ("run_id", "status", "verdict", "brief_rev", "best_variant_id",
                                                   "last_seq", "view_url") if k in g},
                     "verdict_reason": run.get("verdict_reason"), "compare_variants": cmp_,
                     "certified_count": sum(r["certified"] for r in cmp_["rows"]), "variants": len(cmp_["rows"]),
                     "wall_s": wall, "run_dir": str(rd), "events_path": str(rd / "events.jsonl"),
                     "events_written": seq, "labels": list(C.HONESTY_LABELS),
                     "not_checked_yet": run.get("not_checked_yet")})
        return 0
    print()
    head = _verdict_line(g["verdict"], g["best_variant_id"], cmp_["rows"], (run.get("envelope") or {}).get("container"))
    reason = run.get("verdict_reason") or ""
    if reason.startswith("None of the") and head.startswith("No certified layout. "):
        head = "No certified layout."           # the reason opens with the same sentence: say it once
    print(head)
    if reason:
        print(C.check_ids_to_labels(reason))
    print("\n".join(_rows_text(cmp_["rows"], cmp_.get("run_id"))))
    print(f"\n{LABELS} Not checked yet. " + " ".join(x.rstrip(".") + "." for x in run.get("not_checked_yet") or []))
    print(f"Run folder {rd} ({seq} events) in {wall:g} s.")
    return 0


def cmd_get_run(a) -> int:
    out = _call("get_run", {"run_id": a.run_id, "since_seq": a.since, "wait_s": a.wait})
    if a.json:
        _print_json(out)
    elif not _err(out):
        print(f"Run {out['run_id']} is {out['status']} ({out['verdict'].replace('_', ' ')}).")
        for e in out["events"]:
            print(f"  {e['seq']:>4} {names.plain_text(e['summary'], e.get('run_id'))}")
    return 1 if "error" in out else 0


def cmd_compare(a) -> int:
    out = _call("compare_variants", {"run_id": a.run_id})
    if a.json:
        _print_json(out)
    elif not _err(out):
        print("\n".join(_rows_text(out["rows"], out.get("run_id"))))
    return 1 if "error" in out else 0


def cmd_certify(a) -> int:
    out = _call("certify_layout", {"run_id": a.run_id, "variant_id": a.variant_id})
    if a.json:
        _print_json(out)
    elif not _err(out):
        word = "Certified" if out["certified"] else "Not certified"
        na = [c for c in out["checks"] if c.get("applies") is False]
        print(f"{word}. {out['checks_passed']} of {out['checks_total']} checks pass"
              + (f", and {len(na)} more {'does' if len(na) == 1 else 'do'} not apply" if na else "") + f". {LABELS}")
        for c in out["checks"]:
            mark = "n/a " if c.get("applies") is False else "pass" if c["passed"] else "FAIL"
            print(f"  {mark} {c['check']}. {c['sentence']}")
        if _idealized_line(out.get("idealized_parts") or []):
            print(_idealized_line(out["idealized_parts"]))
    return 1 if "error" in out else 0


def cmd_explain(a) -> int:
    out = _call("explain_check", {"run_id": a.run_id, "variant_id": a.variant_id, "check": a.check})
    if a.json:
        _print_json(out)
    elif not _err(out):
        word = "does not apply" if out.get("applies") is False else "passes" if out["passed"] else "fails"
        print(f"{out['check']} {word}. {out['sentence']}")
        print(out["rule"])
        print(f"The limit comes from {out['source']}.")
        if out.get("hint"):
            print(_hint_text(out))
    return 1 if "error" in out else 0


def _hint_text(out: dict) -> str:
    """The fix direction in one sentence. For the centre of mass the hint is how far the CoM of the packed parts
    must shift; moving one part of mass m_i by d shifts it by only (m_i / M) d, so it is never 'move one part'."""
    h, parts, check = out["hint"], out["parts"], out["check"]
    com = check == C.COM_OFFSET or (check == C.ENGINEERING_VIOLATIONS and len(parts) != 1 and h.get("axis"))
    if com:
        return (f"To fix it, shift the centre of mass of the packed parts {h['mm']} mm along {h['axis']} (move "
                "heavy parts that way, or light ones the other way).")
    who = parts[-1] if 0 < len(parts) <= 2 else "the packed parts together"
    return f"To fix it, move {who} " + (f"{h['mm']} mm along {h['axis']}." if h.get("axis")
                                        else f"along {h['direction']}.")


def _xyz(v: list[float]) -> str:
    return "(" + ", ".join(f"{x:g}" for x in v) + ")"


def cmd_variant(a) -> int:
    out = _call("get_variant", {"run_id": a.run_id, "variant_id": a.variant_id})
    if a.json:
        _print_json(out)
    elif not _err(out):
        v, parts, env = out["variant"], out["parts"], out["envelope"]
        mark = {"certified": "Certified", "not_certified": "Not certified", "no_certified_layout":
                "No certified layout", "not_checked_yet": "Not checked yet"}[v["verdict"]]
        how = (f"the {names.layout_name(v['packer'], v['seed'], v['variant_id'], names.run_peers(a.run_id))} (packer "
               f"{v['packer']}, seed {v['seed']})" if v["seed"] is not None else "propose_layout")
        size = " x ".join(f"{x:g}" for x in env["envelope_mm"])
        box = env.get("container")
        where = (f"the custom container{' ' + box['name'] if box.get('name') else ''}, a plain box {size} mm inside "
                 "(not a CubeSat frame)" if box else f"the {env['form_factor']} envelope {size} mm")
        print(f"{v['variant_id']} is {mark} ({_checks_text(v['checks_passed'], v['checks_total'], v['status'])}), "
              f"made by {how} in {where}. {LABELS}")
        if out.get("stale"):
            print(f"This variant was made for brief rev {v['brief_rev']}; the brief is now rev {out['brief_rev']}.")
        packed = [p for p in parts if p["role"] == "packed"]
        print(f"{len(v['placements'])} of {len(packed)} packed parts are placed.")
        by = {p["part_id"]: p for p in parts}
        for pl in v["placements"]:
            p = by[pl["part_id"]]
            print(f"  {pl['part_id']} ({p['name']}), orient {pl['orient']} at {_xyz(pl['position_mm'])} mm, box "
                  f"{_xyz(pl['world_min_mm'])} to {_xyz(pl['world_max_mm'])} mm"
                  + (", IDEALIZED box" if p["shape"] == "idealized_box" else ""))
        if v["unplaced"]:
            print("The packer could not place " + ", ".join(v["unplaced"]) + ".")
        rest = [p for p in parts if p["role"] != "packed"]
        if rest:
            print(", ".join(f"{p['part_id']} ({p['role']})" for p in rest)
                  + (" is" if len(rest) == 1 else " are") + " not packed.")
    return 1 if "error" in out else 0


def cmd_steps(a) -> int:
    # start and count with summary or full are refused by the service, with its own message
    args = {"run_id": a.run_id, "variant_id": a.variant_id, "detail": a.detail, "start": a.start, "count": a.count}
    out = _call("get_steps", {k: v for k, v in args.items() if v is not None})
    if a.json:
        _print_json(out)
    elif not _err(out):
        if not out["available"]:
            print(f"No recorded steps for {out['variant_id']}. {out['reason']}")
            return 0
        if a.detail != "full":
            _print_steps_view(out)
            return 0
        pl, se = out["placement"], out["search"]
        lay = names.layout_name(out['packer'], out['seed'], out['variant_id'], names.run_peers(a.run_id))
        print(f"{out['variant_id']} is the {lay} (packer {out['packer']}, seed {out['seed']}), packed with a budget of "
              f"{out['budget_evals']:g} evaluations. Recorded data, replayed as the engine ran it. {LABELS}")
        print(pl["how"])
        if pl.get("rule"):
            print(pl["rule"])
        for f in pl["frames"]:
            print(f"  {f['note']}")
            if f.get("why"):
                print(f"      {f['why']['sentence']}")
        if pl.get("shift"):
            print(pl["shift"]["sentence"])
        print(se["how"])
        for i in se["improvements"]:
            print(f"  {i['note']}")
    return 1 if "error" in out else 0


STATUS_WORD = {"pass": "Pass", "fail": "Fails", "unproven": "Not proven", "not_checked": "Not checked yet",
               "given": "Given", "running": "Packing", "not_applicable": "Does not apply"}


def cmd_structure(a) -> int:
    args = {"run_id": a.run_id, "variant_id": a.variant, "environment": a.environment, "wait_s": a.wait,
            "rerun": a.rerun}
    out = _call("check_structure", {k: v for k, v in args.items() if v is not None})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    print(f"{out['layout_name']} under {out['environment_name']}: {out['status']} ({out['phase']}, "
          f"{out['seconds']:.0f} s).")
    for m in out["mounts"]:
        print(f"  {m['part']}: {m['how']}, {m['gap_mm']:.1f} mm from its wall"
              + ("; bracket designed" if m["designed"] else ""))
    for b in out["brackets"]:
        word = "passes" if b["passed"] else ("fails" if b["passed"] is False else b["status"])
        print(f"  Bracket for {b['part']}: {word}" + (f", {b['mass_g']:.0f} g" if b.get("mass_g") else "")
              + (f", margin {b['ms_yield']:.2f} on yield" if b.get("ms_yield") is not None else "")
              + (f" ({b['reason']})" if b.get("reason") else ""))
    w = out.get("whole_satellite")
    if out.get("bolts"):
        b = min(out["bolts"], key=lambda x: x["ms"])
        print(f"  Screws, by hand: smallest margin {b['ms']:.2f} ({b['part']}, {b['force_per_screw_n']:.0f} N per "
              f"screw, {b['governing']}).")
    if w:
        print(f"  First natural frequency {w['f1_hz']:.1f} Hz (guidance at least {w['f1_guidance_hz']:.0f} Hz).")
        for k, title in (("frame", "Frame"), ("mounts", "Mounts")):
            g = w.get(k)
            if g:
                print(f"  {title}: margin of safety {g['ms_yield']:.2f} on yield, {g['ms_ult']:.2f} on ultimate "
                      f"({g['governing']} governs).")
        if w["estimated"]:
            print(f"  Estimate: {len(w['estimated'])} mounts are modelled as their reserved boxes, bonded to the wall.")
    if out.get("problem"):
        print(f"  Not finished: {out['problem']}")
    for v in out["checked_by"]:
        print("  Checked with " + ", ".join(f"{s['name']} {s['version'] or ''}".strip() for s in v["software"]) + ".")
    return 0


def cmd_limits(a) -> int:
    args = {"run_id": a.run_id, "wait_s": a.wait, "rerun": a.rerun}
    out = _call("attribute_constraints", {k: v for k, v in args.items() if v is not None})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    print(f"What limits {a.run_id}: {out['status']} ({round(100 * out['progress'])} %).")
    for r in out["rows"]:
        d = r.get("delta_length_mm")
        line = (f"  {r['title']}: {r['length_used_mm']:.1f} mm used" if r.get("length_used_mm") is not None
                else f"  {r['title']}: no length")
        line += f" ({d:+.1f} mm relaxed)" if d is not None else ""
        print(line + ("" if r["feasible"] else "; violations remain"))
    if out.get("noise_mm") is not None:
        print(f"  Two seeds of the baseline differ by {out['noise_mm']:.1f} mm.")
    if out.get("largest"):
        print(f"  {out['largest']}")
    if out.get("problem"):
        print(f"  Not finished: {out['problem']}")
    return 0


def cmd_sentence(a) -> int:
    args = {"sentence": a.sentence}
    if a.size is not None:
        args["size_u"] = a.size
    out = _call("read_sentence", args)
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    print(f"{out['size']} design, launch levels {out['launch']} ({out['launch_why']})")
    for f in out["found"]:
        print(f"  read: {f['qid']} = {f['value']} ({f['why']})")
    for n in out["not_used"]:
        print(f"  not used: {n['what']}: {n['why']}")
    for p in out["parts"]:
        print(f"  {p['slot']}: {p['qty']} x {p['name']}")
    for m in out["missing"]:
        print(f"  no part for: {m}")
    kept = [c for c in out["changes"] if c.get("kept")]
    print(f"{len(kept)} part change(s) kept of {len(out['changes'])} tried; {len(out['failing_checks'])} check(s) fail; "
          f"{out['checks_without_data']} have no data to decide them.")
    for c in out["failing_checks"]:
        print(f"  fails: {c}")
    if a.brief_out and out.get("brief"):
        Path(a.brief_out).write_text(json.dumps(out["brief"], indent=1), encoding="utf-8")
        print(f"brief written to {a.brief_out}; run it with: t2s4 run {a.brief_out}")
    print(out["disclaimer"])
    return 0


def cmd_design(a) -> int:
    """The whole V6 flow for a sentence: read, pick, pack, structure check, build package (minutes)."""
    v6_server = str(Path(__file__).resolve().parents[3] / "v6" / "server")
    if v6_server not in sys.path:
        sys.path.insert(0, v6_server)
    from t2s_v6 import design as v6_design
    parts = json.loads(Path(a.parts).read_text(encoding="utf-8"))["required_parts"] if a.parts else None
    out = v6_design.design(a.sentence, a.name, a.size, {}, a.budget, a.wall_limit, None, not a.no_structure, a.launch,
                           parts)
    if a.json:
        _print_json({k: out.get(k) for k in ("name", "kind", "run_id", "seconds", "_path", "launch", "layout_rounds")})
        return 0
    print(f"saved {out['_path']} in {out['seconds']} s")
    print((out.get("compare") or {}).get("summary") or (out.get("layout") or {}).get("why"))
    return 0


def cmd_harness(a) -> int:
    out = _call("route_harness", {k: v for k, v in {"run_id": a.run_id, "variant_id": a.variant}.items()
                                  if v is not None})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    print(f"{out['routed']} of {len(out['routes'])} connections made, {out['total_length_m'] or 0:.2f} m in all; "
          f"{out['channel_wires_max']} conductors through the busiest point of the channel.")
    for r in out["routes"]:
        print(f"  {r['kind']:7} {r['from_name']} to {r['to_name']} ({r['interface'] or r['kind']}, {r['wires']} "
              f"conductors): " + ("no cable" if r["routed"] and not r["length_mm"] else f"{r['length_mm']:.0f} mm" if r["routed"] else
                         f"not routed, {r['problem']}"))
    for line in out["not_routed"]:
        print(f"  Not routed: {line}")
    return 0



def _print_items(out: dict) -> None:
    print(f"{out['discipline'].replace('_', ' ').capitalize()} ({out['answer']}). {out['sentence']}".strip())
    for i in out["items"]:
        val = "" if i.get("value") is None else f" {i['value']}{(' ' + i['unit']) if i.get('unit') else ''}"
        print(f"  {i['status']:12} {i['title']}{val}")
        if i["status"] in ("fail", "unproven") and i.get("sentence"):
            print(f"               {i['sentence']}")
    print(out["note"])


def _discipline(op: str):
    def cmd(a) -> int:
        out = _call(op, {k: v for k, v in {"run_id": a.run_id, "variant_id": a.variant}.items() if v is not None})
        if a.json:
            _print_json(out)
            return 1 if "error" in out else 0
        if _err(out):
            return 1
        _print_items(out)
        return 0
    return cmd


def cmd_what_would_work(a) -> int:
    out = _call("what_would_work", {"run_id": a.run_id})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    m = out.get("energy_margin_pct")
    print(f"From the sentence: {out['statement']}" + (f" (energy margin now {m:+.0f} %)" if m is not None else ""))
    for o in out["options"]:
        print(f"  {o['about']:6} {o['title']}. {o['text']}")
    if not out["options"]:
        print("  The power balances and the parts fit; nothing to change.")
    print(out["note"])
    return 0


def _print_design(out: dict) -> None:
    print(f"{out['design_id']} {out['status']} after {out['seconds']} s")
    for s in out["steps"]:
        print(f"  {s}")
    if out.get("problem"):
        print(f"  {out['problem']}")
    if out["status"] == "done":
        print(f"{out.get('size')} {out.get('kind')}, run {out.get('run_id')}, layout {out.get('variant_id')}, "
              f"{'certified' if out.get('certified') else 'not certified'}; structure {out.get('structure')}")
        if out.get("summary"):
            print(out["summary"])


def cmd_start_design(a) -> int:
    args = {"sentence": a.sentence, "structure": not a.no_structure}
    if a.size is not None:
        args["size_u"] = a.size
    if a.launch:
        args["launch"] = a.launch
    if a.parts:
        args["parts"] = json.loads(Path(a.parts).read_text(encoding="utf-8"))["required_parts"]
    out = _call("start_design", args)
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    _print_design(out)
    print(f"Follow it with: t2s4 design-status {out['design_id']} --wait 30")
    return 0


def cmd_design_status(a) -> int:
    out = _call("get_design", {"design_id": a.design_id, "wait_s": a.wait})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    _print_design(out)
    return 0


def cmd_export(a) -> int:
    out = _call("export_package", {k: v for k, v in {"run_id": a.run_id, "variant_id": a.variant}.items()
                                   if v is not None})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    print(f"Fusion package for {out['layout_name']}: {out['path']} ({out['bytes'] / 1e6:.1f} MB, "
          f"{out['parts']} parts, {out['mounts']} mounts, {out['designed_brackets']} designed).")
    if out["boxes"]:
        print(f"  {out['boxes']} parts are simplified boxes, not the maker's CAD.")
    print(f"  {out['status']}")
    return 0


def cmd_verifiers(a) -> int:
    from . import verifiers
    print(verifiers.markdown(), end="")
    return 0


def cmd_pipeline(a) -> int:
    if getattr(a, "brief", None):
        out = _call("check_design", {"brief": a.brief, "detail": a.detail})
    else:
        if not a.run_id:
            print("Give a run id, or --brief <file> to check a brief before packing.")
            return 2
        args = {"run_id": a.run_id, "variant_id": a.variant, "detail": a.detail}
        out = _call("get_pipeline", {k: v for k, v in args.items() if v is not None})
    if a.json:
        _print_json(out)
    elif not _err(out):
        print(out["headline"])
        if out.get("layout_name"):
            print(f"Layout checked: {out['layout_name']}.")
        for s in out["stages"]:
            print(f"\n{s['n']}. {s['title']}: {STATUS_WORD[s['status']]} ({s['answer']}). {s['sentence']}")
            for g in s["groups"]:
                items = g["items"] if a.detail == "full" else [i for i in g["items"]
                                                                if i["status"] in ("fail", "unproven")]
                if g["status"] in ("given",) and a.detail != "full":
                    continue
                print(f"   {g['title']}: {STATUS_WORD[g['status']]}. {g['sentence']}".rstrip())
                for i in items:
                    val = "" if i.get("value") is None else f" {i['value']}{(' ' + i['unit']) if i.get('unit') else ''}"
                    print(f"     [{STATUS_WORD[i['status']]}] {i['title']}{val}. {i['sentence']}".rstrip()
                          + (f" Fix: {i['fix']}" if i.get("fix") else ""))
            if s.get("on_fail") and s["status"] == "fail":
                print(f"   Next: {s['on_fail']}")
        mp = out.get("mass_properties")
        if mp:
            print(f"\nMass properties: {mp['mass_kg']:g} kg, centre of mass "
                  f"{', '.join(f'{x:+.1f}' for x in mp['com_mm'])} mm, principal moments "
                  f"{', '.join(f'{x:.4f}' for x in mp['principal_kgm2'])} kg·m².")
        print("\n" + out["disclaimer"])
    return 1 if "error" in out else 0


def _print_steps_view(out: dict) -> None:
    """get_steps summary or page as text: the same record, cut short (t2s4 steps --detail full for all of it)."""
    print(f"{out['variant_id']} is the {out['layout']} (packer {out['packer']}, seed {out['seed']}), packed with a "
          f"budget of {out['budget_evals']:g} evaluations. Recorded data, replayed as the engine ran it. {LABELS}")
    if out["detail"] == "summary":
        print(out["how"] or "")
        if out.get("rule"):
            print(out["rule"])
        for s in out["steps"]:
            print(f"  {s['step']}. {s['name']}. {s['sentence']}")
        if out.get("shift"):
            print(out["shift"])
        se = out["search"]
        print(se["sentence"])
        for note in (se["first_note"], se["last_note"] if se["recorded"] > 1 else None):
            if note:
                print(f"  {note}")
    elif out["detail"] == "frames":
        for f in out["frames"]:
            print(f"  {f['note']}")
            if f.get("why"):
                print(f"      {f['why']['sentence']}")
            p = f["pose"]
            print(f"      orient {p['orient']}, box {_xyz(p['world_min_mm'])} to {_xyz(p['world_max_mm'])} mm")
    else:
        for i in out["improvements"]:
            print(f"  {i['note']}")
    cmd = f"t2s4 steps {out['run_id']} {out['variant_id']}"
    pg = out.get("page")
    if pg is None:
        print(f"For one part's pose, what it touches and its bracket, {cmd} --detail frames --start <step>; for the "
              f"search's better layouts, --detail improvements; for the whole record, --detail full.")
    else:
        print(f"{'Frames' if out['detail'] == 'frames' else 'Improvements'} {pg['start']} to {pg['end']} of "
              f"{pg['total']}." + (f" Next, {cmd} --detail {out['detail']} --start {pg['next_start']}."
                                   if pg["next_start"] else ""))


def cmd_bom(a) -> int:
    out = _call("get_outputs", {"run_id": a.run_id, "variant_id": a.variant_id, "kind": "bom"})
    if a.json:
        _print_json(out)
    elif not _err(out):
        total = 0.0
        for r in out["rows"]:
            m = r["line_mass_kg"]
            total += m or 0.0
            print(f"  {r['qty']} x {r['name']} ({r['role']}), "
                  + (f"{m:.3f} kg" if m is not None else "mass not published") + f", {r['vendor']}")
        print(f"  Total {total:.3f} kg at catalog masses.")
    return 1 if "error" in out else 0


def cmd_generate(a) -> int:
    out = _call("generate_variants", {"run_id": a.run_id, "form_factor": a.form_factor, "seeds": a.seeds,
                                      "packers": [p.strip() for p in a.packers.split(",") if p.strip()],
                                      "budget_evals": a.budget})
    _print_json(out) if a.json else (_err(out) or print(f"Job {out['job_id']} started."))
    return 1 if "error" in out else 0


def cmd_propose(a) -> int:
    args = {"run_id": a.run_id, "parts": json.loads(a.parts)}
    if a.poses:
        args["poses"] = json.loads(a.poses)
    out = _call("propose_layout", args)
    _print_json(out) if a.json else (_err(out) or print(f"Proposed {out['variant_id']}."))
    return 1 if "error" in out else 0


def cmd_buildlog(a) -> int:
    args = {"run_id": a.run}
    if a.out:
        args["out_dir"] = a.out
    out = _call("generate_build_log", args)
    if a.json:
        _print_json(out)
    elif not _err(out):
        print(f"Build log of {out['run_id']} written to {out['path']} ({out['size_bytes']} bytes, "
              f"{out['events']} events, {out['variants']} variants). {LABELS}")
        for g in out["gaps"]:
            print(f"  {g}")
    return 1 if "error" in out else 0


def cmd_part_generate(a) -> int:
    if a.script == "-":
        script = sys.stdin.read()
    else:   # relative to where t2s4 was started (the wrapper runs from backend/ and passes T2S4_CWD)
        from pathlib import Path
        path = Path(a.script).expanduser()
        if not path.is_absolute() and os.environ.get("T2S4_CWD"):
            path = Path(os.environ["T2S4_CWD"]) / path
        try:
            script = path.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"t2s4: cannot read the script {a.script} ({exc.strerror}).", file=sys.stderr)
            return 1
    args = {"kind": a.kind, "script": script, "material": a.material, "run_id": a.run_id, "name": a.name,
            "timeout_s": a.timeout_s, "memory_mb": a.memory_mb, "min_wall_mm": a.min_wall_mm,
            "envelope_mm": a.envelope_mm, "print_volume_mm": a.print_volume_mm, "additive": a.additive}
    out = _call("generate_part", {k: v for k, v in args.items() if v is not None})
    if a.json:
        _print_json(out)
    elif not _err(out):
        word = "Valid part" if out["valid"] else "Not valid"
        print(f"{word}. {out['part_id']}: {out['checks_passed']} of {out['checks_total']} checks pass "
              f"(sandbox {out['sandbox']}). {LABELS}")
        if out.get("volume_mm3") is not None:
            print(f"  {' x '.join(f'{x:g}' for x in out['bbox_mm'])} mm, {out['volume_mm3']:g} mm3, "
                  f"{out['mass_g']:g} g of {out['material']}, thinnest wall about {out['min_wall_mm']} mm.")
        for f in out["failures"]:
            print(f"  FAIL {f['check']}: measured {f['measured']}, limit {f['limit']} {f['unit']}. {f.get('hint') or ''}")
        for k, f in out["files"].items():
            print(f"  {k:<6} {f['path']}")
        if out.get("user_part"):
            print(f"  As a brief user part: {json.dumps(out['user_part'])}")
    return 1 if "error" in out else 0


def cmd_catalog(a) -> int:
    args = {"category": a.category, "query": a.query}
    out = _call("list_catalog", {k: v for k, v in args.items() if v})
    if a.json:
        _print_json(out)
    elif not _err(out):
        print(f"{out['count']} catalog parts. {out['source']}.")
        for r in out["parts"]:
            mass = f"{r['mass_kg']:.3f} kg" if r["mass_kg"] is not None else "mass not published"
            note = "" if r["v4_can_pack"] else ", V4 cannot pack it (no published size)"
            print(f"  {r['catalog_id']}  {r['name']}, {r['category_label'].lower()}, {r['role']}, {mass}{note}")
    return 1 if "error" in out else 0


def cmd_packers(a) -> int:
    if a.what == "recommend":
        return cmd_recommend(a)
    if a.brief:
        print("t2s4: a brief goes with `t2s4 packers recommend <brief>`.", file=sys.stderr)
        return 2
    out = _call("list_packers", {"run_id": a.run} if a.run else {})
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    src = {s["id"]: s for s in out["sources"]}
    print("The packers. Each number names its source; only the certifier certifies a layout, whichever packer "
          "made it.\n")
    for p in out["packers"]:
        tag = ("runs by default" if p["default"] else "can run here" if p["runs_in_v4"] else "cannot run here")
        print(f"{p['name']} ({p['id']}, {p['algorithm']}), {tag}")
        for line in (p["how"], p["good_at"], p["bad_at"], p["why_not"]):
            if line:
                print(f"    {line}")
        for e in p["evidence"]:
            label = "This run" if e["source"] == "this-run" else src.get(e["source"], {}).get("label", e["source"])
            print(f"    {label}\n        {e['sentence']}")
        print()
    r = out["default_reason"]
    print(f"Why {names.kinds_said(out['default'])} run by default ({r['basis']}). {r['reason']}")
    print("\nSources")
    for s_ in out["sources"]:
        print(f"  {s_['label']} ({s_['file']}). {s_['headline']}")
    return 0


def cmd_recommend(a) -> int:
    """`t2s4 packers recommend <brief> | --run ID [--goal ...]`: which packers to run and why, in plain words."""
    if bool(a.brief) == bool(a.run):
        print("t2s4: give a brief or --run, not both and not neither.", file=sys.stderr)
        return 2
    args = {"brief": a.brief} if a.brief else {"run_id": a.run}
    if a.goal:
        args["goal"] = a.goal
    if a.asked_already:
        args["asked_already"] = True
    out = _call("recommend_packers", args)
    if a.json:
        _print_json(out)
        return 1 if "error" in out else 0
    if _err(out):
        return 1
    print(out["reason"])
    pl = out["plan"]
    if pl:
        how = (f"v4/t2s4 run {a.brief} --packers {','.join(pl['packers'])} --budget {pl['budget_evals']}"
               + (f" --wall-limit {pl['wall_limit_s']:g}" if pl.get("wall_limit_s") else "")
               if pl["op"] == "start_run" else
               f"v4/t2s4 generate {a.run} --form-factor {pl['form_factor']} --seeds {pl['seeds']} --packers "
               f"{','.join(pl['packers'])} --budget {pl['budget_evals']}")
        print(f"    {names.kinds_said(pl['packers'])[0].upper()}{names.kinds_said(pl['packers'])[1:]}, "
              f"{pl['layouts']} layouts. {pl['time']}")
        print(f"    {how}")
    ask = out["ask"]
    if ask:
        print(f"\nOne question for you. {ask['question']}\n    {ask['why']}")
        for i, o in enumerate(ask["options"], 1):
            print(f"  {i}. {o['answer']}. {o['changes']}")
    print(f"\n{out['ask_rule']}")
    print("\nThe evidence")
    for e in out["evidence"]:
        print(f"  {e['says']} ({e['label']}, {e['file']})")
    for c in out["caveats"]:
        print(f"  {c}")
    if out.get("default_reason"):
        print(f"  {out['default_reason']}")
    return 0


REASON_HELP = ("one short sentence on why you are making this call, shown to whoever watches the V4 app's live "
               "screen; it never changes the result")


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="t2s4", description="V4: mission brief to certified CubeSat layout "
                                                          "(conceptual design only, not flight-qualified).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *pos, **kw):
        p = sub.add_parser(name, help=kw.pop("help", None))
        for x in pos:
            p.add_argument(x)
        p.add_argument("--json", action="store_true", help="print the raw JSON output")
        p.add_argument("--reason", default=None, help=REASON_HELP)
        p.set_defaults(fn=fn)
        return p
    add("validate", cmd_validate, "brief", help="check a brief")
    p = add("run", cmd_run, "brief", help="run a brief: 6 variants, certify, rank")
    p.add_argument("--budget", type=int, default=2000, help="box-decode equivalents per variant (default 2000)")
    p.add_argument("--wall-limit", type=float, default=120.0, help="wall-time guard per variant, s (default 120)")
    p.add_argument("--feedback", choices=["structured", "plain"], default="structured")
    p.add_argument("--container", default=None, metavar="XxYxZ",
                   help="pack into a custom container instead of the brief's CubeSat size: inside size in mm, e.g. "
                        "600x400x300 (10 mm to 20 m a side); a plain box, not a CubeSat frame")
    p.add_argument("--container-wall-mm", type=float, default=None, help="wall thickness of --container, mm (drawn "
                                                                         "only; walls are not modelled)")
    p.add_argument("--container-name", default=None, help="what to call --container, e.g. 'UAV avionics bay'")
    p.add_argument("--packers", default=None, help="packer ids to run, comma-separated (default V1,V4, the Builder "
                                                   "and the Search; `t2s4 packers` lists them)")
    p = add("get-run", cmd_get_run, "run_id", help="a run's status and events")
    p.add_argument("--since", type=int, default=None)
    p.add_argument("--wait", type=float, default=0.0)
    add("compare", cmd_compare, "run_id", help="ranked variants")
    add("certify", cmd_certify, "run_id", "variant_id", help="certify one variant")
    add("explain", cmd_explain, "run_id", "variant_id", "check", help="explain one check")
    add("bom", cmd_bom, "run_id", "variant_id", help="bill of materials")
    add("variant", cmd_variant, "run_id", "variant_id", help="one variant's placements, parts and envelope")
    p = add("steps", cmd_steps, "run_id", "variant_id", help="one variant's recorded placement order and search steps")
    p.add_argument("--detail", choices=["summary", "frames", "improvements", "full"], default="summary",
                   help="summary (default): the order in plain sentences and the search in brief; frames or "
                        "improvements: a page of the full record (--start, --count; at most 5 frames or 2 improvements a page); full: the whole record")
    p.add_argument("--start", type=int, default=None, help="frames / improvements: the first on the page (1-based)")
    p.add_argument("--count", type=int, default=None, help="frames / improvements: how many (at most 5 frames or 2 improvements, the default)")
    p = add("pipeline", cmd_pipeline, help="the six stages for a run, prompt to build package: what passed, failed, has "
                                          "no data or is not checked yet; --brief checks a brief before packing "
                                          "(read-only)")
    p.add_argument("run_id", nargs="?", default=None)
    p.add_argument("--brief", default=None, help="check this brief's parts before packing (check_design)")
    p.add_argument("--variant", default=None, help="the layout to verify (default: the run's best)")
    p.add_argument("--detail", choices=["summary", "full"], default="summary",
                   help="summary (default): stage lines and what needs work; full: every item")
    p = add("structure", cmd_structure, "run_id", help="structure and vibration of a packed layout with V3's "
                                                       "finite-element checks (starts it, or shows its result)")
    p.add_argument("--variant", default=None, help="the layout (default: the run's best)")
    p.add_argument("--environment", choices=["gevs", "spacex", "nanoracks"], default=None,
                   help="launch levels (default gevs)")
    p.add_argument("--wait", type=float, default=120.0, help="seconds to wait for the result (default 120)")
    p.add_argument("--rerun", action="store_true", default=None, help="run again even if a result exists")
    p = add("limits", cmd_limits, "run_id", help="what limits the run's layouts: the search re-run with each rule "
                                                 "relaxed (V3's constraint attribution)")
    p.add_argument("--wait", type=float, default=600.0, help="seconds to wait for the result (default 600)")
    p.add_argument("--rerun", action="store_true", default=None, help="measure again even if a result exists")
    add("verifiers", cmd_verifiers, help="how each check is computed: method, software, licence (Markdown)")
    p = add("sentence", cmd_sentence, "sentence", help="read a mission sentence: requirements, real parts and a "
                                                       "brief (V6's reader and part picker; seconds, packs nothing)")
    p.add_argument("--size", type=float, default=None, help="the CubeSat size in U (default: from the sentence)")
    p.add_argument("--brief-out", default=None, help="write the brief to this file, ready for `t2s4 run`")
    p = add("design", cmd_design, "sentence", help="the whole V6 flow for a sentence: parts, layout, structure "
                                                   "check and build package (minutes)")
    p.add_argument("--name", default=None, help="the saved design's name (default: from the sentence)")
    p.add_argument("--size", type=float, default=None, help="the CubeSat size in U (default: from the sentence)")
    p.add_argument("--launch", choices=["gevs", "spacex", "nanoracks"], default=None,
                   help="launch levels (default: from the sentence, else gevs)")
    p.add_argument("--budget", type=int, default=2000)
    p.add_argument("--wall-limit", type=float, default=300.0)
    p.add_argument("--no-structure", action="store_true", help="skip the structure check")
    p.add_argument("--parts", default=None, help="a brief file whose required_parts you chose (start from `t2s4 sentence "
                                                 "--brief-out`): check, pack and draw those parts and swap none")
    p = add("harness", cmd_harness, "run_id", help="cable routes for a layout's power and data links")
    p.add_argument("--variant", default=None, help="the layout (default: the run's best)")
    for name, op, what in (("power", "check_power", "the energy budget, all loads on, unpublished power"),
                           ("battery", "check_battery", "depth of discharge, cycles, charge through four orbits"),
                           ("thermal", "check_thermal", "the orbit-average balance, cold and hot cases"),
                           ("orbit-life", "check_orbit_life", "orbit lifetime across the solar cycle"),
                           ("radiation", "check_radiation", "the mission's dose and each part's rating")):
        p = add(name, _discipline(op), "run_id", help=f"one discipline's checks on a run ({what})")
        p.add_argument("--variant", default=None, help="the layout (default: the run's best)")
    add("what-would-work", cmd_what_would_work, "run_id",
        help="what change would make a short energy margin or a crowded layout work (V6; nothing changes)")
    p = add("start-design", cmd_start_design, "sentence",
            help="V6's whole flow for a sentence in the background (5 to 10 minutes); follow with design-status")
    p.add_argument("--size", type=float, default=None, help="the CubeSat size in U (default: from the sentence)")
    p.add_argument("--launch", choices=["gevs", "spacex", "nanoracks"], default=None)
    p.add_argument("--no-structure", action="store_true", help="skip the structure check")
    p.add_argument("--parts", default=None, help="a brief file whose required_parts you chose: run on those parts")
    p = add("design-status", cmd_design_status, "design_id", help="where a start-design run is, and its result")
    p.add_argument("--wait", type=float, default=0.0, help="wait up to this many seconds (at most 30)")
    p = add("export", cmd_export, "run_id", help="the Fusion export package of a layout (prepared only)")
    p.add_argument("--variant", default=None, help="the layout (default: the run's best)")
    p = add("generate", cmd_generate, "run_id", help="more variants")
    p.add_argument("--form-factor", required=True, choices=["3U", "6U", "12U", "custom"],
                   help="3U, 6U or 12U; custom for a run whose brief gives a container")
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--packers", default="V1,V4", help="packer ids, comma-separated: V1, V2, V3, V4, V5, V6, V9 "
                                                      "(`t2s4 packers` names each)")
    p.add_argument("--budget", type=int, default=2000)
    p = add("propose", cmd_propose, "run_id", help="propose parts and optionally poses")
    p.add_argument("--parts", required=True, help="JSON list of {part_id, qty}")
    p.add_argument("--poses", default=None, help="JSON list of {part_id, orient, position_mm}")
    p = add("catalog", cmd_catalog, help="Builder catalog parts a brief can name (read-only)")
    p.add_argument("--category", default=None, help="only this category, e.g. camera, radio, battery")
    p.add_argument("--query", default=None, help="words that must appear in the id, name, vendor or category")
    p = add("packers", cmd_packers, help="the packers, what each is good at and the benchmark evidence; `packers "
                                         "recommend <brief>` says which to run and why (read-only)")
    p.add_argument("what", nargs="?", choices=["recommend"], help="recommend: which packers to run for a brief or "
                                                                  "after a run (--run), and why")
    p.add_argument("brief", nargs="?", default=None, help="recommend: the brief")
    p.add_argument("--run", default=None, help="also say how each packer did in this run; with recommend, whether "
                                               "more packing can help it")
    p.add_argument("--goal", choices=["quick", "thorough", "compare"], default=None,
                   help="recommend: what you want, a quick answer, a thorough search or a comparison of packers")
    p.add_argument("--asked-already", action="store_true", help="recommend: a packing question was already asked "
                                                                "in this session, so do not ask another")
    p = add("buildlog", cmd_buildlog, "run", help="write a run's build log, one static index.html")
    p.add_argument("--out", default=None, help="folder for index.html, under <V4 data>/buildlogs/ or v4/out/ "
                                                "(default <V4 data>/buildlogs/<run_id>/)")
    part = sub.add_parser("part", help="generated parts (build123d scripts, sandboxed)")
    psub = part.add_subparsers(dest="part_cmd", required=True)
    p = psub.add_parser("generate", help="run a build123d script sandboxed and check the part")
    p.add_argument("--kind", required=True, choices=["bracket", "adapter_plate", "panel_standoff"])
    p.add_argument("--script", required=True, help="the build123d script (.py), or - for stdin")
    p.add_argument("--material", default=None, help="material key from v4/cad/materials.json (default pla)")
    p.add_argument("--run-id", default=None, help="note the part in this run")
    p.add_argument("--name", default=None)
    p.add_argument("--timeout-s", type=float, default=None, help="wall-clock limit, s (default 60)")
    p.add_argument("--memory-mb", type=int, default=None, help="memory limit, MB (default 2048)")
    p.add_argument("--min-wall-mm", type=float, default=None, help="smallest wall, mm (default 1.0)")
    p.add_argument("--envelope-mm", type=float, nargs=3, default=None, help="largest size X Y Z, mm")
    p.add_argument("--print-volume-mm", type=float, nargs=3, default=None, help="build volume (default 250 210 210)")
    p.add_argument("--additive", action=argparse.BooleanOptionalAction, default=None,
                   help="printed or not (default: the material's usual process)")
    p.add_argument("--json", action="store_true", help="print the raw JSON output")
    p.add_argument("--reason", default=None, help=REASON_HELP)
    p.set_defaults(fn=cmd_part_generate)
    return ap


def main(argv: list[str] | None = None) -> int:
    global REASON
    a = parser().parse_args(argv)
    REASON = getattr(a, "reason", None)
    _REASON_SENT.clear()
    try:
        return a.fn(a)
    finally:
        if a.cmd in ("run", "generate", "propose"):
            from .service import core
            for jid in list(core._JOBS):
                core.wait_job(jid)
            from .engine import pool
            pool.shutdown()


if __name__ == "__main__":
    sys.exit(main())
