"""Text-to-Spaceship from the terminal: the same calls as the MCP tools (core.T2S), for people and scripts.

    ./t2s status                                   (t2s.cmd on Windows)
    ./t2s design new "A 3U CubeSat that images California wildfires" --defaults
    ./t2s design show D-...            [--detail checks|calcs|trade|slot:<id>]
    ./t2s design choose D-... adcs none
    ./t2s send D-...
    ./t2s run --seconds 60
    ./t2s layout
    ./t2s nesting --category complex_concave --k 20     (Dadmehr's nesting benchmark; no app needed)
    ./t2s library search reaction wheel --max-mass 150  (Dadmehr's parts library; no app needed)

Every command takes --json for the raw summary (the same JSON Claude gets). The app must be running (./start.sh).
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .core import T2S, T2SError
from .research import Research


# ============================================================================================ output
def _value(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return "" if v is None else str(v)


def _plain(obj: Any, indent: int = 0) -> None:
    """Any summary as indented lines: keys as labels, lists one item per line."""
    pad = "  " * indent
    if isinstance(obj, dict):
        for k, v in obj.items():
            if v in (None, [], {}):
                continue
            if isinstance(v, (dict, list)) and not _flat(v):
                print(f"{pad}{k.replace('_', ' ')}")
                _plain(v, indent + 1)
            else:
                print(f"{pad}{k.replace('_', ' ')}  {_value(v)}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                first, *rest = list(item.items()) or [("", "")]
                print(f"{pad}- {_value(first[1])}")
                _plain(dict(rest), indent + 1)
            else:
                print(f"{pad}- {_value(item)}")
    else:
        print(f"{pad}{_value(obj)}")


def _flat(v: Any) -> bool:
    return (isinstance(v, list) and all(not isinstance(i, (dict, list)) for i in v) and len(v) <= 6) or (
        isinstance(v, dict) and all(not isinstance(i, (dict, list)) for i in v.values()) and len(v) <= 4)


def _question(q: dict | None) -> None:
    if not q:
        print("Every question is answered.")
        return
    unit = f" [{q['unit']}]" if q.get("unit") else ""
    print(f"Next question ({q['qid']}){unit}: {q['prompt']}")
    for o in q.get("options") or []:
        print(f"  {o['value']!s:<22} {o['label']}")
    if q.get("default") is not None:
        print(f"  default {q['default']!s}, {q.get('default_why') or ''}")
    print(f"  answer with: t2s design answer <id> {q['qid']} <value>   (or --unknown)")


def _design(s: dict) -> None:
    counts = s.get("check_counts") or {}
    print(f"{s['design_id']}  {s.get('size')}  overall {s.get('overall')}  "
          f"({', '.join(f'{v} {k}' for k, v in counts.items())})")
    if s.get("size_why"):
        print(f"  {s['size_why']}")
    o = s.get("orbit") or {}
    if o:
        sso = ", sun-synchronous" if o.get("sso") else ""
        print(f"  orbit {o.get('alt_km')} km, {_value(o.get('inc_deg'))} deg{sso}")
    print("\nParts")
    for p in s.get("picks") or []:
        names = ", ".join(i["name"] + (f" ×{i['qty']}" if i.get("qty") else "") for i in p["parts"])
        print(f"  {p['slot']:<14} {names}")
        print(f"  {'':<14} {p['why']}")
    if s.get("empty_slots"):
        print(f"  empty: {', '.join(s['empty_slots'])}")
    if s.get("problems"):
        print("\nProblems")
        for c in s["problems"]:
            print(f"  [{c['status']}] {c['title']}")
            print(f"      {c['detail']}")
            if c.get("fix"):
                print(f"      fix: {c['fix']}")
    for k in ("missing_hardware", "flags"):
        for line in s.get(k) or []:
            print(f"  note: {line}")
    if s.get("disclaimer"):
        print(f"\n{s['disclaimer']}")


def _new(r: dict) -> None:
    print(f"{r['design_id']}  {r['name']}")
    for f in r["understood"]:
        print(f"  understood {f['qid']} = {f['value']} ({f['why']})")
    _question(r["next_question"])


def _run(r: dict) -> None:
    print(f"searched {r['searched_s']} s, {r['layouts_found']} layouts found")
    _layout({"best": r["best"], "note": r["note"]})


def _catalog(r: dict) -> None:
    print(f"{r['count']} component(s)")
    for c in r["components"]:
        dims = "×".join(f"{d:g}" for d in c["dims_mm"]) + " mm" if c.get("dims_mm") else "size not published"
        mass = f"{c['mass_kg'] * 1000:g} g" if c.get("mass_kg") is not None else "mass not published"
        print(f"  {c['id']:<44} {c['category']:<15} {mass:<20} {dims}")


def _layout(r: dict) -> None:
    best = r if "id" in r else r.get("best")
    if not best:
        print(r.get("note") or "No layout yet.")
        return
    m = best.get("metrics") or {}
    algo = best.get("algorithm") or {}
    print(f"{best['id']}  {best.get('status')}  stage {best.get('stage')}  {best.get('parts')} parts")
    if isinstance(algo, dict):
        print(f"  found by {algo.get('label')}")
    for k in ("length_used_mm", "space_used", "mass_kg", "com_error_mm", "min_clearance_mm", "lambda_max_kgm2"):
        if m.get(k) is not None:
            print(f"  {k.replace('_', ' '):<20} {_value(m[k])}")
    for v in best.get("engineering_violations") or []:
        print(f"  violation: {v}")
    if best.get("label"):
        print(f"  {best['label']}")


def _ci(r: dict) -> str:
    lo, hi = r["ci99"]
    return f"{r['score']:.3f} ({lo:.3f} to {hi:.3f})"


def _nesting(r: dict) -> None:
    print("Dadmehr's nesting benchmark. Scores are density (parts volume over bounding-box volume), higher is better,"
          " with 99% intervals.")
    if r.get("overall"):
        print(f"\nOverall, {r['groups_ranked']} groups ({', '.join(r['categories'])}; k = "
              f"{', '.join(map(str, r['part_counts']))})")
        print(f"  {'algorithm':<22} {'mean rank':>9} {'wins':>5} {'mean score':>11}")
        for o in r["overall"]:
            print(f"  {o['algorithm']:<22} {o['mean_rank']:>9.2f} {o['wins']:>5} {o['mean_score']:>11.3f}")
    for g in r.get("groups") or []:
        print(f"\n{g['category']}, k = {g['k']} ({g['algorithms_ranked']} algorithms)")
        for row in g["ranking"]:
            tie = "  tied with #1" if row["tied_with_leader"] else ""
            print(f"  {row['rank']:>2}. {row['algorithm']:<22} {_ci(row)}  {row['seconds']:g} s  "
                  f"aspect {row['aspect_ratio']:g}{tie}")
    a = r.get("algorithm")
    if a:
        o = a.get("overall") or {}
        rank = f", mean rank {o['mean_rank']} over {o['groups']} groups, {o['wins']} wins" if o else ""
        print(f"\n{a['name']} ({a.get('family') or 'algorithm'}{rank})")
        for key in ("what", "how", "cost"):
            if a.get(key):
                print(f"  {a[key]}")
        for key in ("strengths", "weaknesses"):
            for line in a.get(key) or []:
                print(f"  {'+' if key == 'strengths' else '-'} {line}")
    if r.get("by_group"):
        print()
    for g in r.get("by_group") or []:
        if g["rank"] is None:
            print(f"  {g['category']}, k = {g['k']}: not run")
            continue
        tie = ", tied with the leader" if g["tied_with_leader"] else f", leader {g['leader']} {g['leader_score']:.3f}"
        print(f"  {g['category']:<16} k = {g['k']:<3} rank {g['rank']} of {g['of']}, {_ci(g)}{tie}")
    if r.get("order_study"):
        print("\n" + r["order_study"])


def _library(r: dict) -> None:
    if r.get("categories"):
        print(f"Parts library (Dadmehr), {sum(r['categories'].values())} parts")
        for c, n in r["categories"].items():
            print(f"  {c:<12} {n}")
        return
    print(f"{r['matches']} part(s) in Dadmehr's parts library")
    for p in r["parts"]:
        size = "×".join(f"{d:g}" for d in p["size_mm"] if d is not None) + " mm"
        mass = f"{p['mass_g']:g} g" if p["mass_g"] is not None else "mass unknown"
        print(f"  {p['id']:<36} {p['category']:<11} {mass:<10} {size:<22} {p['source_type']}")
    if r.get("note"):
        print(r["note"])


# ============================================================================================ commands
def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="t2s", description="Text-to-Spaceship from the terminal (the app must be running).")
    ap.add_argument("--url", help="the app's address (default $T2S_URL or http://127.0.0.1:8768)")
    ap.add_argument("--json", action="store_true", help="print the raw JSON summary")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="the project, its size and where the layout search stands")
    sub.add_parser("designs", help="the saved Builder designs")

    d = sub.add_parser("design", help="the CubeSat Builder").add_subparsers(dest="action", required=True)
    p = d.add_parser("new", help="start a design from a mission statement")
    p.add_argument("statement")
    p.add_argument("--name")
    p.add_argument("--defaults", action="store_true", help="then answer every open question with its default")
    p = d.add_parser("answer", help="answer one question (value: an option, a number, or JSON)")
    p.add_argument("design_id")
    p.add_argument("qid")
    p.add_argument("value", nargs="?")
    p.add_argument("--unknown", action="store_true", help='"I don\'t know": use the stated default')
    d.add_parser("defaults", help="answer every open question with its default").add_argument("design_id")
    d.add_parser("reqs", help="the requirements so far and the next question").add_argument("design_id")
    p = d.add_parser("show", help="the architecture: size, orbit, parts and problems")
    p.add_argument("design_id")
    p.add_argument("--detail", help="checks | calcs | trade | slot:<id>")
    p = d.add_parser("choose", help="put a catalog part in a slot (component 'none' empties it)")
    p.add_argument("design_id")
    p.add_argument("slot")
    p.add_argument("component")
    p.add_argument("--qty", type=int, default=1)

    p = sub.add_parser("catalog", help="search the component catalog")
    p.add_argument("text", nargs="*", help="words that must all match")
    p.add_argument("--category", help="e.g. camera, adcs_unit, reaction_wheel, battery, radio, structure")
    sub.add_parser("component", help="one catalog component in full").add_argument("component_id")

    p = sub.add_parser("send", help="send a design to layout and switch the app to it")
    p.add_argument("design_id")
    p.add_argument("--no-switch", action="store_true", help="make the project but keep the app where it is")
    p = sub.add_parser("run", help="run the layout search, pause it and show the best layout")
    p.add_argument("--seconds", type=float, help="search time (default the app's recommended minimum, max 300)")
    sub.add_parser("layout", help="the best layout (or one by id)").add_argument("layout_id", nargs="?")

    p = sub.add_parser("nesting", help="Dadmehr's nesting benchmark: which packing algorithm is densest")
    p.add_argument("--category", help="cuboids, simple_convex, complex_convex, simple_concave, complex_concave, real_shapes")
    p.add_argument("--k", type=int, help="parts per set: 10, 20 or 30")
    p.add_argument("--algorithm", help="one algorithm: its card and where it ranks")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--order", action="store_true", help="add the placement-order study")
    lib = sub.add_parser("library", help="Dadmehr's parts library (436 parts, not the Builder catalog)")
    lib = lib.add_subparsers(dest="action", required=True)
    p = lib.add_parser("search", help="parts matching all the words and filters")
    p.add_argument("text", nargs="*")
    p.add_argument("--category")
    p.add_argument("--max-mass", type=float, help="grams")
    p.add_argument("--fits", type=float, nargs=3, metavar=("X", "Y", "Z"), help="fits this box (mm), any orientation")
    p.add_argument("--source", help="datasheet, standard, derived or unverified")
    p.add_argument("--limit", type=int, default=25)
    lib.add_parser("show", help="one part's full record").add_argument("part_id")
    return ap


def _answer_value(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def main(argv: list[str] | None = None, api: T2S | None = None, research: Research | None = None) -> int:
    a = _parser().parse_args(argv)
    api = api or T2S(url=a.url)
    research = research or Research()

    def out(result: Any, pretty=_plain) -> None:
        if a.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            pretty(result)

    try:
        if a.cmd == "status":
            out(api.status())
        elif a.cmd == "designs":
            out(api.designs())
        elif a.cmd == "design":
            if a.action == "new":
                r = api.start_design(a.statement, a.name)
                if a.defaults:
                    api.accept_defaults(r["design_id"])
                    out(api.design(r["design_id"]), _design)
                else:
                    out(r, _new)
            elif a.action == "answer":
                r = api.answer(a.design_id, a.qid, _answer_value(a.value), a.unknown)
                out(r, lambda r: _question(r["next_question"]))
            elif a.action == "defaults":
                out(api.accept_defaults(a.design_id))
            elif a.action == "reqs":
                out(api.requirements(a.design_id))
            elif a.action == "show":
                r = api.design(a.design_id, a.detail)
                out(r, _design if a.detail is None else _plain)
            elif a.action == "choose":
                comp = None if a.component.lower() == "none" else a.component
                out(api.choose_part(a.design_id, a.slot, comp, a.qty), _design)
        elif a.cmd == "catalog":
            out(api.catalog(a.category, " ".join(a.text) or None), _catalog)
        elif a.cmd == "component":
            out(api.component(a.component_id))
        elif a.cmd == "send":
            out(api.send(a.design_id, switch=not a.no_switch))
        elif a.cmd == "run":
            def tick(p: dict) -> None:
                if not a.json and sys.stderr.isatty():
                    wait = f", analysing {p['parts_still_analysing']} part(s)" if p["parts_still_analysing"] else ""
                    print(f"\r  searched {p['searched_s']:.0f} of {p['target_s']:.0f} s, "
                          f"{p['evaluations'] or 0:,} layouts tried{wait}   ", end="", file=sys.stderr, flush=True)
            r = api.run(a.seconds, on_progress=tick)
            if not a.json and sys.stderr.isatty():
                print(file=sys.stderr)
            out(r, _run)
        elif a.cmd == "layout":
            out(api.layout(a.layout_id), _layout)
        elif a.cmd == "nesting":
            out(research.nesting_benchmark(a.category, a.k, a.algorithm, a.top, a.order), _nesting)
        elif a.cmd == "library" and a.action == "search":
            out(research.search_parts(" ".join(a.text) or None, a.category, a.max_mass, a.fits, a.source, a.limit),
                _library)
        elif a.cmd == "library":
            out(research.part(a.part_id))
    except T2SError as exc:
        print(f"t2s: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
