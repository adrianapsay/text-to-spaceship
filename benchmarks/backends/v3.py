"""V3 adapter: the deterministic baseline. Drives the running V3 app over HTTP through t2s.client.core.T2S.

No LLM: the Builder reads the mission with keyword rules, takes every default, puts the brief's catalog parts in
their slots, and the V2 packer searches for a layout for a fixed time. Each check is computed from data the app
returns (Builder checks and mass budget, the layout's status, violations and metrics).

Flow: start_design -> accept_defaults -> set size and sliders (PATCH /designs/{id}/prefs, an existing endpoint) ->
choose_part per required catalog part -> get_design -> send_to_layout -> select Stage 2 (PUT /api/settings, the
app's own Stage switch; a sent project starts at the idealized Stage 1) -> run_layout -> get_layout.

Only a Stage 2 (ENGINEERING-CONSTRAINED) VALIDATED layout passes layout_validated: Stage 1 checks containment in the
rail envelope only, without the 2 mm walls, 8.5 mm corner rails and 1.2 mm clearances. Parts packed as placeholder
cubes (no published size) fail part_geometry_known, and a mass budget that leaves out parts with no published mass
cannot pass max_mass_kg. Failures that mean "not checked" are marked inconclusive (CheckResult.conclusive=False).

What it cannot express (recorded as unsupported, never as a design failure): library parts, user STL parts,
1U / 1.5U / 2U packing (V3 packs only 3U, 6U and 12U), and two required parts of a kind with no free slot.
The layout tools act on the app's one global project, so briefs must run one at a time.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from ..brief import REPO, Brief, CatalogPart, LibraryPart, UserPart
from .base import (
    ALL_PARTS_PLACED,
    BUILDER_CHECKS,
    BUILDER_HARD_CHECKS,
    COM_OFFSET,
    ENGINEERING_VIOLATIONS,
    FORM_FACTOR,
    LAYOUT_VALIDATED,
    MAX_MASS,
    MIN_CLEARANCE,
    PART_GEOMETRY_KNOWN,
    REQUIRED_PARTS,
    REQUIRED_PARTS_SENT,
    REQUIRED_SUBSYSTEMS,
    SEND_TO_LAYOUT,
    BriefTimeout,
    CheckResult,
    Outcome,
)

_SRC = REPO / "backend" / "src"
if str(_SRC) not in sys.path:                     # same trick as backend/run_cli.py
    sys.path.insert(0, str(_SRC))

MODEL = "none (deterministic V3 baseline)"
PACKED = ("3U", "6U", "12U")                       # backend/src/t2s/builder/analysis/structure.py PACKED_SIZES
STAGE1_ONLY = ("only the idealized Stage 1 layout validated (rail envelope; 2 mm walls, 8.5 mm rails and 1.2 mm "
               "clearances not applied)")
SIZE_U = {"1U": 1, "1.5U": 1.5, "2U": 2, "3U": 3, "6U": 6, "12U": 12}

# Builder slots by subsystem (slot ids from backend/src/t2s/builder/recommend.py SLOTS). A subsystem counts as
# present when at least one of its slots holds a part.
SUBSYSTEM_SLOTS = {
    "payload": ("payload",),
    "adcs": ("adcs", "wheels", "magnetorquer", "star_tracker", "sun_sensor"),
    "power": ("eps", "battery", "solar"),
    "comms": ("radio_ttc", "antenna_ttc", "radio_data", "antenna_data"),
    "obc": ("obc",),
    "gnss": ("gnss",),
    "propulsion": ("propulsion",),
    "structure": ("structure",),
}

# Default slot order per catalog category when a brief names no slot (first free one wins).
CATEGORY_SLOTS = {
    "camera": ("payload",),
    "radio": ("radio_ttc", "radio_data", "payload"),
    "antenna": ("antenna_ttc", "antenna_data"),
}


def slot_categories() -> dict[str, tuple[str, ...]]:
    """slot id -> catalog categories it takes, read from the Builder's own slot table."""
    from t2s.builder.recommend import SLOTS
    return {s.id: tuple(s.categories) for s in SLOTS}


def candidate_slots(category: str, slots: dict[str, tuple[str, ...]]) -> list[str]:
    if category in CATEGORY_SLOTS:
        return [s for s in CATEGORY_SLOTS[category] if category in slots.get(s, ())]
    return [s for s, cats in slots.items() if category in cats]


def plan_slots(parts: list[tuple[CatalogPart, str]], slots: dict[str, tuple[str, ...]]) \
        -> tuple[list[tuple[CatalogPart, str]], str | None]:
    """Assign each (part, category) a slot. Returns (assignments, unsupported reason or None)."""
    used: dict[str, str] = {}
    out: list[tuple[CatalogPart, str]] = []
    for part, cat in parts:
        if part.slot:
            if part.slot not in slots:
                return out, f"{part.catalog_id}: V3 has no slot {part.slot!r} (slots: {', '.join(slots)})"
            if cat not in slots[part.slot]:
                return out, (f"{part.catalog_id} is a {cat}; V3 slot {part.slot!r} takes "
                             f"{', '.join(slots[part.slot])}")
            if part.slot in used:
                return out, f"V3 slot {part.slot!r} holds one part type; both {used[part.slot]} and {part.catalog_id}"
            choice = part.slot
        else:
            free = [s for s in candidate_slots(cat, slots) if s not in used]
            if not free:
                taken = ", ".join(f"{s} ({used[s]})" for s in candidate_slots(cat, slots) if s in used)
                return out, (f"no free V3 slot for {part.catalog_id} ({cat})" + (f"; taken: {taken}" if taken else ""))
            choice = free[0]
        used[choice] = part.catalog_id
        out.append((part, choice))
    return out, None


def unsupported_reason(brief: Brief) -> str | None:
    """Why the V3 adapter cannot express this brief, before touching the app (None when it can)."""
    reasons = []
    lib = [p.library_id for p in brief.required_parts if isinstance(p, LibraryPart)]
    if lib:
        reasons.append(f"library parts ({', '.join(lib)}) cannot go in a V3 Builder slot")
    user = [p.name for p in brief.required_parts if isinstance(p, UserPart)]
    if user:
        reasons.append(f"user STL parts ({', '.join(user)}) are not supported by the V3 adapter")
    if brief.form_factor not in PACKED and brief.form_factor != "choose":
        reasons.append(f"V3 packs only 3U, 6U and 12U; the brief asks for {brief.form_factor}")
    if brief.container is not None:
        reasons.append("V3 packs only CubeSat frames (3U, 6U and 12U); the brief gives a custom container")
    return "; ".join(reasons) or None


def git_version(repo: Path = REPO) -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo, capture_output=True, text=True,
                             timeout=10, check=False).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=repo,
                               capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        return (sha or "unknown") + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class V3Backend:
    name = "v3-http"
    model = MODEL

    def __init__(self, client: Any = None, url: str | None = None, layout_seconds: float = 60.0,
                 slots: dict[str, tuple[str, ...]] | None = None, version: str | None = None):
        if client is None:
            from t2s.client.core import T2S
            client = T2S(url)
        self.t2s = client
        self.layout_seconds = float(layout_seconds)
        self._slots = slots
        self.version = version or f"repo {git_version()}"

    @property
    def slots(self) -> dict[str, tuple[str, ...]]:
        if self._slots is None:
            self._slots = slot_categories()
        return self._slots

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version, "model": self.model,
                "url": getattr(self.t2s, "url", None), "layout_seconds": self.layout_seconds,
                "client": "t2s.client.core.T2S (HTTP)", "llm": False}

    def preflight(self) -> dict:
        """Fail fast when the app is not reachable (raises T2SError with the app's own message)."""
        st = self.t2s.status()
        return {"project_before_run": st.get("project"), "search": st.get("search")}

    # ------------------------------------------------------------------------------------------- run
    def run_brief(self, brief: Brief, deadline: float | None) -> Outcome:
        out = Outcome(model=self.model, iterations=1, tokens=0, cost_usd=0.0)
        reason = unsupported_reason(brief)
        if reason:
            out.iterations = 0
            out.unsupported_reason = reason
            return out
        t, info, checks = self.t2s, out.info, out.checks

        def tick(step: str) -> None:
            info.setdefault("steps", []).append(step)
            if deadline is not None and time.monotonic() > deadline:
                raise BriefTimeout(f"per-brief timeout reached before {step}")

        # ------------------------------------------------ catalog parts -> slots (from the app's catalog)
        tick("catalog")
        catalog_parts = [p for p in brief.required_parts if isinstance(p, CatalogPart)]
        typed = []
        for p in catalog_parts:
            comp = t.component(p.catalog_id)["component"]
            typed.append((p, comp.get("category")))
        assignments, reason = plan_slots(typed, self.slots)
        if reason:
            out.iterations = 0
            out.unsupported_reason = reason
            return out

        # ------------------------------------------------ design
        tick("start_design")
        d = t.start_design(brief.mission_summary, name=f"bench {brief.id}")
        did = d["design_id"]
        info["design_id"] = did
        tick("accept_defaults")
        t.accept_defaults(did)
        prefs = self._prefs_body(brief)
        if prefs:
            tick("prefs")
            t._call("PATCH", f"/api/builder/designs/{did}/prefs", json=prefs)
            info["prefs_sent"] = prefs
        choose_errors = []
        for part, slot in assignments:
            tick(f"choose_part {slot}")
            try:
                t.choose_part(did, slot, part.catalog_id, part.qty)
            except Exception as exc:  # noqa: BLE001 - T2SError carries the app's reason; record any refusal
                choose_errors.append(f"{part.catalog_id} in {slot}: {exc}")
        info["slots_used"] = {part.catalog_id: slot for part, slot in assignments}

        tick("get_design")
        summary = t.design(did)
        all_checks = t.design(did, "checks")["checks"]
        calcs = t.design(did, "calcs")["calcs"]
        # the client's calc summary drops budget.mass's missing_items (parts with no published mass): read them from
        # the raw analysis, so an incomplete sum cannot pass max_mass_kg
        raw = (t._get(f"/api/builder/designs/{did}/analysis").get("calcs") or {})
        raw_rows = raw.values() if isinstance(raw, dict) else raw
        missing_mass = next((list(c.get("missing_items") or []) for c in raw_rows if c.get("id") == "budget.mass"), [])
        calcs = [c | {"missing_items": missing_mass} if c.get("id") == "budget.mass" else c for c in calcs]
        info["mass_not_published"] = missing_mass
        size = summary.get("size")
        info["size"] = size
        info["builder_overall"] = summary.get("overall")
        info["builder_check_counts"] = summary.get("check_counts")
        info["builder_unknown_checks"] = sum(1 for c in all_checks if c.get("status") == "unknown")
        checks += self._design_checks(brief, summary, all_checks, calcs, assignments, choose_errors)

        if size not in PACKED:
            out.unsupported_reason = (f"the V3 Builder chose {size}, which V3 cannot pack (only 3U, 6U and 12U)")
            return out

        # ------------------------------------------------ layout
        tick("send_to_layout")
        try:
            sent = t.send(did)
        except Exception as exc:  # noqa: BLE001 - a refused send is a result (with the app's reason)
            checks.append(CheckResult(SEND_TO_LAYOUT, False, f"the app refused: {exc}"))
            checks += self._layout_not_run(brief, "not run: the design could not be sent to the packer")
            return out
        checks.append(CheckResult(SEND_TO_LAYOUT, True, f"sent as project {sent.get('project')}"))
        info["project"] = sent.get("project")
        info["parts_sent"] = len(sent.get("parts_sent") or [])
        info["not_packed"] = [p.get("name") for p in sent.get("not_packed") or []]
        info["not_enforced_by_optimiser"] = sent.get("not_enforced_by_optimiser") or []
        checks.append(self._sent_check(assignments, sent))
        geo = self._geometry_check(sent)
        checks.append(geo)
        info["placeholder_parts"] = geo.measured or []

        tick("stage 2")
        t._call("PUT", "/api/settings", json={"stage": 2})
        info["layout_stage_requested"] = 2

        tick("run_layout")
        seconds = self.layout_seconds
        if deadline is not None:
            seconds = max(1.0, min(seconds, deadline - time.monotonic() - 30.0))
            if seconds < self.layout_seconds:
                info["layout_seconds_shortened_to"] = round(seconds, 1)
        run = t.run(max_seconds=seconds)
        info["layout_search_s"] = run.get("searched_s")
        info["layout_evaluations"] = run.get("evaluations")
        best = run.get("best")
        tick("get_layout")
        lay = t.layout(best["id"]) if best and best.get("id") else t.layout()
        if lay.get("id") is None:
            checks.append(CheckResult(LAYOUT_VALIDATED, False,
                                      (lay.get("note") or run.get("note") or "no validated layout")
                                      + f" after a {seconds:g} s search (not proven infeasible)", conclusive=False))
            checks += self._layout_not_run(brief, "not measured: no layout", skip_validated=True)
            return out
        info["layout_id"] = lay.get("id")
        info["layout_status"] = lay.get("status")
        info["layout_stage"] = lay.get("stage")
        info["layout_verdict"] = lay.get("verdict")
        info["layout_algorithm"] = lay.get("algorithm")
        m = lay.get("metrics") or {}
        info["layout_metrics"] = {k: m.get(k) for k in ("mass_kg", "com_error_mm", "com_box_ok", "space_used",
                                                         "min_clearance_mm", "parts_placed") if k in m}
        checks += self._layout_checks(brief, lay)
        return out

    # ------------------------------------------------------------------------------------------- pieces
    @staticmethod
    def _prefs_body(brief: Brief) -> dict:
        body: dict[str, Any] = {}
        if brief.form_factor != "choose":
            body["size_u"] = SIZE_U[brief.form_factor]
        if brief.preferences:
            for k, v in brief.preferences.model_dump(exclude={"note"}).items():
                if v is not None:
                    body[k] = v
        return body

    def _design_checks(self, brief: Brief, summary: dict, all_checks: list[dict], calcs: list[dict],
                       assignments: list[tuple[CatalogPart, str]], choose_errors: list[str]) -> list[CheckResult]:
        res: list[CheckResult] = []
        size = summary.get("size")
        if brief.form_factor == "choose":
            res.append(CheckResult(FORM_FACTOR, True, f"the Builder chose {size}", measured=size))
        else:
            res.append(CheckResult(FORM_FACTOR, size == brief.form_factor,
                                   f"design is {size}; the brief asks for {brief.form_factor}",
                                   measured=size, limit=brief.form_factor))

        bad = [c for c in all_checks if c.get("status") == "incompatible"]
        unknown = sum(1 for c in all_checks if c.get("status") == "unknown")
        res.append(CheckResult(
            BUILDER_CHECKS, not bad,
            ("; ".join(f"{c.get('rule')}: {c.get('title')} ({c.get('detail')})" for c in bad) if bad
             else f"no incompatible checks of {len(all_checks)}") + (f"; {unknown} cannot be verified (insufficient "
                                                                     "information)" if unknown else ""),
            measured=len(bad), limit=0))

        fails = summary.get("failures") or []
        res.append(CheckResult(BUILDER_HARD_CHECKS, not fails, "; ".join(fails) if fails else
                               f"no hard failure at {size}"))

        if assignments or choose_errors:
            picks = {p.get("slot"): p for p in summary.get("picks") or []}
            missing = list(choose_errors)
            for part, slot in assignments:
                held = [i for i in (picks.get(slot) or {}).get("parts") or [] if i.get("id") == part.catalog_id]
                qty = sum(int(i.get("qty", 1)) for i in held)
                if qty < part.qty:
                    missing.append(f"{part.catalog_id} x{part.qty} in {slot} (design holds x{qty})")
            res.append(CheckResult(REQUIRED_PARTS, not missing,
                                   "; ".join(missing) if missing else
                                   f"all {len(assignments)} required catalog parts are in the design"))

        if brief.constraints.required_subsystems:
            filled = {p.get("slot") for p in summary.get("picks") or [] if p.get("parts")}
            absent = [s for s in brief.constraints.required_subsystems
                      if not any(slot in filled for slot in SUBSYSTEM_SLOTS[s])]
            res.append(CheckResult(REQUIRED_SUBSYSTEMS, not absent,
                                   f"missing: {', '.join(absent)}" if absent else
                                   f"present: {', '.join(brief.constraints.required_subsystems)}",
                                   measured=sorted(filled), limit=list(brief.constraints.required_subsystems)))

        if brief.constraints.max_mass_kg is not None:
            mass = next((c for c in calcs if c.get("id") == "budget.mass"), None)
            lim = brief.constraints.max_mass_kg
            if mass is None or not isinstance(mass.get("value"), (int, float)):
                res.append(CheckResult(MAX_MASS, False, "cannot compute: the Builder returned no mass budget",
                                       limit=lim, conclusive=False))
            else:
                v = float(mass["value"])
                missing = list(mass.get("missing_items") or [])
                text = (f"Builder mass budget {v:.3f} kg (parts plus harness allowance, before design margin) vs "
                        f"{lim:g} kg limit")
                if v > lim:            # a sum that leaves parts out is a lower bound: over the limit is still over
                    res.append(CheckResult(MAX_MASS, False, text + (f", without {', '.join(missing)} (no published "
                                                                    "mass)" if missing else ""),
                                           measured=round(v, 4), limit=lim))
                elif missing:
                    res.append(CheckResult(MAX_MASS, False, f"cannot verify: no published mass for "
                                                            f"{', '.join(missing)}; {text} without them",
                                           measured=round(v, 4), limit=lim, conclusive=False))
                else:
                    res.append(CheckResult(MAX_MASS, True, text, measured=round(v, 4), limit=lim))
        return res

    @staticmethod
    def _sent_check(assignments: list[tuple[CatalogPart, str]], sent: dict) -> CheckResult:
        reached = {p.get("catalog_id") for p in sent.get("parts_sent") or []}
        reached |= {p.get("catalog_id") for p in sent.get("not_packed") or []}
        lost = [part.catalog_id for part, slot in assignments
                if part.catalog_id not in reached and slot != "structure"]   # the frame is not a packed part
        return CheckResult(REQUIRED_PARTS_SENT, not lost,
                           f"not in the layout hand-off: {', '.join(lost)}" if lost else
                           "every required part was packed or listed as external hardware")

    @staticmethod
    def _geometry_check(sent: dict) -> CheckResult:
        """Parts packed as a placeholder cube (no published size; builder/cad.py PLACEHOLDER_MM) were never really
        fitted, so a layout holding them proves nothing about their fit. The user's own payload block is exempt."""
        seen: dict[str, dict] = {}
        for p in sent.get("parts_sent") or []:
            if p.get("origin") == "placeholder" and p.get("catalog_id") != "user-payload":
                seen.setdefault(p.get("catalog_id") or p.get("name"), p)
        names = [f"{p.get('name') or cid}" + (f" ({p['mass_kg']:g} kg)" if isinstance(p.get("mass_kg"), (int, float))
                                              else "") for cid, p in seen.items()]
        if names:
            return CheckResult(PART_GEOMETRY_KNOWN, False,
                               "cannot verify the fit: no published size, packed as a 20 mm placeholder cube: "
                               + "; ".join(names), measured=list(seen), limit=[], conclusive=False)
        return CheckResult(PART_GEOMETRY_KNOWN, True, "every packed part has a published size", measured=[],
                           limit=[])

    @staticmethod
    def _layout_checks(brief: Brief, lay: dict) -> list[CheckResult]:
        m = lay.get("metrics") or {}
        status, current, stage = lay.get("status"), lay.get("current"), lay.get("stage")
        stage2 = stage == 2
        if status == "VALIDATED" and not stage2:
            res = [CheckResult(LAYOUT_VALIDATED, False, f"layout {lay.get('id')}: {STAGE1_ONLY}",
                               measured=f"{status} (stage {stage})", limit="VALIDATED (stage 2)", conclusive=False)]
        else:
            ok = status == "VALIDATED" and stage2 and current is not False
            res = [CheckResult(LAYOUT_VALIDATED, ok,
                               f"layout {lay.get('id')} is {status} at stage {stage}"
                               + (" (ENGINEERING-CONSTRAINED)" if stage2 else "")
                               + (" (for previous inputs)" if current is False else ""),
                               measured=f"{status} (stage {stage})", limit="VALIDATED (stage 2)",
                               conclusive=ok or (stage2 and current is not False))]
        viol = lay.get("engineering_violations") or []
        if not stage2:
            res.append(CheckResult(ENGINEERING_VIOLATIONS, False, "not checked: Stage 2 did not run",
                                   conclusive=False))
        else:
            res.append(CheckResult(ENGINEERING_VIOLATIONS, not viol, "; ".join(map(str, viol)) if viol else "none",
                                   measured=len(viol), limit=0))
        missing = lay.get("parts_not_placed") or []
        res.append(CheckResult(ALL_PARTS_PLACED, not missing,
                               "; ".join(f"{q.get('name')}: {q.get('reason')}" for q in missing) if missing else
                               f"{lay.get('parts')} parts placed", measured=len(missing), limit=0))
        c = brief.constraints
        if c.com_offset_max_mm is not None:
            v = m.get("com_error_mm")
            if isinstance(v, (int, float)):
                res.append(CheckResult(COM_OFFSET, v <= c.com_offset_max_mm,
                                       f"centre of mass {v:.2f} mm from the target vs {c.com_offset_max_mm:g} mm",
                                       measured=round(float(v), 3), limit=c.com_offset_max_mm))
            else:
                res.append(CheckResult(COM_OFFSET, False, "cannot compute: the layout reports no centre of mass",
                                       limit=c.com_offset_max_mm, conclusive=False))
        if c.min_clearance_mm is not None:
            v = m.get("min_clearance_mm")
            if isinstance(v, (int, float)):
                res.append(CheckResult(MIN_CLEARANCE, v >= c.min_clearance_mm,
                                       f"smallest gap {v:.3f} mm vs {c.min_clearance_mm:g} mm required",
                                       measured=round(float(v), 4), limit=c.min_clearance_mm))
            else:
                res.append(CheckResult(MIN_CLEARANCE, False, "cannot verify: the V3 layout does not report a "
                                                             "minimum clearance", limit=c.min_clearance_mm,
                                       conclusive=False))
        return res

    @staticmethod
    def _layout_not_run(brief: Brief, why: str, skip_validated: bool = False) -> list[CheckResult]:
        names = ([] if skip_validated else [LAYOUT_VALIDATED]) + [ENGINEERING_VIOLATIONS, ALL_PARTS_PLACED]
        if brief.constraints.com_offset_max_mm is not None:
            names.append(COM_OFFSET)
        if brief.constraints.min_clearance_mm is not None:
            names.append(MIN_CLEARANCE)
        return [CheckResult(n, False, why, conclusive=False) for n in names]
