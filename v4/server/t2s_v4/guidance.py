"""recommend_packers: which packers to run, said in goals, with the evidence behind the choice and at most one
question for the user (docs/agent/live/PACKER-GUIDANCE-BRIEF.md, agreed with Adrian on 2026-11-16).

Deterministic rules over the packer catalog (t2s_v4.packers) and the brief's features; no language model. Read-only:
nothing is packed, no run is started.

The rules, in order.

1. **Inform by default.** The plan is the default pair (the Builder and the Search, 3 tries each, 2,000 evaluations)
   with one plain sentence on why, which the agent gives as `reason` on start_run so the live view shows it.
2. **A goal the user named wins.** quick is the default plan. thorough runs the packers that did best for this kind
   of problem at 5,000 evaluations, the budget the packer benchmark used (inside a CubeSat frame the Search and the
   Relay, too close to call there; in a plain box the Trade-off, the Relay and the Search, too close to tell apart
   without a frame). compare runs every packer that runs here.
3. **One packed part** runs the Builder alone: the Search's small moves need two parts.
4. **Ask only when the answer changes the result**, and only when no goal was given and no packing question was
   asked yet in the session (`asked_already`):
   - thin evidence (a custom box, the user's own part shapes, or more packed parts than the benchmark's largest
     problem): "Should I try more packers?";
   - more than 8 packed parts: quick or thorough, because past 8 parts a longer search still paid off in the packer
     benchmark (the Search's median score improved by 0.4 % on 8 parts, 8 % on 12 and 13 % on 19 between 2,000 and
     5,000 evaluations), and hardly at all at 8 or fewer;
   - a finished run with no certified layout whose failures depend on the layout: search more, try a larger size
     (only when the brief lets the size be chosen and parts were left out), or stop.
   A failure no layout can fix (a check that fails in every layout whatever the layout, or a part bigger than the
   room) gets no question and no plan: the honest answer is to report it.
5. **Honest about evidence.** Every evidence item names its source and file and carries its numbers with their
   spread; ties are called ties; the default pair's reason is said to be unrecorded; Dadmehr's nesting benchmark is
   named as context only and never used.
"""
from __future__ import annotations

import json
import statistics
from functools import lru_cache

from . import contract as C
from . import packers as P
from .names import kind, kinds_said

QUICK_BUDGET = 2000          # start_run's default
THOROUGH_BUDGET = 5000       # the packer benchmark's budget: the one whose run times and gains were measured
THOROUGH_WALL_S = 300.0      # the Relay's and the Search's median inside the frame at 5,000 was 63 to 71 s
DEFAULT = ["V1", "V4"]
SEEDS = 3                    # start_run makes 3 tries per packer
LARGEST_BENCH_PARTS = 19     # the packer benchmark's largest problem
TIME_ASK_PARTS = 8           # past the benchmark's 8-part problem a longer search still paid off
NEXT_SIZE = {"3U": "6U", "6U": "12U"}
LAYOUT_INDEPENDENT = (C.FORM_FACTOR, C.CONTAINER, C.REQUIRED_PARTS, C.REQUIRED_SUBSYSTEMS, C.MAX_MASS)
MORE = ("list_packers gives every packer with its evidence (packer set to one id for the whole entry); the person "
        "can open the packer explorer from the live view once the run is done.")
NESTING_CAVEAT = ("Dadmehr's nesting benchmark tests other algorithms on loose random part sets, so it is context "
                  "only and is not used for this choice.")
CERTIFIER_CAVEAT = "A packer's benchmark rank is never a verdict; only the certifier certifies a layout."
DEFAULT_REASON = ("No recorded decision says why the Builder and the Search are the default pair; the reason given "
                  "here is inferred from the benchmark evidence.")
LABEL = {"v3-benchmark": ("Packer benchmark", P.V3_FILE), "v4-briefs": ("Brief benchmark", P.V4_FILE)}


# ============================================================================================ evidence
def _ev(source: str, says: str, numbers: dict) -> C.GuidanceEvidence:
    label, file = LABEL.get(source, ("This run", "the run's variant records"))
    return C.GuidanceEvidence(source=source, label=label, file=file, says=says, numbers=numbers)


@lru_cache(maxsize=1)
def frame_evidence() -> C.GuidanceEvidence | None:
    """The packer benchmark's one CubeSat-frame problem: who scored best there, and how sure that is."""
    v3 = P.v3_evidence()
    four = [a for a in ("V4", "V5", "V6", "V1") if "i2" in v3.get(a, {})]
    if not four:
        return None
    med = {kind(a): f"{v3[a]['i2']['median_g']:g} (middle half {v3[a]['i2']['iqr_g'][0]:g} to "
                    f"{v3[a]['i2']['iqr_g'][1]:g})" for a in four}
    order = sorted(four, key=lambda a: v3[a]["i2"]["median_g"])
    t45 = (v3.get("V4", {}).get("i2") or {}).get("vs_hybrid") or {}
    t15 = (v3.get("V1", {}).get("i2") or {}).get("vs_hybrid") or {}
    runs = sum(v3[a]["i2"]["runs"] for a in four)
    feas = sum(v3[a]["i2"]["feasible"] for a in four)
    best, second = order[0], order[1]
    close = t45.get("verdict") == "inconclusive"
    says = (f"Inside a CubeSat frame ({LARGEST_BENCH_PARTS} parts), the {kind(best)} scored best of the four packers "
            "tried there" + (f", by a margin too small to call over the {kind(second)}" if close else "")
            + (f"; the Relay clearly beat the Builder there" if t15.get("verdict") == "hybrid better" else "")
            + f". {'None' if feas == 0 else feas} of the {runs} runs there found a layout that broke no rule.")
    return _ev("v3-benchmark", says, {
        "problem": "all 19 dataset parts in the 3U frame model, balanced weighting, 5,000 evaluations, 10 runs each",
        "median_score_lower_is_better": med,
        "search_vs_relay": (f"{P._verdict(str(t45.get('verdict')))}, A12 {t45.get('a12')} (95 % interval "
                            f"{' to '.join(f'{x:g}' for x in t45.get('a12_ci') or [])}), Holm p {t45.get('p_holm')}"),
        "builder_vs_relay": f"{P._verdict(str(t15.get('verdict')))}, A12 {t15.get('a12')}, Holm p {t15.get('p_holm')}",
        "runs_with_no_broken_rule": f"{feas} of {runs}"})


@lru_cache(maxsize=1)
def free_evidence() -> C.GuidanceEvidence | None:
    """The packer benchmark's 16 blocks without a frame: the leaders are not told apart."""
    v3 = P.v3_evidence()
    if not v3:
        return None
    ranked = sorted((a for a in v3 if a in C.PACKERS), key=lambda a: v3[a]["mean_rank"])
    top = ranked[:3]
    friedman_p = round(float((P._v3() or {}).get("friedman", {}).get("p", 0.0)), 3)
    says = (f"Without a frame, over 16 problem-and-weighting blocks, the {kind(top[0])}, the {kind(top[1])} and the "
            f"{kind(top[2])} ranked best, too close to tell apart; the {kind(ranked[-1])} ranked last.")
    return _ev("v3-benchmark", says, {
        "mean_rank_of_9_lower_is_better": {kind(a): P.r2(v3[a]["mean_rank"]) for a in ranked},
        "middle_half_of_block_ranks": {kind(a): f"{v3[a]['rank_q1']:g} to {v3[a]['rank_q3']:g}" for a in top},
        "friedman_p": friedman_p,
        "problems": "8, 12 and 19 CubeSat dataset parts and 12 cut boxes, in a 100 by 100 mm cross-section"})


@lru_cache(maxsize=1)
def brief_evidence() -> C.GuidanceEvidence | None:
    v4 = P.v4_evidence()
    if "V4" not in v4 or "V1" not in v4:
        return None
    s, b = v4["V4"], v4["V1"]
    says = (f"In this app's own brief benchmark the Search's layouts were certified {s['certified']} times out of "
            f"{s['variants']} and the Builder's {b['certified']} out of {b['variants']}; no other packer has been run "
            "there yet.")
    return _ev("v4-briefs", says, {"Search": f"{s['certified']} of {s['variants']} layouts certified",
                                   "Builder": f"{b['certified']} of {b['variants']} layouts certified",
                                   "budget": "2,000 evaluations, 3 tries per packer per brief"})


@lru_cache(maxsize=1)
def budget_gain() -> dict[int, float]:
    """parts -> the Search's median score gain (%) between 2,000 and 5,000 evaluations, balanced weighting, no frame."""
    d = P._v3() or {}
    parts = {i["id"]: i["parts"] for i in d.get("instances") or []}
    out = {}
    for inst in ("I3", "I4", "I1"):
        c = (d.get("curves") or {}).get(f"{inst}|balanced|V4")
        if not c or 2000.0 not in c["t"]:
            continue
        a, z = c["median"][c["t"].index(2000.0)], c["median"][-1]
        out[parts[inst]] = round((a - z) / a * 100, 1) if a else 0.0
    return out


@lru_cache(maxsize=1)
def budget_evidence() -> C.GuidanceEvidence | None:
    g = budget_gain()
    if not g:
        return None
    n = sorted(g)
    says = (f"A longer search paid off on bigger problems. Between 2,000 and 5,000 evaluations the Search's median "
            f"score improved by {g[n[0]]:g} % on {n[0]} parts, {g[n[1]]:g} % on {n[1]} and {g[n[-1]]:g} % on "
            f"{n[-1]} (no frame); a better score is a tighter, better-balanced layout, not a certification.")
    return _ev("v3-benchmark", says, {"search_median_score_gain_pct_by_parts": {str(k): v for k, v in g.items()},
                                      "weighting": "balanced", "runs": "10 per problem"})


@lru_cache(maxsize=1)
def default_run_seconds() -> tuple[float, float, float] | None:
    """(fastest, median, slowest) wall time of a default run (six layouts, 2,000 evaluations) in the brief benchmark."""
    d = P._v4() or {}
    ts = [r["info"]["run_wall_s"] for r in d.get("records") or []
          if (r.get("info") or {}).get("run_wall_s") is not None]
    return (min(ts), statistics.median(ts), max(ts)) if ts else None


def _time(layouts: int, budget: int) -> str:
    t = default_run_seconds()
    work = layouts * budget / (6 * QUICK_BUDGET)
    took = (f"took {t[0]:.0f} to {t[2]:.0f} s (typically {t[1]:.0f} s) in this app's brief benchmark" if t else
            "has no recorded run times")
    if abs(work - 1) < 1e-9:
        return f"This is the default run, which {took}."
    return f"About {work:g} times the work of the default run, which {took}."


# ============================================================================================ plans
def _plan(op: str, packers: list[str], budget: int, seeds: int = SEEDS, ff: str | None = None,
          wall: float | None = None) -> C.PackerPlan:
    n = len(packers) * seeds
    return C.PackerPlan(op=op, packers=packers, names=[kind(p) for p in packers], seeds=seeds, budget_evals=budget,
                        wall_limit_s=wall if op == "start_run" else None,
                        form_factor=ff if op == "generate_variants" else None, layouts=n, time=_time(n, budget))


def _best_for(custom: bool) -> list[str]:
    """The packers that did best for this kind of problem in the packer benchmark."""
    return ["V4", "V5", "V9"] if custom else ["V4", "V5"]


def _more_packers(custom: bool) -> list[str]:
    """The default pair plus the leaders it lacks."""
    return DEFAULT + [p for p in _best_for(custom) if p not in DEFAULT]


def _said(packers: list[str]) -> str:
    return kinds_said(packers)


# ============================================================================================ brief features
def brief_features(b) -> tuple[C.BriefFeatures, str | None]:
    from .engine.parts import USER_CATEGORY, plan_parts
    from .service.core import choose_form_factor
    ff = choose_form_factor(b)
    plan = plan_parts(b, ff, with_geometry=False, builder_fill=ff != C.CUSTOM)
    return _features(ff, plan.packed, USER_CATEGORY), b.form_factor


def _features(ff: str, packed, user_category: str = "user") -> C.BriefFeatures:
    n = len(packed)
    own = sum(1 for p in packed if p.category == user_category)
    gaps = []
    if ff == C.CUSTOM:
        gaps.append("a custom box (every benchmark packed in a CubeSat-sized space)")
    if own:
        gaps.append(f"your own part shapes ({own} of the {n} packed parts; the packer benchmark used catalog CubeSat "
                    "parts and plain boxes)")
    if n > LARGEST_BENCH_PARTS:
        gaps.append(f"{n} packed parts (the packer benchmark's largest problem had {LARGEST_BENCH_PARTS})")
    return C.BriefFeatures(packs_in=ff, packed_parts=n, own_shapes=own, covered=not gaps, not_covered=gaps)


def _caveats(f: C.BriefFeatures, extra: list[str] | None = None) -> list[str]:
    out = list(extra or [])
    if f.packs_in in ("6U", "12U"):
        out.append(f"The packer benchmark packed only in a 3U-sized space, so for a {f.packs_in} the evidence is this "
                   "app's brief benchmark alone.")
    if 1 < f.packed_parts < 8:
        out.append(f"{f.packed_parts} packed parts are fewer than any packer-benchmark problem had (8 to 19), which "
                   "makes the search smaller.")
    return out + [NESTING_CAVEAT, CERTIFIER_CAVEAT]


def _evidence(custom: bool, plan_packers: list[str], budget: bool) -> list[C.GuidanceEvidence]:
    ev = []
    if custom or any(p in plan_packers for p in ("V9", "V2", "V3")):
        ev.append(free_evidence())
    if not custom:
        ev.append(frame_evidence())
    ev.append(brief_evidence())
    if budget:
        ev.append(budget_evidence())
    return [e for e in ev if e is not None]


# ============================================================================================ the answer
def recommend(inp: C.RecommendPackersIn) -> C.RecommendPackersOut:
    if inp.run_id is not None:
        return _for_run(inp)
    from . import briefs
    from .service.errors import ServiceError
    vb, b, _, _ = briefs.check(inp.brief)
    if not vb.ok:
        first = vb.errors[0]
        raise ServiceError("invalid_brief", f"The brief has {len(vb.errors)} error(s); the first is at {first.path} "
                                            f"({first.message}). Run validate_brief for the full list.")
    if vb.unsupported_reason:
        raise ServiceError("unsupported_brief", vb.unsupported_reason)
    f, _ = brief_features(b)
    return _for_brief(f, inp.goal, inp.asked_already, b.id)


def _for_brief(f: C.BriefFeatures, goal: str | None, asked: bool, brief_id: str | None) -> C.RecommendPackersOut:
    custom = f.packs_in == C.CUSTOM
    where = "in this box" if custom else "inside a CubeSat frame"
    default = _plan("start_run", DEFAULT, QUICK_BUDGET)
    thorough = _plan("start_run", _best_for(custom), THOROUGH_BUDGET, wall=THOROUGH_WALL_S)
    usual = ("because the Search did best inside a CubeSat frame in our packer benchmark, by a margin too small to "
             "call, and the Builder is the simple baseline it has to beat" if not custom else
             "the usual pair; no benchmark has packed in a custom box, so the evidence for them here is thin")
    r_default = f"Packing with the Builder and the Search, three tries each, {usual}."
    r_thorough = (f"Packing with {_said(thorough.packers)} at a longer search, {THOROUGH_BUDGET:,} evaluations each, "
                  f"because they did best {'without a frame' if custom else where} in our packer benchmark, too "
                  "close to call, and a longer search paid off on bigger problems.")
    caveats: list[str] = []
    ask = None
    if f.packed_parts <= 1:
        plan = _plan("start_run", ["V1"], QUICK_BUDGET)
        reason = ("Packing with the Builder alone, three tries, because the Search needs at least two parts to move "
                  "and there is " + ("one part" if f.packed_parts else "nothing") + " to pack.")
        rule = "No question, because with one part or none the packer choice cannot change the result."
    elif goal == "compare":
        plan = _plan("start_run", list(C.PACKERS), QUICK_BUDGET)
        reason = (f"Packing with all {len(C.PACKERS)} packers that run here, three tries each, so you can compare how "
                  "each one searches on this brief.")
        rule = "No question, because the user asked to compare the packers."
    elif goal == "thorough":
        plan = thorough
        reason = r_thorough
        rule = "No question, because the user asked for a thorough search."
    else:
        plan = default
        reason = r_default
        if goal == "quick":
            rule = "No question, because the user asked for a quick answer."
        elif not f.covered:
            more = _plan("start_run", _more_packers(custom), QUICK_BUDGET)
            gap = "; ".join(f.not_covered)
            q = C.Ask(
                question=(f"Our benchmarks don't cover {_short_gap(f)}. Should I try more packers? It takes about "
                          f"{more.layouts / default.layouts:g} times as long."),
                why=("With no benchmark like this brief, the usual pair may not be the best choice, and more packers "
                     "raise the chance that one finds a layout that passes every check."),
                options=[C.AskOption(answer="Try more packers",
                                     changes=f"Adds {_said([p for p in more.packers if p not in DEFAULT])} to the "
                                             f"usual pair, {more.layouts} layouts instead of {default.layouts}.",
                                     plan=more,
                                     reason=(f"Packing with {_said(more.packers)}, three tries each, because our "
                                             f"benchmarks don't cover {_short_gap(f)}, so more packers raise the "
                                             "chance that one fits.")),
                         C.AskOption(answer="Keep the usual two", changes="The Builder and the Search, three tries "
                                                                          "each, the quickest answer.", plan=default,
                                     reason=r_default)])
            if asked:
                caveats.append(f"Our benchmarks don't cover {gap}. A packing question was already asked in this "
                               "session, so this keeps the usual pair; offer more packers only if the user asks.")
                rule = "No question, because one packing question was already asked in this session."
            else:
                ask = q
                rule = f"Asking, because our benchmarks don't cover {gap}."
                reason = f"Asking one question before packing, because our benchmarks don't cover {_short_gap(f)}."
        elif f.packed_parts > TIME_ASK_PARTS:
            g = budget_gain()
            q = C.Ask(
                question=("Do you want a quick answer, the usual search, or a thorough one that takes about "
                          f"{thorough.layouts * THOROUGH_BUDGET / (default.layouts * QUICK_BUDGET):g} times as long?"),
                why=(f"With {f.packed_parts} parts a longer search still paid off in our packer benchmark (the "
                     f"Search improved by {g.get(12, 0):g} % on 12 parts against {g.get(8, 0):g} % on 8)."),
                options=[C.AskOption(answer="A quick answer", changes="The Builder and the Search, three tries each, "
                                                                      "at the usual 2,000 evaluations.", plan=default,
                                     reason=r_default),
                         C.AskOption(answer="A thorough search",
                                     changes=(f"{_said(thorough.packers)[0].upper()}{_said(thorough.packers)[1:]}, "
                                              f"the best {where} in our benchmark, at {THOROUGH_BUDGET:,} "
                                              "evaluations each."), plan=thorough, reason=r_thorough)])
            if asked:
                rule = "No question, because one packing question was already asked in this session."
            else:
                ask = q
                rule = (f"Asking, because past {TIME_ASK_PARTS} parts a longer search still paid off in the packer "
                        "benchmark and the user has not said how long to wait.")
                reason = (f"Asking one question before packing, because with {f.packed_parts} parts a longer search "
                          "may give a better layout.")
        else:
            gain8 = budget_gain().get(8)
            rule = (f"No question, because with {f.packed_parts} packed parts a longer search hardly helped in the "
                    "packer benchmark" + (f" ({gain8:g} % on 8 parts)" if gain8 is not None else "")
                    + " and the evidence covers this kind of brief.")
    if goal is not None and not f.covered:
        caveats.append(f"Our benchmarks don't cover {'; '.join(f.not_covered)}, so this choice rests on thin evidence.")
    uses_default = set(DEFAULT) <= set(plan.packers) or (ask is not None and any(
        o.plan and set(DEFAULT) <= set(o.plan.packers) for o in ask.options))
    budget = ask is not None and f.covered or plan.budget_evals > QUICK_BUDGET
    return C.RecommendPackersOut(
        brief_id=brief_id, goal=goal, plan=None if ask else plan, reason=reason, features=f,
        evidence=_evidence(custom, plan.packers + [p for o in (ask.options if ask else []) if o.plan
                                                   for p in o.plan.packers], budget),
        caveats=_caveats(f, caveats), default_reason=DEFAULT_REASON if uses_default else None, ask=ask,
        ask_rule=rule, more=MORE)


def _short_gap(f: C.BriefFeatures) -> str:
    bits = []
    if f.packs_in == C.CUSTOM:
        bits.append("a custom box like this")
    if f.own_shapes:
        bits.append("shapes like yours")
    if f.packed_parts > LARGEST_BENCH_PARTS:
        bits.append(f"{f.packed_parts} parts")
    return " or ".join(bits) if len(bits) < 3 else ", ".join(bits[:-1]) + " or " + bits[-1]


# ============================================================================================ after a run
def _for_run(inp: C.RecommendPackersIn) -> C.RecommendPackersOut:
    from .engine.parts import USER_CATEGORY
    from .service.core import _rd
    rd = _rd(inp.run_id)
    run = rd.read_run()
    f = _features(run.form_factor, [p for p in run.parts if p.role == "packed"], USER_CATEGORY)
    custom = run.form_factor == C.CUSTOM
    out = dict(run_id=run.run_id, brief_id=(run.brief or {}).get("id"), goal=inp.goal, features=f, more=MORE)
    here = [_ev("this-run", _run_says(rd), {
        kind(k): f"{v['certified']} of {len(v['variants'])} certified, best {v['best_checks']} checks passed"
        for k, v in P.this_run(run.run_id).items()})]
    if run.status != "done":
        return C.RecommendPackersOut(**out, plan=None, reason="The run is still packing; wait for it before choosing "
                                                             "more packers.", evidence=here, caveats=_caveats(f),
                                     ask=None, ask_rule="No question while the run is still packing.")
    if run.verdict == "certified":
        return C.RecommendPackersOut(**out, plan=None, reason="The run already has a certified layout, so no more "
                                                             "packing is needed.", evidence=here, caveats=_caveats(f),
                                     ask=None, ask_rule="No question, because the run already has a certified layout.")
    variants = [rd.read_variant(v) for v in rd.variant_ids()]
    done = [v for v in variants if v.status == "done"]
    always = [c for c in LAYOUT_INDEPENDENT
              if done and all(any(x.check == c and not x.passed for x in v.checks) for v in done)]
    too_big = "no packer can place it" in (run.verdict_reason or "")
    if always or too_big:
        what = (f"the {C.check_label(always[0]).lower()} check fails in every layout whatever the layout" if always
                else "a part is larger than the room in every orientation")
        return C.RecommendPackersOut(
            **out, plan=None, reason=f"No packer can fix this run, because {what}; report that to the user.",
            evidence=here, caveats=_caveats(f), ask=None,
            ask_rule="No question, because another packer, more tries or more time cannot change this result.")
    budget = THOROUGH_BUDGET if run.budget_evals < THOROUGH_BUDGET else min(2 * run.budget_evals, C.MAX_BUDGET_EVALS)
    more = _plan("generate_variants", _best_for(custom), budget, ff=run.form_factor)
    reason = (f"Searching longer with {_said(more.packers)} at {budget:,} evaluations, because the failing checks "
              "depend on the layout and these packers did best for this kind of problem in our benchmark.")
    options = [C.AskOption(answer="Search longer with the best packers",
                           changes=f"{_said(more.packers)[0].upper()}{_said(more.packers)[1:]} at {budget:,} "
                                   f"evaluations, {more.layouts} more layouts.", plan=more, reason=reason)]
    brief_ff = (run.brief or {}).get("form_factor")
    unplaced = done and all(any(x.check == C.ALL_PARTS_PLACED and not x.passed for x in v.checks) for v in done)
    bigger = None
    if brief_ff == "choose" and run.form_factor in NEXT_SIZE and unplaced:
        bigger = _plan("generate_variants", DEFAULT, run.budget_evals, ff=NEXT_SIZE[run.form_factor])
        options.append(C.AskOption(answer=f"Try a {NEXT_SIZE[run.form_factor]}",
                                   changes=f"The usual pair in a {NEXT_SIZE[run.form_factor]}, which leaves more room "
                                           "but is a bigger satellite.", plan=bigger,
                                   reason=(f"Trying a {NEXT_SIZE[run.form_factor]} with the Builder and the Search, "
                                           "because parts were left out of every layout and the brief lets the "
                                           "size be chosen.")))
    options.append(C.AskOption(answer="Stop here", changes="Report the run as it is, with the checks that failed.",
                               plan=None, reason="Stopping here and reporting the checks that failed."))
    q = C.Ask(question=("No layout passed every check. Should I search longer with the packers that did best "
                        f"{'without a frame' if custom else 'inside a CubeSat frame'}"
                        + (f", try a {NEXT_SIZE[run.form_factor]}" if bigger else "") + ", or stop here?"),
              why=("The failing checks depend on where the parts sit, so another packer or a longer search might "
                   "find a layout that passes; it is a trade of time for a chance, not a promise."),
              options=options)
    ev = here + [e for e in _evidence(custom, more.packers, True) if e.source != "v4-briefs"]   # this run says more
    if inp.goal == "quick":
        plan = _plan("generate_variants", ["V4"], run.budget_evals if run.budget_evals != QUICK_BUDGET
                     else THOROUGH_BUDGET, ff=run.form_factor)
        reason = (f"Trying the Search again at {plan.budget_evals:,} evaluations, a short extra search, because the "
                  "failing checks depend on the layout.")
        return C.RecommendPackersOut(**out, plan=plan, reason=reason, evidence=ev[:5], caveats=_caveats(f), ask=None,
                                     ask_rule="No question, because the user asked for a quick answer.")
    if inp.goal is not None or inp.asked_already:
        return C.RecommendPackersOut(
            **out, plan=more, reason=reason, evidence=ev[:5], caveats=_caveats(f, [
                "Each new layout keeps the run's time guard per layout, so a slow one may be recorded as timed out."]),
            ask=None, ask_rule=("No question, because the user named a goal." if inp.goal else
                                "No question, because one packing question was already asked in this session."))
    return C.RecommendPackersOut(**out, plan=None, reason="Asking one question, because more packing trades time for "
                                                         "a chance and no layout passed every check.",
                                 evidence=ev[:5], caveats=_caveats(f), ask=q,
                                 ask_rule="Asking, because more packing trades time for a chance the user should "
                                          "weigh.")


def _run_says(rd) -> str:
    per = P.this_run(rd.run_id)
    bits = [f"{v['certified']} of the {kind(k)}'s {len(v['variants'])} layouts" for k, v in per.items()]
    if not bits:
        return "This run has no packed layouts yet."
    return "In this run " + (", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0]) + " were certified."


def size_of(out: C.RecommendPackersOut) -> int:
    return len(json.dumps(out.model_dump(mode="json")))
