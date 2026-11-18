"""The packers as data: what each V3 packer does, what it is good and bad at, the benchmark evidence for it (each
number with its source, spread and ties), whether V4 can run it, and why V4 runs V1 and V4 by default.

Read-only. Nothing here changes how a layout is certified: whichever packer made a layout, only the certifier
(engine.certify, `benchmarks.runner.score()`) decides `certified`.

Three sources, never mixed:

- **V3 benchmark** (`docs/benchmarks/full-b5000-benchmarks.json`, run 2026-10-22): the same packer code V4 imports,
  5,000 box-decode equivalents per run, 10 seeds, instances I1 to I5 x 4 weight presets. A packer's rank in a block
  (instance x preset) is its place by median score g (lower is better); the Friedman mean rank is over the 16 Stage 1
  blocks. Pairwise tests (Wilcoxon, Vargha-Delaney A12, Holm) exist only for the hybrid V5 against each other packer.
- **V4 brief benchmark** (`benchmarks/results/2026-11-15-v4-rules.json`): V4's own runs of the Phase 1 briefs, V1
  and V4 x 3 seeds each at 2,000 evaluations. It says which packer's layouts the certifier certified.
- **Dadmehr's nesting benchmark** (read in place through `t2s.client.research`, branch dadmehr_nesting_benchmarking):
  18 other algorithms packing random part sets free-standing, scored by volume density with 99 % confidence
  intervals. None of its algorithms is a V3 packer; it is context for a packer's family, never evidence for it.

`list_packers(run_id)` adds a fourth, **this run**: each packer's variants in that run as the certifier judged them.
"""
from __future__ import annotations

import json
import statistics
import subprocess
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from . import contract as C
from . import paths
from .names import ALGORITHMS, KINDS, kind, kinds_said

V3_FILE = "docs/benchmarks/full-b5000-benchmarks.json"
V4_FILE = "benchmarks/results/2026-11-15-v4-rules.json"
NESTING_LABEL = "Dadmehr's nesting benchmark"

# id -> family, how (whole sentences naming the packer by its plain name, names.KINDS), good at, bad at. The plain
# name and the algorithm's own name come from names.py. The numbers in them come from V3_FILE and tests/test_packers.py
# checks them against it. Nothing here says an internal label (V#, I#): what people and agents read uses the names.
TEXT: dict[str, dict[str, str]] = {
    "V1": dict(
        family="constructive",
        how="The builder builds one layout per part order, first with the parts whose smallest side is largest, then "
            "in random orders. Each part goes in its best-fitting spot in every orientation, and the best layout is "
            "kept.",
        good="Simple, fast and easy to follow, so it is the baseline every search has to beat. In the packer "
             "benchmark it had the best median score in 4 of 16 blocks, more than any other packer.",
        bad="It never learns from the layouts it already tried, so where it is not first it is usually last. Its "
            "median rank across the 16 blocks is 9 of 9, and its mean rank (6.50) is the worst."),
    "V2": dict(
        family="genetic search",
        how="The breeder is a genetic search. It keeps 60 candidates, each a list of numbers that sets the part order "
            "and orientations, and every generation it keeps the best, breeds children that lean toward a best parent "
            "and adds random newcomers.",
        good="Searches widely with no tuning per brief. It is the base the search adds its polishing to.",
        bad="It does not polish its best layouts. In the packer benchmark it never had the best median score in a "
            "block (mean rank 5.88 of 9)."),
    "V3": dict(
        family="local search",
        how="The climber follows one candidate and changes it a little at a time. It keeps a change when the result "
            "is no worse than the candidate of a fixed number of steps ago, so it can climb out of small dips.",
        good="Cheap per step, and sometimes the best, first in 3 of 16 blocks of the packer benchmark.",
        bad="It follows one candidate, so how well it does swings widely (rank 2.25 to 8 for the middle half of the "
            "blocks, mean 5.25 of 9)."),
    "V4": dict(
        family="genetic search",
        how="The search runs the breeder's population search and, every generation, tries a few small moves (swap two "
            "parts or turn one) on the best two candidates.",
        good="Third by mean rank in the packer benchmark (4.13 of 9). On the benchmark's one CubeSat-frame problem it "
             "had the lowest median score of the four packers run there, though the pairwise test could not tell it "
             "apart from the relay.",
        bad="Its small moves need at least two packed parts, so it fails on a one-part brief. Each generation costs "
            "more than one try of the builder."),
    "V5": dict(
        family="hybrid",
        how="The relay lets four searches take turns on one budget (two copies of the search, one climber and one "
            "trade-off search), and every fourth round the best layout so far is passed to the others.",
        good="Second by mean rank in the packer benchmark (3.94 of 9), and the only packer tested pair by pair "
             "against every other.",
        bad="It failed its pre-registered adoption rule (better on none of the five problems, worse on two), so it "
            "was not made the default. It is the hardest to explain."),
    "V5m": dict(
        family="hybrid",
        how="The mixed relay is the relay with one of its searches decoding through the height-map decoder, which "
            "drops parts onto a surface.",
        good="Mean rank 5.06 of 9 in the packer benchmark, first in 2 of 16 blocks.",
        bad="It needs the height-map decoder, which exists only for free-standing problems with no frame."),
    "V6": dict(
        family="hybrid",
        how="The parallel packer runs the relay's four searches on one budget, but they never share layouts and "
            "nothing is polished.",
        good="A control for the relay that shows what sharing layouts and polishing add. Steady, with block ranks "
             "between 3rd and 8th.",
        bad="Never the best median in a block of the packer benchmark (mean rank 5.31 of 9)."),
    "V7": dict(
        family="hybrid",
        how="The drop relay runs the relay's four searches, all decoding through the height-map decoder.",
        good="First in 1 of 16 blocks of the packer benchmark.",
        bad="Height-map decoder only, which exists only for free-standing problems (mean rank 5.75 of 9)."),
    "V9": dict(
        family="multi-objective genetic search",
        how="The trade-off search is a multi-objective genetic search. It keeps a front of layouts that trade length "
            "used, centre-of-mass offset and inertia against each other, with rule violations as a constraint.",
        good="Best mean rank in the packer benchmark (3.19 of 9), first in 3 of 16 blocks, and the widest spread of "
             "good trade-offs (hypervolume 0.73).",
        bad="It was not run on the benchmark's CubeSat-frame problem, so there is no evidence for it inside a frame. "
            "Its lead over the relay and the search was not tested pair by pair."),
    "CPSAT": dict(
        family="exact solver",
        how="The solver runs Google OR-Tools' constraint solver on a simplified problem, each part as one box on a "
            "0.1 mm grid.",
        good="It can prove a bound, and its layout is checked like any other. On the benchmark's first problem it "
             "reached 225.3 mm in 60 s (docs/STATUS.md).",
        bad="The bound holds for the boxes, not the true shapes, and it is not one of the packer benchmark's "
            "variants."),
}

WHY_NOT = {
    "V5m": "It needs the height-map decoder, which exists only for free-standing problems with no frame. This app "
           "packs every CubeSat in the frame model (rails, end plates, brackets) and every custom container with the "
           "box decoder alone, so there is no height-map decoder to give it.",
    "V7": "It decodes only through the height-map decoder, and this app builds that decoder neither for the CubeSat "
          "frame model nor for custom containers.",
    "CPSAT": "It solves a box-only version of a free-standing problem, with no frame, rails or brackets, so its "
             "layouts would not be the problem the certifier checks here.",
}
ORDER = ["V1", "V2", "V3", "V4", "V5", "V6", "V9", "V5m", "V7", "CPSAT"]

# Why V1 and V4 by default. Searched 2026-11-16: `git log -S DEFAULT_PACKERS` (one commit, d88e0ea, "V4 core", no
# reason in its message), docs/agent/03-v4-spec.md, 03-v4-parity.md, PROGRESS.md, T2S-EXECUTION-PLAN.md (which asked
# for "packer defaults" to be chosen by comparing 2-5 attempts and recording why the others lost; no such record was
# found), docs/STATUS.md and v4/README.md. They state the choice, never the reason.
DEFAULT_REASON = {
    "written_down": False,
    "searched": [
        "git history of DEFAULT_PACKERS (one commit, d88e0ea, with no reason in its message)",
        "docs/agent/03-v4-spec.md (says a run launches the builder and the search, 3 tries each, not why)",
        "docs/agent/03-v4-parity.md (says a run uses the builder and the search at 2000 evaluations, not why)",
        "docs/agent/PROGRESS.md and docs/agent/T2S-EXECUTION-PLAN.md (the plan asked for packer defaults to be "
        "chosen by comparing attempts and recording why the others lost; no such record was found)",
        "docs/STATUS.md and v4/README.md",
    ],
    "basis": "inferred from the evidence, not a recorded decision",
}


# ============================================================================================ sources
def _repo_file(rel: str) -> Path:
    return paths.REPO / rel


@lru_cache(maxsize=1)
def _v3() -> dict | None:
    p = _repo_file(V3_FILE)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


@lru_cache(maxsize=1)
def _v4() -> dict | None:
    p = _repo_file(V4_FILE)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def _rank_blocks(summary: list[dict]) -> dict[str, list[float]]:
    """Each packer's place in each Stage 1 block (instance x preset) by median g, lower first; ties share the
    average place, as the Friedman test ranks them."""
    blocks: dict[tuple, list[dict]] = defaultdict(list)
    for r in summary:
        if r["instance"] != "I2":
            blocks[(r["instance"], r["preset"])].append(r)
    out: dict[str, list[float]] = defaultdict(list)
    for rows in blocks.values():
        rows = sorted(rows, key=lambda r: r["median_g"])
        i = 0
        while i < len(rows):
            j = i
            while j + 1 < len(rows) and rows[j + 1]["median_g"] == rows[i]["median_g"]:
                j += 1
            for r in rows[i:j + 1]:
                out[r["algorithm"]].append((i + j) / 2 + 1)
            i = j + 1
    return out


def _q(v: list[float]) -> tuple[float, float, float]:
    q1, med, q3 = statistics.quantiles(v, n=4) if len(v) > 1 else (v[0], v[0], v[0])
    return round(q1, 2), round(med, 2), round(q3, 2)


@lru_cache(maxsize=1)
def v3_evidence() -> dict:
    """Per packer: Friedman mean rank, the spread of its block ranks, blocks won, the hybrid's pairwise verdicts
    against it, and its I2 (Stage 2) result when it was run there."""
    d = _v3()
    if d is None:
        return {}
    ranks = _rank_blocks(d["summary"])
    fried = d.get("friedman") or {}
    vs: dict[str, Counter] = defaultdict(Counter)
    for t in d.get("tests") or []:
        vs[t["b"]][t["verdict"]] += 1
    hv = {r["algorithm"]: r["hv"] for r in d.get("hv_table") or []}
    i2 = {r["algorithm"]: r for r in d["summary"] if r["instance"] == "I2"}
    i2_tests = {t["b"]: t for t in d.get("tests") or [] if t["instance"] == "I2"}
    n_alg = len(d.get("algorithms") or [])
    out = {}
    for a, rs in ranks.items():
        q1, med, q3 = _q(rs)
        e = {"mean_rank": round(float(fried.get("mean_ranks", {}).get(a, statistics.mean(rs))), 3),
             "rank_q1": q1, "rank_median": med, "rank_q3": q3, "rank_best": min(rs), "rank_worst": max(rs),
             "blocks": len(rs), "of": n_alg, "wins": sum(1 for r in rs if r == 1), "hypervolume": hv.get(a)}
        if a != "V5" and vs.get(a):
            e["vs_hybrid"] = dict(vs[a])
        if a in i2:
            r = i2[a]
            e["i2"] = {"runs": r["n"], "feasible": r["feasible"], "median_g": round(r["median_g"], 2),
                       "iqr_g": [round(x, 2) for x in r["iqr_g"]], "median_L_mm": round(r["median_L"], 1),
                       "median_runtime_s": round(r["median_runtime_s"], 1)}
            if a in i2_tests:
                t = i2_tests[a]
                e["i2"]["vs_hybrid"] = {"verdict": t["verdict"], "a12": t["a12"], "a12_ci": t["a12_ci"],
                                        "p_holm": round(t["p_holm"], 3)}
        out[a] = e
    return out


def r2(x: float) -> str:
    """Two decimals, halves rounded up (Friedman mean ranks are sixteenths: 4.125 reads 4.13)."""
    from decimal import ROUND_HALF_UP, Decimal
    return str(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _verdict(k: str) -> str:
    """The pairwise test's verdict words with the relay named plainly: 'hybrid better' -> 'the relay better'."""
    return k.replace("hybrid", "the relay")


def _v3_sentence(a: str, e: dict) -> str:
    s = (f"Mean rank {r2(e['mean_rank'])} of {e['of']} over {e['blocks']} problem-and-weighting blocks (lower is "
         f"better); the middle half of its block ranks runs from {e['rank_q1']:g} to {e['rank_q3']:g}, and it was "
         f"first in {e['wins']} of {e['blocks']}.")
    vh = e.get("vs_hybrid")
    if vh:
        n = sum(vh.values())
        parts = [f"{_verdict(k)} in {v}" for k, v in sorted(vh.items(), key=lambda x: -x[1])]
        s += f" Tested pair by pair against the relay over {n} blocks, the result was " + _and(parts) + "."
    if "i2" in e:
        i = e["i2"]
        s += (f" Inside the CubeSat frame (all 19 parts, the benchmark problem closest to this app's), {i['feasible']} "
              f"of {i['runs']} runs found a layout that broke no rule, so every score there carries the penalty for "
              f"broken rules. Its median score was {i['median_g']:g}, the middle half of its runs from {i['iqr_g'][0]:g} to "
              f"{i['iqr_g'][1]:g}.")
        t = i.get("vs_hybrid")
        if t:
            s += (f" Against the relay there the test was {_verdict(t['verdict'])} (A12 {t['a12']:g}, 95 % CI "
                  f"{t['a12_ci'][0]:g} to {t['a12_ci'][1]:g}, Holm p {t['p_holm']:g}).")
    elif a in C.PACKERS or a in ("V5m", "V7"):
        s += " It was not run inside the CubeSat frame."
    return s


@lru_cache(maxsize=1)
def v4_evidence() -> dict:
    """Per packer, from V4's own brief benchmark: variants packed, variants certified, briefs where it made a
    certified layout, and the briefs where it was the only packer to do so."""
    d = _v4()
    if d is None:
        return {}
    per: dict[str, dict] = defaultdict(lambda: {"variants": 0, "done": 0, "certified": 0, "briefs": set(),
                                                "briefs_certified": set(), "checks": []})
    for rec in d.get("records") or []:
        for v in (rec.get("info") or {}).get("variants") or []:
            pk = v["variant_id"].split("-")[0].upper()
            p = per[pk]
            p["variants"] += 1
            p["briefs"].add(rec["id"])
            if v.get("status") == "done":
                p["done"] += 1
                if v.get("checks_total"):
                    p["checks"].append(v["checks_passed"] / v["checks_total"])
            if v.get("certified"):
                p["certified"] += 1
                p["briefs_certified"].add(rec["id"])
    out = {}
    for pk, p in per.items():
        others = set().union(*(q["briefs_certified"] for k, q in per.items() if k != pk))
        out[pk] = {"briefs": len(p["briefs"]), "variants": p["variants"], "done": p["done"],
                   "certified": p["certified"], "briefs_certified": sorted(p["briefs_certified"]),
                   "only_packer_certified": sorted(p["briefs_certified"] - others),
                   "mean_checks_share": round(statistics.mean(p["checks"]), 3) if p["checks"] else None}
    return out


def _v4_sentence(pk: str, e: dict) -> str:
    s = (f"{e['certified']} of its {e['variants']} variants on {e['briefs']} briefs were certified"
         + (f", on {len(e['briefs_certified'])} brief{'s' if len(e['briefs_certified']) != 1 else ''} "
            f"({_and(e['briefs_certified'])})" if e["briefs_certified"] else "") + ".")
    if e["only_packer_certified"]:
        s += f" It was the only packer to certify {_and(e['only_packer_certified'])}."
    if e["mean_checks_share"] is not None:
        s += f" On average its layouts passed {e['mean_checks_share'] * 100:.0f} % of their checks."
    return s


# Dadmehr's benchmark has none of V3's packers. Only these family relatives are named, and always as context.
NESTING_RELATIVE = {
    "V2": ("genetic_algorithm", "a genetic algorithm with order crossover, not the breeder's random keys"),
    "V4": ("genetic_algorithm", "a genetic algorithm with order crossover, with no polishing"),
    "V3": ("simulated_annealing", "simulated annealing, which also accepts some worse moves, unlike the climber"),
}


def nesting_dir() -> Path:
    """Where Dadmehr's benchmark is checked out: T2S_NESTING_BENCH, else next to the main checkout (a worktree's
    parent folder is not the main checkout's)."""
    import os
    if os.environ.get("T2S_NESTING_BENCH"):
        return Path(os.environ["T2S_NESTING_BENCH"])
    try:
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=paths.REPO,
                                capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        main = Path(common).parent if common else paths.REPO
    except (OSError, subprocess.SubprocessError):
        main = paths.REPO
    return main.parent / "t2s-nesting-bench" / "nesting_bench"


@lru_cache(maxsize=1)
def nesting_evidence() -> dict:
    """The nesting benchmark's overall table and each relative's place, or why it is not available. Read only."""
    paths.ensure_import_paths()
    try:
        from t2s.client.research import Research
        r = Research(bench_dir=nesting_dir())
        overall = r.nesting_benchmark()
        rel = {}
        for algo in sorted({a for a, _ in NESTING_RELATIVE.values()}):
            one = r.nesting_benchmark(algorithm=algo)
            groups = one.get("by_group") or []
            ranked = [g for g in groups if g.get("rank")]
            rel[algo] = {"overall": (one.get("algorithm") or {}).get("overall"),
                         "groups": len(ranked),
                         "tied_with_leader": sum(1 for g in ranked if g.get("tied_with_leader")),
                         "led": sum(1 for g in ranked if g.get("rank") == 1),
                         "family": (one.get("algorithm") or {}).get("family")}
        top = overall.get("overall") or []
        return {"available": True, "about": overall.get("about"), "groups": overall.get("groups_ranked"),
                "leader": top[0] if top else None, "top": top[:5], "relatives": rel}
    except Exception as exc:  # noqa: BLE001 - a missing checkout is an answer, not an error
        return {"available": False, "reason": f"{NESTING_LABEL} is not checked out here ({type(exc).__name__}: "
                                              f"{str(exc).split('(')[0].strip()})."}


def _nesting_sentence(pk: str, n: dict) -> str | None:
    if pk not in NESTING_RELATIVE or not n.get("available"):
        return None
    algo, what = NESTING_RELATIVE[pk]
    e = n["relatives"].get(algo) or {}
    o = e.get("overall") or {}
    if not o:
        return None
    return (f"Context only, not evidence for the {kind(pk).lower()}. Its nearest relative there is {algo} ({what}). Free-standing "
            f"packing of random part sets scored by density, a different problem and different code. Mean rank "
            f"{o.get('mean_rank')} over {o.get('groups')} groups, first in {e.get('led', 0)}, its 99 % interval "
            f"reaching the leader's in {e.get('tied_with_leader', 0)} more.")


# ============================================================================================ this run
def this_run(run_id: str) -> dict[str, dict]:
    """Each packer's variants in one run, as the certifier judged them (variant.json), plus its recorded search."""
    from .runs import RunDir
    rd = RunDir(run_id)
    per: dict[str, dict] = {}
    for vid in rd.variant_ids():
        try:
            v = rd.read_variant(vid)
        except (ValueError, FileNotFoundError):
            continue
        if v.packer == "proposed":
            continue
        p = per.setdefault(v.packer, {"variants": [], "certified": 0, "done": 0, "best_checks": None,
                                      "best_fill_pct": None, "evals_used": 0, "pack_s": 0.0, "improvements": 0})
        steps = rd.root / "variants" / vid / "steps.json"
        imps = None
        if steps.is_file():
            try:
                imps = json.loads(steps.read_text(encoding="utf-8")).get("search", {}).get("recorded")
            except (OSError, ValueError):
                imps = None
        p["variants"].append({"variant_id": vid, "seed": v.seed, "status": v.status, "certified": v.certified,
                              "checks_passed": v.checks_passed, "checks_total": v.checks_total,
                              "fill_pct": v.metrics.fill_pct if v.metrics else None, "evals_used": v.evals_used,
                              "pack_s": v.pack_s, "improvements": imps})
        p["certified"] += int(v.certified)
        p["done"] += int(v.status == "done")
        p["evals_used"] += int(v.evals_used or 0)
        p["pack_s"] = round(p["pack_s"] + float(v.pack_s or 0.0), 3)
        p["improvements"] += int(imps or 0)
        if v.checks_total:
            p["best_checks"] = max(p["best_checks"] or 0, v.checks_passed)
        if v.metrics and v.metrics.fill_pct is not None:
            p["best_fill_pct"] = max(p["best_fill_pct"] or 0.0, v.metrics.fill_pct)
    return per


def _run_sentence(pk: str, r: dict) -> str:
    n = len(r["variants"])
    total = max((v["checks_total"] for v in r["variants"]), default=0)
    s = f"{r['certified']} of {n} layout{'s' if n != 1 else ''} certified"
    if r["best_checks"] is not None and total:
        s += f"; the best passed {r['best_checks']} of {total} checks"
    s += f"; {r['evals_used']:,} evaluations in {r['pack_s']:.1f} s of packing"
    if r["improvements"]:
        s += f", {r['improvements']} recorded improvements"
    failed = [v for v in r["variants"] if v["status"] in ("failed", "timed_out")]
    if failed:
        s += f"; {len(failed)} {'failed' if all(v['status'] == 'failed' for v in failed) else 'did not finish'}"
    return s + "."


# ============================================================================================ the answer
def default_reason() -> dict:
    """Why V1 and V4, stated from the evidence because no recorded reason exists. `reason` and `summary` in plain
    words (no statistics jargon), `numbers` the same evidence with its numbers, spread and source."""
    v3 = v3_evidence()
    v4 = v4_evidence()
    v1 = v3.get("V1", {})
    b4 = v4.get("V4", {})
    b1 = v4.get("V1", {})
    reason = (
        "No recorded reason exists for running the builder and the search by default; this reason is inferred from "
        f"the evidence. {_frame_plain()} No run there found a layout that broke no rule. The relay had failed its "
        "adoption rule and is harder to explain. The trade-off search ranks best without a frame but was never run "
        "in a frame. The builder is the plain baseline, a different family that shows what the search adds; it was "
        f"first in {v1.get('wins', 0)} of {v1.get('blocks', 0)} benchmark blocks but ranked last overall. "
        + (f"In this app's own brief benchmark since then, the search's layouts were certified {b4.get('certified', 0)} "
           f"times out of {b4.get('variants', 0)}, the builder's {b1.get('certified', 0)} out of "
           f"{b1.get('variants', 0)}." if b4 and b1 else ""))
    return {**DEFAULT_REASON, "default": ["V1", "V4"], "reason": reason, "summary": _summary_reason(),
            "numbers": _numbers()}


def _frame_plain() -> str:
    """The frame problem in plain words: who scored best and whether that can be called."""
    v3 = v3_evidence()
    t = ((v3.get("V4") or {}).get("i2") or {}).get("vs_hybrid") or {}
    close = t.get("verdict") == "inconclusive"
    return ("Inside a CubeSat frame the search scored best of the four packers tried there"
            + (", by a margin too small to call over the relay." if close else "."))


def _numbers() -> str:
    """The default's evidence with its numbers: medians and middle halves inside the frame, the pairwise test, the
    mean ranks without a frame. One click away from the plain sentences."""
    v3 = v3_evidence()
    four = [a for a in ("V4", "V5", "V6", "V1") if "i2" in v3.get(a, {})]
    if not four:
        return "The packer benchmark file is not here, so there are no numbers to show."
    nm = lambda a: kind(a).lower() + (" packer" if a in ("V6", "V9") else "")   # noqa: E731
    meds = ", ".join(f"the {nm(a)} {v3[a]['i2']['median_g']:g} (middle half {v3[a]['i2']['iqr_g'][0]:g} to "
                     f"{v3[a]['i2']['iqr_g'][1]:g})" for a in four)
    t = v3["V4"]["i2"].get("vs_hybrid") or {}
    ranks = ", ".join(f"the {nm(a)} {r2(v3[a]['mean_rank'])}" for a in ("V9", "V5", "V4", "V1") if a in v3)
    return (f"From the packer benchmark ({V3_FILE}), inside the 3U frame with all 19 parts, balanced weighting, "
            f"5,000 evaluations and 10 runs each. Median scores (lower is better) were {meds}. Every score there "
            "carries the penalty for broken rules, which is why they sit near 1,000. The search against the relay "
            f"gave A12 {t.get('a12', 'n/a')} (95 % interval {' to '.join(f'{x:g}' for x in t.get('a12_ci', []))}), "
            f"Holm-corrected p {t.get('p_holm', 'n/a')}, so the test could not tell them apart. Without a frame the "
            f"mean ranks of 9 (lower is better) were {ranks}.")


def _sources() -> list[dict]:
    d3, d4 = _v3(), _v4()
    out = []
    if d3:
        f = d3.get("friedman") or {}
        out.append({
            "id": "v3-benchmark", "label": "Packer benchmark", "file": V3_FILE, "date": (d3.get("created") or "")[:10],
            "measures": "Score g per run (lower is better; length used, centre-of-mass offset and inertia under four "
                        "weightings), 5,000 box-decode equivalents per run, 10 seeds, on five packing problems.",
            "instances": [f"{i['id']}, {i['label']}" for i in d3.get("instances") or []],
            "headline": f"A Friedman test over the 16 free-standing blocks gives p = {f.get('p', 0):.3f}, so the "
                        "packers' ranks do differ overall. Which pairs differ was tested only against the relay.",
            "caveats": [
                "Only the builder, the search, the relay and the parallel packer were run inside the CubeSat frame, "
                "with one weighting, and no run there found a layout that broke no rule.",
                "On the perfect-packing problem (optimum at most 200 mm) no packer got within 31 mm of the optimum.",
                "The relay failed its pre-registered adoption rule.",
                "Scores are the benchmark's weighted objective, not how often the certifier certified a layout.",
            ]})
    if d4:
        h = d4.get("headline") or {}
        out.append({
            "id": "v4-briefs", "label": "Brief benchmark", "file": V4_FILE, "date": d4.get("date"),
            "measures": "Whether the certifier certified each layout of each first-phase brief (the builder and the "
                        "search, 3 tries each at 2,000 evaluations).",
            "instances": [r["id"] for r in d4.get("records") or [] if (r.get("info") or {}).get("variants")],
            "headline": (f"{h['feasible_certified']} of {h['feasible_briefs']} feasible briefs ended certified "
                         f"({h['feasible_certified_pct']:g} %), {h.get('unsupported', 0)} of them not supported by this app; "
                         f"{h['infeasible_correctly_rejected']} of {h['infeasible_briefs']} infeasible briefs were "
                         "correctly rejected." if isinstance(h, dict) and "feasible_certified" in h else
                         "Per-brief verdicts are in the file."),
            "caveats": ["Only the builder and the search ran; the other packers have no brief results yet.",
                        "Three tries per packer per brief, so per-brief differences are small samples."]})
    n = nesting_evidence()
    out.append({
        "id": "nesting-benchmark", "label": NESTING_LABEL, "file": "branch dadmehr_nesting_benchmarking, "
        "nesting_bench/results/leaderboard.csv (read in place, never changed)", "date": None,
        "measures": (n.get("about") if n.get("available") else n.get("reason")) or "",
        "instances": [], "headline": (
            f"The overall leader is {n['leader']['algorithm']} (mean rank {n['leader']['mean_rank']}, first in "
            f"{n['leader']['wins']} of {n['leader']['groups']} groups)." if n.get("available") and n.get("leader")
            else "Not available here."),
        "caveats": ["None of its 18 algorithms is one of these packers, so it is context for a family, never "
                    "evidence for a packer here.",
                    "Free-standing packing (no container) scored by density, not packing inside a CubeSat frame."]})
    return out


def catalog(run_id: str | None = None) -> C.ListPackersOut:
    v3, v4, n = v3_evidence(), v4_evidence(), nesting_evidence()
    run = this_run(run_id) if run_id else {}
    rows = []
    for pk in ORDER:
        t = TEXT[pk]
        ev = []
        if pk in v3:
            ev.append(C.PackerEvidence(source="v3-benchmark", sentence=_v3_sentence(pk, v3[pk]), numbers=v3[pk]))
        else:
            ev.append(C.PackerEvidence(source="v3-benchmark", sentence="Not one of the packer benchmark's variants.",
                                       numbers={}))
        if pk in v4:
            ev.append(C.PackerEvidence(source="v4-briefs", sentence=_v4_sentence(pk, v4[pk]), numbers=v4[pk]))
        elif pk in C.PACKERS:
            ev.append(C.PackerEvidence(source="v4-briefs", sentence="Not run in the brief benchmark yet (only the "
                                                                    "builder and the search were).", numbers={}))
        ns = _nesting_sentence(pk, n)
        if ns:
            algo = NESTING_RELATIVE[pk][0]
            ev.append(C.PackerEvidence(source="nesting-benchmark", sentence=ns,
                                       numbers={"relative": algo, **(n["relatives"].get(algo) or {})}))
        if pk in run:
            ev.append(C.PackerEvidence(source="this-run", sentence=_run_sentence(pk, run[pk]), numbers=run[pk]))
        rows.append(C.PackerInfo(id=pk, name=kind(pk), algorithm=ALGORITHMS[pk], family=t["family"], how=t["how"],
                                 good_at=t["good"],
                                 bad_at=t["bad"], runs_in_v4=pk in C.PACKERS, why_not=WHY_NOT.get(pk),
                                 default=pk in ("V1", "V4"), evidence=ev))
    return C.ListPackersOut(run_id=run_id, packers=rows, default=["V1", "V4"],
                            default_reason=C.DefaultReason(**default_reason()), sources=_sources(),
                            certifier=("Only the deterministic certifier certifies a layout, whichever packer made "
                                       "it; a packer's benchmark rank is never a verdict."))


def how(pk: str) -> str:
    """What the packer does, for steps.json's search.how: its plain name, the internal one in parentheses as the two
    defaults' own sentences have it (engine.steps.PACKER_HOW), then the catalog's sentences."""
    t = TEXT.get(pk)
    return f"The {kind(pk)} packer (internally {pk}, {ALGORITHMS[pk]}). {t['how']}" if t else ""


# ============================================================================================ the agent's summary
def summary(run_id: str | None = None, packer: str | None = None) -> C.ListPackersSummaryOut:
    """The catalog cut to what an agent reads at once (a few thousand characters, not the full evidence): per packer
    its plain name, one sentence, whether it runs here, the packer benchmark's mean rank with its spread, and how it
    did in the run. With `packer`, that packer's line and all its evidence (`full`)."""
    full = catalog(run_id)
    if packer is not None and packer not in ORDER:
        from .service.errors import ServiceError
        raise ServiceError("invalid_argument", f"There is no packer {packer!r}.", valid_values=list(ORDER))
    rows = []
    for p in full.packers:
        if packer is not None and p.id != packer:
            continue
        v3 = next((e.numbers for e in p.evidence if e.source == "v3-benchmark" and e.numbers), None)
        here = next((e.sentence for e in p.evidence if e.source == "this-run"), None)
        bench = (f"Mean rank {r2(v3['mean_rank'])} of {v3['of']} in the packer benchmark (middle half "
                 f"{v3['rank_q1']:g} to {v3['rank_q3']:g}, first in {v3['wins']} of {v3['blocks']} blocks), "
                 + ("also run inside a CubeSat frame." if "i2" in v3 else "never run inside a CubeSat frame.")
                 if v3 else "Not in the packer benchmark.")
        rows.append(C.PackerLine(id=p.id, name=p.name, algorithm=p.algorithm, how=KINDS[p.id][1],
                                 runs_in_v4=p.runs_in_v4, default=p.default,
                                 why_not=_first(p.why_not) if p.why_not else None, benchmark=bench, this_run=here))
    said = kinds_said(full.default)
    return C.ListPackersSummaryOut(
        run_id=run_id, detail="one" if packer else "summary", packers=rows,
        full=next((p for p in full.packers if p.id == packer), None) if packer else None, default=full.default,
        default_reason=(f"{said[0].upper()}{said[1:]} run by default. No recorded decision gives the reason; this one "
                        f"is {full.default_reason.basis}. " + full.default_reason.summary + " "
                        + full.default_reason.numbers),
        sources=[f"{s.label} ({s.file}" + (f", {s.date}" if s.date else "") + f"). {s.headline}"
                 for s in full.sources],
        ties=("The top three by mean rank (the trade-off search, the relay and the search) are not shown apart; the "
              "pairwise tests against the relay were mostly inconclusive. Say so when you compare them."),
        certifier=full.certifier,
        more=("This is the whole entry for that packer." if packer else
              "Call list_packers with packer set to one id (e.g. V9) for that packer's full evidence: every benchmark "
              "with its spread, and the run when run_id is given."))


def _first(text: str) -> str:
    """The first sentence."""
    i = text.find(". ")
    return text if i < 0 else text[:i + 1]


def _summary_reason() -> str:
    """The inferred reason in two plain sentences; the numbers are in `numbers`, one click away."""
    return (f"{_frame_plain()[:-1].replace('the search', 'the Search').replace('the relay', 'the Relay')}, and the "
            "Builder is the simple baseline that shows what a search adds. The Trade-off search ranks best without a "
            "frame but was never tried inside one.")
