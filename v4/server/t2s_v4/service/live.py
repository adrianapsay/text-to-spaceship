"""Read the live packing lines of one variant (t2s-live-steps/1) for GET /api/v4/runs/{run}/variants/{vid}/live, and
the recent runs for GET /api/v4/runs.

The pool worker appends the lines (engine.live); this only reads them. `done` is true once the variant has its final
record (done, timed out or failed); the worker writes its final line before it returns, so a reader that sees done
has every line. After done the variant's steps (get_steps) are the authority; the live file stays as it is.
"""
from __future__ import annotations

import json
import time

from .. import paths
from ..runs import RunDir
from .core import LIVE_FILE
from .errors import ServiceError

FINAL = ("done", "timed_out", "failed")
MAX_WAIT_S = 30.0


def _lines(path, since_k: int) -> list[dict]:
    if not path.is_file():
        return []
    out = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            if not raw.endswith("\n"):          # a line still being written
                break
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if isinstance(d, dict) and isinstance(d.get("k"), int) and d["k"] > since_k:
                out.append(d)
    return out


def read_live(run_id: str, variant_id: str, since_k: int = 0, wait_s: float = 0.0) -> dict:
    """{items: lines with k > since_k, done}. Long-polls up to wait_s (at most 30 s) while there is nothing new and
    the variant is not done."""
    try:
        rd = RunDir(run_id)
    except ValueError:
        raise ServiceError("unknown_run", f"There is no run {run_id!r}.") from None
    if not rd.exists():
        raise ServiceError("unknown_run", f"There is no run {run_id!r}.")
    try:
        vdir = rd.variant_dir(variant_id)
    except ValueError:
        raise ServiceError("unknown_variant", f"Run {run_id} has no variant {variant_id!r}.", rd.variant_ids()) from None
    if not (vdir / "variant.json").is_file():
        raise ServiceError("unknown_variant", f"Run {run_id} has no variant {variant_id!r}.", rd.variant_ids())
    since_k = max(0, int(since_k or 0))
    deadline = time.monotonic() + max(0.0, min(float(wait_s or 0.0), MAX_WAIT_S))
    while True:
        try:
            done = rd.read_variant(variant_id).status in FINAL     # read before the lines: done means all are there
        except (OSError, ValueError):
            done = False                                           # being rewritten this instant
        items = _lines(vdir / LIVE_FILE, since_k)
        if items or done or time.monotonic() >= deadline:
            return {"items": items, "done": done}
        time.sleep(0.2)


def read_runs(limit: int = 20) -> dict:
    """{runs: [{run_id, title, status, started_at, form_factor}]}, newest first, for the waiting screen's recent runs
    (GET /api/v4/runs). Run ids start with their creation time, so the newest folders are read first; a folder whose
    run.json cannot be read is skipped."""
    limit = max(1, min(int(limit), 200))
    d = paths.runs_dir()
    if not d.is_dir():
        return {"runs": []}
    out = []
    for name in sorted((p.name for p in d.iterdir() if (p / "run.json").is_file()), reverse=True):
        try:
            run = RunDir(name).read_run()
        except (OSError, ValueError):
            continue
        title = run.brief.get("title") if isinstance(run.brief, dict) else None
        out.append((run.created_at, {"run_id": run.run_id, "title": title, "status": run.status,
                                     "started_at": run.created_at.isoformat(), "form_factor": run.form_factor}))
        if len(out) >= limit * 2:      # enough to sort by created_at and cut
            break
    out.sort(key=lambda r: r[0], reverse=True)
    return {"runs": [r for _, r in out[:limit]]}
