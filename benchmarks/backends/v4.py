"""V4 adapter: calls the V4 service functions in process (the same functions REST, MCP and the CLI use).

No LLM: the deterministic rules proposer takes the brief's catalog parts and, for a subsystem the brief requires but
names no part for, V3's Builder picks (called in process, as V3 fills a design); V4 packs them with V1 and V4 packers
x seeds 1-3 at the brief's size in the form-factor process pools, with V3's coordinator Stage 2 model; and V4's
certifier checks every variant (Stage 2 VALIDATED, ENGINEERING-CONSTRAINED, relaxed=False). This adapter reports the
checks of the best variant (certified first, then the most checks passed, then fill) as the runner's CheckResults; the
runner's score() makes the final certified call, the same gate `certify_layout` uses. Nothing here applies a rule of
its own.

Which failures are conclusive ("no") and which are "not found" comes from V4's certifier (CheckResult.conclusive):
  conclusive      form_factor, container; max_mass_kg when the brief's own parts and the lightest frame are already over the
                  limit; layout_validated and all_parts_placed when a sound fit test shows no layout of the brief's
                  own packed parts exists (a part that fits the Stage 2 room in no orientation, or more volume than
                  the room)
  inconclusive    everything else: layout-dependent checks (the search found none), and required_parts,
                  required_subsystems and a mass over the limit only because of parts the proposer chose
An infeasible brief therefore counts as correctly rejected only through a conclusive failure.

Unsupported (reported with V4's reason, never as a design failure): library parts, 1U to 2U sizes, and catalog
parts with no published full size. User STL parts are run (their own mesh, with the mass the brief gives).
A brief with a custom container (category custom_container) runs in that plain box: exactly its own parts, no
Builder fill, V3's packers and collision certifier without the Stage 2 frame model, and the `container` check in
place of form_factor (engine/container.py).

Reads only: V4 writes under T2S_V4_DATA (default v4/data); V3's data/ and HTTP API are never touched.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from ..brief import Brief
from .base import BriefTimeout, CheckResult, Outcome

_REPO = Path(__file__).resolve().parents[2]
for _p in (_REPO / "v4" / "server", _REPO, _REPO / "backend" / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

MODEL = "none (V4 rules proposer with V3 Builder fill, deterministic packers)"
CONCLUSIVE = {"form_factor", "container"}   # used only when the certifier does not say (feedback "plain")
POLL_S = 5.0
# Why an inconclusive failure is not a "no", as the summary table prints it: "(inconclusive: <reason>)".
SEARCH = "search found none"
REASONS = {"layout_validated": SEARCH, "engineering_violations": SEARCH, "all_parts_placed": SEARCH,
           "com_offset_max_mm": SEARCH, "min_clearance_mm": SEARCH,
           "required_parts": "the proposer's parts", "required_subsystems": "the proposer's parts",
           "max_mass_kg": "the proposer's parts or unpublished masses"}


class V4Backend:
    name = "v4"
    version = "t2s_v4 (rules proposer with V3 Builder fill, in-process service)"
    model = MODEL

    def __init__(self, budget_evals: int = 2000, wall_limit_s: float = 120.0, feedback: str = "structured"):
        self.budget_evals = budget_evals
        self.wall_limit_s = wall_limit_s
        self.feedback = feedback

    def describe(self) -> dict:
        from t2s_v4 import paths
        return {"name": self.name, "version": self.version, "model": self.model, "llm": False,
                "budget_evals": self.budget_evals, "wall_limit_s": self.wall_limit_s, "feedback": self.feedback,
                "proposer": "rules (brief catalog parts, V3 Builder fill; deterministic)", "packers": ["V1", "V4"],
                "seeds": [1, 2, 3], "stage2_model": "V3 coordinator defaults (service.context.build_context)",
                "transport": "t2s_v4.service in process", "data_dir": str(paths.data_dir())}

    def preflight(self) -> dict:
        from t2s_v4 import paths
        return {"data_dir": str(paths.data_dir())}

    @staticmethod
    def _conclusive(check: str, passed: bool, stated: bool | None = None) -> bool:
        """A passed check, or a failure the certifier marked conclusive (CONCLUSIVE when it did not say)."""
        if passed:
            return True
        return bool(stated) if stated is not None else check in CONCLUSIVE

    @staticmethod
    def best_row(rows: list[dict]) -> dict | None:
        """The variant to report: certified first, then the most checks passed, then fill, then variant id (V4's own
        ranking, contract.rank_key), among variants that produced a layout."""
        done = [r for r in rows if r["status"] == "done"]
        return min(done, key=lambda r: (not r["certified"], -(r["checks_passed"] or 0),
                                        -(r["fill_pct"] if r["fill_pct"] is not None else -1.0), r["variant_id"]),
                   default=None)

    def run_brief(self, brief: Brief, deadline: float | None) -> Outcome:
        from t2s_v4 import service

        out = Outcome(model=self.model)
        raw = brief.model_dump(mode="json")
        v = service.call("validate_brief", {"brief": raw})
        if "error" in v:
            out.error = f"validate_brief: {v['error']['message']}"
            return out
        if not v["ok"]:
            out.error = "invalid brief: " + "; ".join(f"{e['path']}: {e['message']}" for e in v["errors"])
            return out
        if v.get("unsupported_reason"):
            out.unsupported_reason = v["unsupported_reason"]
            return out

        wall = self.wall_limit_s
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                raise BriefTimeout("deadline passed before the run started")
            wall = max(5.0, min(wall, left / 3))
        t0 = time.monotonic()
        s = service.call("start_run", {"brief": raw, "budget_evals": self.budget_evals, "wall_limit_s": wall,
                                       "feedback": self.feedback})
        if "error" in s:
            if s["error"]["code"] == "unsupported_brief":
                out.unsupported_reason = s["error"]["message"]
            else:
                out.error = f"start_run: {s['error']['message']}"
            return out
        run_id = s["run_id"]
        out.info.update({"run_id": run_id, "brief_sha256": v.get("brief_sha256")})

        since = None
        while True:
            g = service.call("get_run", {"run_id": run_id, "since_seq": since, "wait_s": POLL_S})
            if "error" in g:
                out.error = f"get_run: {g['error']['message']}"
                return out
            since = g["last_seq"]
            if g["status"] in ("done", "failed"):
                break
            if deadline is not None and time.monotonic() > deadline:
                raise BriefTimeout(f"run {run_id} still {g['status']} at the brief deadline")
        out.info["run_wall_s"] = round(time.monotonic() - t0, 2)

        cmp_ = service.call("compare_variants", {"run_id": run_id})
        if "error" in cmp_:
            out.error = f"compare_variants: {cmp_['error']['message']}"
            return out
        rows = cmp_["rows"]
        out.iterations = len(rows)
        out.info["variants"] = [{k: r.get(k) for k in ("variant_id", "status", "certified", "checks_passed",
                                                       "checks_total", "fill_pct", "mass_kg", "com_offset_mm")}
                                for r in rows]
        out.info["verdict"] = g["verdict"]
        out.info["best_variant_id"] = g.get("best_variant_id")
        run = service.call("get_run", {"run_id": run_id})
        out.info["events"] = run.get("last_seq")
        best = self.best_row(rows)
        if best is None:
            states = ", ".join(sorted({r["status"] for r in rows})) or "none"
            out.checks.append(CheckResult("layout_validated", False,
                                          f"no variant produced a layout (statuses: {states}); a search that found "
                                          "nothing is not proof that none exists", conclusive=False,
                                          inconclusive_reason=SEARCH))
            return out
        c = service.call("certify_layout", {"run_id": run_id, "variant_id": best["variant_id"]})
        if "error" in c:
            out.error = f"certify_layout: {c['error']['message']}"
            return out
        out.info["reported_variant_id"] = best["variant_id"]
        out.info["reported_variant_packer"] = best["packer"]
        out.info["service_certified"] = c["certified"]
        for ck in c["checks"]:
            concl = self._conclusive(ck["check"], ck["passed"], ck.get("conclusive"))
            out.checks.append(CheckResult(ck["check"], ck["passed"], ck["sentence"], measured=ck.get("measured"),
                                          limit=ck.get("limit"), conclusive=concl,
                                          inconclusive_reason=None if concl else REASONS.get(ck["check"]),
                                          applies=ck.get("applies") is not False))
        return out
