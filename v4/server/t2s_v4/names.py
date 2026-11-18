"""Layout names people can read: "Search layout, try 1 of 3" (Adrian, 2026-11-16: "how would the user know what a v#
seed # is").

A layout is named by the kind of packer that made it and which try it is. The frontend says the same
(v4/frontend/src/model.ts variantName), so the browser, the CLI, the build log and what agents read over MCP agree.
Only human text changes: variant_id, packer and seed stay as they are in every JSON field, and the internal name
(packer V4, seed 1) is one step away (`tip`, the code panel, the CLI's parentheses).

* The try number k counts the layout among all the run's layouts of the same packer, in the order they were made (the
  run's first layouts, then each later batch from generate_variants, "-r2" or "-6u" after the seed), so every name in
  a run is different; n is how many there are. Without the run at hand the name says "try k" with k the seed.
* A later layout says how it differs from the run's first ones: "a longer search, 10,000 evaluations", "in a 6U".
* A layout your agent made through propose_layout (ids p1, p2) is "Your agent's layout" ("Your agent's layout 2").
"""
from __future__ import annotations

import re

#: packer id -> (kind, what it does in one sentence). Another id reads "Packer V#" until it is named here. Every packer
#: in the catalog (t2s_v4.packers) is named by what it does; the frontend's PACKER_KIND (model.ts) says the same.
KINDS = {
    "V1": ("Builder", "The builder builds layouts part by part from many part orders and keeps the best."),
    "V2": ("Breeder", "The breeder breeds better part orders from the best so far, without polishing them."),
    "V3": ("Climber", "The climber changes one layout a little at a time and keeps each change that is not worse "
                      "than where it stood a while ago."),
    "V4": ("Search", "The search breeds better part orders and polishes the best."),
    "V5": ("Relay", "The relay lets four searches take turns on one budget and passes the best layout between them."),
    "V6": ("Parallel", "The parallel packer runs the relay's four searches side by side; they never share layouts."),
    "V9": ("Trade-off", "The trade-off search keeps the layouts that trade length, centre-of-mass offset and inertia "
                        "against each other."),
    "V5m": ("Mixed relay", "The mixed relay is the relay with one search that drops parts onto a surface."),
    "V7": ("Drop relay", "The drop relay is the relay with every search dropping parts onto a surface."),
    "CPSAT": ("Solver", "The solver solves a simplified, box-only version of the problem exactly."),
}
#: packer id -> the algorithm's own name, one step away from the plain name (the explorer's "How it works", the CLI).
ALGORITHMS = {
    "V1": "Constructive multistart", "V2": "BRKGA (biased random-key genetic algorithm)",
    "V3": "LAHC (late acceptance hill climbing)", "V4": "BRKGA with local search",
    "V5": "Island hybrid (two BRKGA with local search, one LAHC, one NSGA-II)", "V6": "Independent portfolio",
    "V9": "NSGA-II (multi-objective genetic algorithm)", "V5m": "Island hybrid with one height-map island",
    "V7": "Height-map island hybrid", "CPSAT": "CP-SAT (Google OR-Tools constraint solver)",
}


def kinds_said(packers: list[str] | tuple[str, ...]) -> str:
    """'the Builder and Search packers', 'the Trade-off packer'."""
    k = [kind(p) for p in packers]
    said = k[0] if len(k) == 1 else ", ".join(k[:-1]) + " and " + k[-1]
    return f"the {said} packer{'s' if len(k) > 1 else ''}"
_NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
_ID = re.compile(r"^v(\d+)-s(\d+)(.*)$", re.IGNORECASE)
_PROPOSAL = re.compile(r"^p(\d+)$")


def kind(packer: str) -> str:
    return KINDS.get(packer, (f"Packer {packer}", ""))[0]


def parse_id(vid: str | None) -> tuple[str, int] | None:
    """('V4', 1) for 'v4-s1' (and 'v4-s1-6u', 'v4-s1-r2'); None for a proposal or other id."""
    m = _ID.match(vid or "")
    return (f"V{m.group(1)}", int(m.group(2))) if m else None


def _proposal_no(packer: str | None, vid: str | None) -> int | None:
    m = _PROPOSAL.match(vid or "")
    return int(m.group(1)) if m else (1 if packer == "proposed" else None)


def _try_key(p: dict) -> tuple:
    m = _ID.match(p.get("variant_id") or "")
    suffix = m.group(3) if m else ""
    return (1 if suffix else 0, re.sub(r"\d+", lambda d: d.group(0).zfill(6), suffix), p.get("seed") or 0)


def try_of(packer: str, seed: int | None, vid: str | None = None, peers: list[dict] | None = None):
    """(k, n) as the name counts it, or (seed, None) when the run's layouts are not given."""
    if seed is None:
        return None
    same = sorted((p for p in peers or [] if p.get("packer") == packer and p.get("seed") is not None
                   and _proposal_no(p.get("packer"), p.get("variant_id")) is None), key=_try_key)
    for i, p in enumerate(same):
        if (p.get("variant_id") == vid) if vid and p.get("variant_id") else p.get("seed") == seed:
            return i + 1, len(same)
    return seed, None


def _differs(vid: str | None, peers: list[dict] | None) -> str:
    me = next((p for p in peers or [] if vid and p.get("variant_id") == vid), None)
    if me is None:
        return ""
    base = [p for p in peers or [] if _proposal_no(p.get("packer"), p.get("variant_id")) is None and _try_key(p)[0] == 0]
    b0 = next((p["budget_evals"] for p in base if p.get("budget_evals") is not None), None)
    f0 = next((p["form_factor"] for p in base if p.get("form_factor")), None)
    out = []
    if me.get("form_factor") and f0 and me["form_factor"] != f0:
        out.append(f"in a {me['form_factor']}")
    b = me.get("budget_evals")
    if b is not None and b0 is not None and b != b0:
        out.append(f"a {'longer' if b > b0 else 'shorter'} search, {b:,.0f} evaluations")
    return "".join(f", {x}" for x in out)


def layout_name(packer: str, seed: int | None, vid: str | None = None, peers: list[dict] | None = None) -> str:
    """'Search layout, try 1 of 3'; 'Search layout, try 4 of 6, a longer search, 10,000 evaluations'; 'Builder layout,
    try 2' without the run; "Your agent's layout" (2, 3 ...) for a proposal."""
    n = _proposal_no(packer, vid)
    if n is not None:
        return "Your agent's layout" + (f" {n}" if n > 1 else "")
    t = try_of(packer, seed, vid, peers)
    return (f"{kind(packer)} layout" + (f", try {t[0]}" + (f" of {t[1]}" if t[1] else "") if t else "")
            + _differs(vid, peers))


def the(name: str, capital: bool = False) -> str:
    """A name inside a sentence: 'the Search layout, try 1 of 3', "your agent's layout 2"."""
    s = ("y" + name[1:] if name.startswith("Your agent's") else f"the {name}" if re.search(r" layout\b", name)
         else f"layout {name}")
    return s[0].upper() + s[1:] if capital else s


def tip(packer: str, seed: int | None, vid: str | None = None, peers: list[dict] | None = None) -> str:
    """What made the layout, why tries differ, and the internal name."""
    if _proposal_no(packer, vid) is not None:
        if packer == "proposed":
            return (f"A layout your agent placed itself, part by part, through propose_layout; the certifier only "
                    f"checked it. (Internally: {vid or 'a proposal'}.)")
        return (f"Parts your agent chose through propose_layout, packed by the {kind(packer).lower()}. (Internally: "
                f"{vid}, packer {packer}" + (f", seed {seed}" if seed is not None else "") + ".)")
    t = try_of(packer, seed, vid, peers)
    how = KINDS.get(packer, (None, f"Packer {packer} has no plain description yet."))[1]
    tries = f"the {_NUM[t[1]] if t[1] < len(_NUM) else t[1]} tries" if t and t[1] else "the tries"
    later = vid and _try_key({"variant_id": vid})[0]
    return (f"{how} Each try starts from a different random point, so {tries} can end up different. (Internally: "
            + (f"{vid}, " if later else "") + f"packer {packer}" + (f", seed {seed}" if seed is not None else "") + ".)")


def run_peers(run_id: str | None) -> list[dict]:
    """The run's layouts (packer, seed, variant_id, budget_evals, form_factor), from their records."""
    if not run_id:
        return []
    try:
        from .runs import RunDir
        rd = RunDir(run_id)
        out = []
        for v in rd.variant_ids():
            try:
                r = rd.read_variant(v)
                out.append({"packer": r.packer, "seed": r.seed, "variant_id": v, "budget_evals": r.budget_evals,
                            "form_factor": r.form_factor})
            except Exception:  # noqa: BLE001 - a half-written record: name it from its id
                p = parse_id(v)
                if p:
                    out.append({"packer": p[0], "seed": p[1], "variant_id": v})
        return out
    except Exception:  # noqa: BLE001 - a name must never break a call
        return []


def name_in_run(run_id: str | None, vid: str | None) -> str:
    """'the Search layout, try 1 of 3' (or "your agent's layout") for a variant id in a run."""
    if not vid:
        return "a layout"
    peers = run_peers(run_id)
    me = next((p for p in peers if p["variant_id"] == vid), None)
    if me is None:
        p = parse_id(vid)
        me = {"packer": p[0], "seed": p[1]} if p else {"packer": "proposed" if _PROPOSAL.match(vid) else "", "seed": None}
        if not p and not _PROPOSAL.match(vid):
            return f"layout {vid}"
    return the(layout_name(me["packer"], me.get("seed"), vid, peers))


_STORED = re.compile(r"\b(V\d+) seed (\d+)\b")
_LEAD = re.compile(r"^(v\d+-s\d+\S*|p\d+) ")


def _peer(peers: list[dict], vid: str) -> dict:
    p = next((x for x in peers if x.get("variant_id") == vid), None)
    if p:
        return p
    q = parse_id(vid)
    return {"packer": q[0] if q else "proposed", "seed": q[1] if q else None, "variant_id": vid}


def plain_text(text: str, run_id: str | None = None, peers: list[dict] | None = None) -> str:
    """Text a record stored with internal labels ('v4-s1 packed by V4 seed 1: 5 parts placed.') as the screens say it
    ('The Search layout, try 1 of 3 packed: 5 parts placed.'). Event summaries stay in the record as written (the
    contract recomputes and compares them); this is for what people and agents read."""
    lead = _LEAD.match(text or "")
    if not lead and not _STORED.search(text or ""):
        return text
    peers = peers if peers is not None else run_peers(run_id)
    out = text
    if lead:
        p = _peer(peers, lead.group(1))
        name = the(layout_name(p.get("packer") or "", p.get("seed"), lead.group(1), peers), True)
        rest = out[lead.end():]
        rest = re.sub(r"^packed by V\d+ seed \d+", "packed", rest)
        rest = re.sub(r"^started packing with V\d+ seed \d+", "started packing", rest)
        check = re.match(r"^([a-z][a-z0-9_]*) (fails|passes|does not apply)\b", rest)
        if check:     # 'v1-s2 layout_validated fails.' -> 'In the Builder layout, try 2 of 3, the layout check fails.'
            from .contract import check_ids_to_labels
            out = f"In {name[0].lower() + name[1:] if name.startswith('The ') else name}, the {check_ids_to_labels(rest)}"
        else:
            out = f"{name} {rest}"
    return _STORED.sub(lambda m: the(layout_name(m.group(1), int(m.group(2)), f"{m.group(1).lower()}-s{m.group(2)}",
                                                 peers)), out)
