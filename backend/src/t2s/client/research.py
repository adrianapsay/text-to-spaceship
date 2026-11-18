"""Dadmehr's research data, read in place and never changed: his offline nesting benchmark and his satellite parts
library. The MCP server and the CLI call these; the app does not need to be running.

Both live on his branches, checked out next to this repository (git worktree), so they stay out of this branch and
`git pull` in those folders brings his updates:

    git worktree add ../t2s-nesting-bench dadmehr_nesting_benchmarking      (or set T2S_NESTING_BENCH)
    git worktree add ../t2s-satellite-parts dadmehr_real_parts_database     (or set T2S_SATELLITE_PARTS)

The nesting benchmark is not the app's Benchmarks page: it packs random part sets with 18 algorithms in its own
Python bench and scores volume density, where the app races its own optimisers on length used, balance and inertia.
The parts library (436 parts) is not the Builder's catalog (70 parts) either.
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

from .core import T2SError

REPO = Path(__file__).resolve().parents[4]
BENCH_ENV, PARTS_ENV = "T2S_NESTING_BENCH", "T2S_SATELLITE_PARTS"

BENCH_ABOUT = (
    "Dadmehr's offline nesting benchmark (branch dadmehr_nesting_benchmarking). For each part category and part count "
    "k it packs n random part sets with every algorithm, free-standing (no container). score is the mean density, "
    "parts volume / bounding-box volume, with invalid packings counted as 0: higher is better. ci99 is its 99% "
    "confidence interval; an algorithm whose interval reaches the leader's is not shown to be worse "
    "(tied_with_leader). aspect_ratio is the box's longest / shortest side; com_offset_pct is the centre of mass's "
    "distance from the box centre, as % of the box diagonal; min_gap_mm is the smallest gap between parts (clearance "
    "0.5 mm); seconds is the time per packing. This is not the app's Benchmarks page, which races the app's own "
    "optimisers inside a CubeSat envelope.")
PARTS_ABOUT = (
    "Dadmehr's satellite parts library (branch dadmehr_real_parts_database): 436 parts with simple watertight "
    "geometry (STEP and STL) and a record per part. source_type says where the numbers come from: datasheet (the "
    "maker's datasheet), standard (a published standard, e.g. fasteners), derived (computed from other published "
    "values) or unverified (estimated; check before relying on it). Separate from the Builder's 70-part catalog: "
    "these parts cannot be put in a Builder slot.")


def _f(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def _num(v: float | None, digits: int = 4) -> float | None:
    return None if v is None else round(v, digits)


class Research:
    def __init__(self, bench_dir: str | Path | None = None, parts_dir: str | Path | None = None):
        self.bench = Path(bench_dir or os.environ.get(BENCH_ENV) or REPO.parent / "t2s-nesting-bench" / "nesting_bench")
        self.parts = Path(parts_dir or os.environ.get(PARTS_ENV) or REPO.parent / "t2s-satellite-parts" / "satellite_parts")

    # ------------------------------------------------------------------------------------------- files
    @staticmethod
    def _need(folder: Path, marker: str, what: str, sub: str, branch: str, worktree: str, env: str) -> Path:
        path = folder / marker
        if not path.is_file():
            raise T2SError(
                f"Dadmehr's {what} is not where it was looked for ({path}). From this repository run "
                f"`git fetch origin && git worktree add ../{worktree} {branch}`, or set {env} to the {sub} folder "
                f"of a checkout of {branch}.")
        return path

    def _bench_file(self, name: str) -> Path:
        return self._need(self.bench, name, "nesting benchmark", "nesting_bench", "dadmehr_nesting_benchmarking",
                          "t2s-nesting-bench", BENCH_ENV)

    def _parts_file(self, name: str) -> Path:
        return self._need(self.parts, name, "parts library", "satellite_parts", "dadmehr_real_parts_database",
                          "t2s-satellite-parts", PARTS_ENV)

    def _leaderboard(self) -> list[dict]:
        with self._bench_file("results/leaderboard.csv").open(encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def _cards(self) -> dict:
        path = self.bench / "results" / "algorithm_cards" / "cards.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    # ------------------------------------------------------------------------------------------- nesting
    def nesting_benchmark(self, dataset: str | None = None, k: int | None = None, algorithm: str | None = None,
                          top: int = 5, order_study: bool = False) -> dict:
        """Who packs densest. With no filter: every algorithm's mean rank and wins over all categories and k.
        dataset / k narrow it to those groups (top N each, plus `algorithm` wherever it ranks); algorithm alone
        also returns its explanation card."""
        rows = self._leaderboard()
        cards = self._cards()
        datasets = sorted({r["dataset"] for r in rows})
        ks = sorted({int(r["k"]) for r in rows})
        algos = sorted({r["algorithm"] for r in rows})
        if dataset and dataset not in datasets:
            raise T2SError(f"No category {dataset!r} in the benchmark. Categories: {', '.join(datasets)}.")
        if k is not None and k not in ks:
            raise T2SError(f"No results for k = {k}. Part counts: {', '.join(map(str, ks))}.")
        if algorithm and algorithm not in algos and algorithm not in cards:
            raise T2SError(f"No algorithm {algorithm!r}. Algorithms: {', '.join(algos)}.")

        groups: dict[tuple[str, int], list[dict]] = {}
        for r in rows:
            groups.setdefault((r["dataset"], int(r["k"])), []).append(r)
        for g in groups.values():
            g.sort(key=lambda r: int(r["rank"]))

        overall: dict[str, dict] = {}
        for g in groups.values():
            for r in g:
                o = overall.setdefault(r["algorithm"], {"algorithm": r["algorithm"], "ranks": [], "wins": 0, "scores": []})
                o["ranks"].append(int(r["rank"]))
                o["scores"].append(_f(r["score"]) or 0.0)
                o["wins"] += int(r["rank"]) == 1
        summary = sorted(({
            "algorithm": o["algorithm"],
            "family": (cards.get(o["algorithm"]) or {}).get("family"),
            "mean_rank": round(sum(o["ranks"]) / len(o["ranks"]), 2),
            "wins": o["wins"],
            "groups": len(o["ranks"]),
            "mean_score": round(sum(o["scores"]) / len(o["scores"]), 4),
        } for o in overall.values()), key=lambda x: x["mean_rank"])

        out: dict[str, Any] = {"about": BENCH_ABOUT, "categories": datasets, "part_counts": ks,
                               "groups_ranked": len(groups)}
        filtered = dataset is not None or k is not None
        if not filtered and not algorithm:
            out["overall"] = summary
        if algorithm and not filtered:
            # one line per group: where it ranks and who leads
            out["by_group"] = []
            for (ds, kk), g in sorted(groups.items()):
                mine = next((r for r in g if r["algorithm"] == algorithm), None)
                if mine is None:
                    out["by_group"].append({"category": ds, "k": kk, "rank": None, "note": "not run here"})
                    continue
                row = self._row(mine, _f(g[0]["ci99_low"]))
                out["by_group"].append({"category": ds, "k": kk, "rank": row["rank"], "of": len(g),
                                        "score": row["score"], "ci99": row["ci99"],
                                        "leader": g[0]["algorithm"], "leader_score": _num(_f(g[0]["score"])),
                                        "tied_with_leader": row["tied_with_leader"], "seconds": row["seconds"]})
        if filtered:
            picked = []
            for (ds, kk), g in sorted(groups.items()):
                if (dataset and ds != dataset) or (k is not None and kk != k):
                    continue
                lead = g[0]
                lead_low = _f(lead["ci99_low"])
                shown = g[:top] + [r for r in g[top:] if r["algorithm"] == algorithm]
                picked.append({"category": ds, "k": kk, "algorithms_ranked": len(g),
                               "ranking": [self._row(r, lead_low) for r in shown]})
            out["groups"] = picked
        if algorithm:
            card = {key: v for key, v in (cards.get(algorithm) or {}).items() if key != "image"}
            out["algorithm"] = {"name": algorithm, **card,
                                **next(({"overall": s} for s in summary if s["algorithm"] == algorithm), {})}
        if order_study:
            path = self.bench / "results" / "order_findings.md"
            out["order_study"] = path.read_text(encoding="utf-8") if path.is_file() else "No order study in the folder."
        return out

    @staticmethod
    def _row(r: dict, lead_low: float | None) -> dict:
        high = _f(r["ci99_high"])
        return {
            "rank": int(r["rank"]), "algorithm": r["algorithm"], "score": _num(_f(r["score"])),
            "ci99": [_num(_f(r["ci99_low"])), _num(high)], "tied_with_leader": int(r["rank"]) > 1 and (
                high is not None and lead_low is not None and high >= lead_low),
            "trials": int(r["n"]), "aspect_ratio": _num(_f(r["aspect_ratio"]), 3),
            "com_offset_pct": _num(_f(r["com_offset_pct"]), 2), "min_gap_mm": _num(_f(r["min_gap_mm"]), 3),
            "seconds": _num(_f(r["seconds"]), 3),
        }

    # ------------------------------------------------------------------------------------------- parts
    def _catalog(self) -> list[dict]:
        with self._parts_file("catalog.csv").open(encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def search_parts(self, text: str | None = None, category: str | None = None, max_mass_g: float | None = None,
                     fits_within_mm: list[float] | None = None, source_type: str | None = None,
                     limit: int = 25) -> dict:
        """Parts whose words all match `text` (name, vendor, model, subcategory, id), in a category, at most
        max_mass_g, fitting a box fits_within_mm=[x, y, z] in some axis-aligned orientation, from a source_type."""
        rows = self._catalog()
        cats = sorted({r["category"] for r in rows})
        if category and category not in cats:
            raise T2SError(f"No category {category!r}. Categories: {', '.join(cats)}.")
        words = (text or "").lower().split()
        box = sorted(fits_within_mm) if fits_within_mm else None
        if box is not None and len(box) != 3:
            raise T2SError("fits_within_mm takes three numbers, x, y and z in mm.")
        hits = []
        for r in rows:
            hay = " ".join(r.get(c) or "" for c in ("id", "name", "vendor", "model", "subcategory")).lower()
            if any(w not in hay for w in words):
                continue
            if category and r["category"] != category:
                continue
            if source_type and r["source_type"] != source_type:
                continue
            mass = _f(r["mass_g"])
            if max_mass_g is not None and (mass is None or mass > max_mass_g):
                continue
            size = [_f(r[c]) for c in ("x_mm", "y_mm", "z_mm")]
            if box is not None and (None in size or any(s > b for s, b in zip(sorted(size), box, strict=True))):
                continue
            hits.append({"id": r["id"], "name": r["name"], "category": r["category"],
                         "subcategory": r["subcategory"], "vendor": r["vendor"], "size_mm": size, "mass_g": mass,
                         "source_type": r["source_type"], "status": r["status"]})
        hits.sort(key=lambda h: (h["category"], h["mass_g"] if h["mass_g"] is not None else 1e12))
        out: dict[str, Any] = {"about": PARTS_ABOUT, "matches": len(hits), "parts": hits[:limit]}
        if len(hits) > limit:
            out["note"] = f"Showing {limit} of {len(hits)}, lightest first in each category. Narrow the search."
        if not (words or category or max_mass_g or box or source_type):
            out["categories"] = {c: sum(1 for r in rows if r["category"] == c) for c in cats}
        return out

    def part(self, part_id: str) -> dict:
        """One part's full record (mass, size, electrical, thermal, interfaces, sources) and its files."""
        row = next((r for r in self._catalog() if r["id"] == part_id), None)
        if row is None:
            raise T2SError(f"No part {part_id!r} in the parts library. Find ids with search_parts_library.")
        folder = self.parts / row["category"] / part_id
        rec = json.loads((folder / "part.json").read_text(encoding="utf-8"))
        rec.pop("reference_images", None)
        rec["folder"] = str(folder)
        return rec
