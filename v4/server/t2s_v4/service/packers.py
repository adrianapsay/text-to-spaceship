"""list_packers: the packers as data (t2s_v4.packers), read-only. With run_id, also how each packer did there.

detail "full" (the default; REST and the browser) answers ListPackersOut. An agent reads "summary" (the MCP tool's
answer, ListPackersSummaryOut: one line per packer, a few thousand characters), with `packer` that packer in full, as
get_steps answers agents a summary rather than the whole record."""
from __future__ import annotations

from .. import contract as C
from .. import packers as P
from .core import _rd


def list_packers(inp: C.ListPackersIn) -> C.ListPackersOut | C.ListPackersSummaryOut:
    if inp.run_id is not None:
        _rd(inp.run_id)          # unknown_run, with the known runs, before anything is read
    if inp.detail == "summary" or inp.packer is not None:
        return P.summary(inp.run_id, inp.packer)
    return P.catalog(inp.run_id)


def recommend_packers(inp: C.RecommendPackersIn) -> C.RecommendPackersOut:
    """Which packers to run for a brief or after a run, in goals, with the evidence and at most one question for the
    user (t2s_v4.guidance). Read-only: nothing is packed."""
    from .. import guidance
    return guidance.recommend(inp)
