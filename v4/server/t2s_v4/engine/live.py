"""Live packing lines (contract t2s-live-steps/1): the best layout so far, written while a variant packs.

The worker's search recorder (engine.steps.recording) hands every improvement of the best candidate to a LiveWriter,
which appends one JSON line to <run>/variants/<vid>/steps.live.jsonl:

    {"k", "evals", "evals_budget", "placed", "total", "placements", "unplaced", "moved", "note"}

`placements` go through worker.layout_rows and certify.placements_from, the two functions the final layout and
steps.json use, so a line has the variant's own Placement shape and the last line equals the stored final layout.
Lines are throttled to one per MIN_INTERVAL_S (at most about 5 a second): the first improvement is written at once,
a later one waits until the interval has passed (checked on every evaluation, so it is never held back long), and
`close(final=True)` writes the final best if it is still waiting. The writer counts the seconds it spends
(`write_s`) so the cost against the search can be reported.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

MIN_INTERVAL_S = 0.2
SCHEMA = "t2s-live-steps/1"


def _n(k: int, one: str, many: str | None = None) -> str:
    return f"{k} {one if k == 1 else (many or one + 's')}"


class LiveWriter:
    def __init__(self, path: str | Path, recs: dict, budget_evals: float, interval_s: float = MIN_INTERVAL_S):
        from .certify import placements_from      # imported once per writer (a pool worker keeps the module)
        self._placements_from = placements_from
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "w", encoding="utf-8")      # a fresh file per pack
        self.recs = recs
        self.total = len(recs)
        self.budget = float(budget_evals)
        self.interval_s = float(interval_s)
        self.k = 0
        self.pending = None
        self._last_t = float("-inf")
        self._prev_boxes: dict = {}
        self._prev_g: float | None = None
        self._clean_seen = False
        self.write_s = 0.0
        self.seen = 0
        self.broken: str | None = None

    # ------------------------------------------------------------------------------------------- recorder hooks
    def improved(self, imp) -> None:
        """A new best candidate (an engine.steps.Improvement)."""
        self.seen += 1
        self.pending = imp
        self.tick()

    def tick(self) -> None:
        """Called on every evaluation while an improvement waits: write it once the interval has passed."""
        if self.pending is None:
            return
        now = time.monotonic()
        if now - self._last_t < self.interval_s:
            return
        self._last_t = now
        imp, self.pending = self.pending, None
        self._write(imp)

    def close(self, final: bool = True) -> None:
        if self._fh is None:
            return
        try:
            if final and self.pending is not None:
                imp, self.pending = self.pending, None
                self._write(imp)
        finally:
            self._fh.close()
            self._fh = None

    # ------------------------------------------------------------------------------------------- one line
    def _write(self, imp) -> None:
        """One line; a failure to write (a full disk, say) stops the live lines, never the search."""
        if self._fh is None or self.broken:
            return
        try:
            self._line(imp)
        except Exception as exc:  # noqa: BLE001 - watching must not break packing
            self.broken = f"{type(exc).__name__}: {exc}"

    def _line(self, imp) -> None:
        from .worker import layout_rows
        t0 = time.perf_counter()
        rows, world = layout_rows(self.recs, imp.poses, imp.pad_orients)
        pls = [p.model_dump(mode="json") for p in self._placements_from(rows, world)]
        boxes = {p["part_id"]: (p["world_min_mm"], p["world_max_mm"]) for p in pls}
        moved = [pid for pid, b in boxes.items() if self._prev_boxes.get(pid) != b]
        self._prev_boxes = boxes
        self.k += 1
        line = {"k": self.k, "evals": int(round(imp.evals)), "evals_budget": int(round(self.budget)),
                "placed": len(pls), "total": self.total, "placements": pls, "unplaced": list(imp.unplaced),
                "moved": moved, "note": self._note(imp, len(pls))}
        self._fh.write(json.dumps(line) + "\n")
        self._fh.flush()
        self.write_s += time.perf_counter() - t0

    def _note(self, imp, placed: int) -> str:
        total = self.total
        if imp.unplaced:
            left = len(imp.unplaced)
            return (f"The best layout so far places {placed} of {total} parts; {_n(left, 'part')} "
                    f"{'is' if left == 1 else 'are'} still left out.")
        problems = []
        if imp.unmounted:
            problems.append(f"{_n(len(imp.unmounted), 'part')} no bracket can hold")
        if imp.overflow_mm and imp.overflow_mm > 0:
            problems.append(f"{imp.overflow_mm:.1f} mm past the end plate")
        g = imp.g if imp.g == imp.g and abs(imp.g) != float("inf") else None
        if problems:
            text = (f"Found a layout with all {total} parts placed; still "
                    + (", ".join(problems[:-1]) + " and " + problems[-1] if len(problems) > 1 else problems[0])
                    + " to fix.")
        elif imp.cv > 0:
            text = (f"Found a layout with all {total} parts placed; the search's own estimate still counts a rule "
                    f"broken (a violation of {imp.cv:.3g}).")
        elif not self._clean_seen or g is None or self._prev_g is None:
            text = (f"Found a layout with all {total} parts placed and no rule broken by the search's own estimate"
                    + (f"; search score {g:.6g} (lower is better)." if g is not None else "."))
        else:
            from .steps import _plain
            text = (f"A better layout; the search score drops by {_plain(self._prev_g - g)} to {g:.6g} (lower is "
                    "better).")
        if not problems and imp.cv <= 0:
            self._clean_seen = True
            self._prev_g = g
        return text
