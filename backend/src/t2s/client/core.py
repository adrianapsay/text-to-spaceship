"""The app's REST API as Python calls, with answers short enough for an AI assistant or a terminal.

T2S talks to a running app (run_server.py, default http://127.0.0.1:8768) over HTTP, the same API the browser uses,
so the browser shows whatever T2S changes. The MCP server (mcp_server.py) and the CLI are thin layers over it.

Each method returns a summary, not the raw response: the Builder's analysis alone is ~90 KB. The summaries keep the
values, units, sources and reasons, and drop what only a drawing needs; `detail=` asks for the rest.
"""
from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

import httpx

DEFAULT_URL = "http://127.0.0.1:8768"
B = "/api/builder"
PROBLEM = ("incompatible", "unknown")       # check statuses that need attention ("assumptions" are listed by count)


class T2SError(Exception):
    """A request the app refused or could not answer; the message is the app's own reason."""


class T2S:
    def __init__(self, url: str | None = None, client: httpx.Client | None = None, timeout: float = 120.0):
        self.url = (url or os.environ.get("T2S_URL") or DEFAULT_URL).rstrip("/")
        self.http = client or httpx.Client(base_url=self.url, timeout=timeout)

    # ------------------------------------------------------------------------------------------- HTTP
    def _call(self, method: str, path: str, json: dict | None = None, params: dict | None = None) -> Any:
        try:
            r = self.http.request(method, path, json=json, params=params)
        except httpx.TransportError as exc:
            raise T2SError(f"The app is not running at {self.url}. Start it with ./start.sh "
                           f"(or: cd backend && uv run python run_server.py).") from exc
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = None
            raise T2SError(str(detail or f"{method} {path} failed ({r.status_code})"))
        return r.json()

    def _get(self, path: str, **params) -> Any:
        return self._call("GET", path, params={k: v for k, v in params.items() if v is not None} or None)

    def _post(self, path: str, body: dict | None = None) -> Any:
        return self._call("POST", path, json=body or {})

    # ------------------------------------------------------------------------------------------- app
    def status(self) -> dict:
        """The project the app is working on and where its layout search stands."""
        h = self._get("/api/health")
        p = self._get("/api/project")
        enc = p.get("enclosure") or {}
        return {
            "project": p.get("name"),
            "form_factor": enc.get("form_factor"),
            "envelope_mm": enc.get("size_mm"),
            "parts": len(p.get("parts") or []),
            "parts_left_out": _left_out(p.get("parts") or []),
            "parts_still_analysing": h.get("building", 0),
            "search": h.get("run_status"),
            "evaluations": h.get("evaluations"),
            "layouts_found": h.get("archive"),
            "best_layout_id": h.get("best_id"),
            "progress": _progress(h.get("progress")),
            "browser": self.url,
        }

    # ------------------------------------------------------------------------------------------- Builder
    def designs(self) -> list[dict]:
        out = self._get(f"{B}/designs")["designs"]
        return [{"design_id": d.get("id"), "name": d.get("name"), "updated": d.get("updated")} for d in out]

    def start_design(self, statement: str, name: str | None = None) -> dict:
        body = {"statement": statement} | ({"name": name} if name else {})
        r = self._post(f"{B}/designs", body)
        return {"design_id": r["design"]["id"], "name": r["design"]["name"],
                "understood": r.get("findings") or [], **_questionnaire(r["view"])}

    def answer(self, design_id: str, qid: str, value: Any = None, unknown: bool = False) -> dict:
        r = self._post(f"{B}/designs/{design_id}/answer", {"qid": qid, "value": value, "unknown": unknown})
        return {"design_id": design_id, **_questionnaire(r["view"])}

    def accept_defaults(self, design_id: str) -> dict:
        r = self._post(f"{B}/designs/{design_id}/defaults")
        v = r["view"]
        return {"design_id": design_id, "completeness": v["completeness"],
                "requirements": [_requirement(q) for q in v["requirements"]]}

    def requirements(self, design_id: str) -> dict:
        v = self._get(f"{B}/designs/{design_id}")["view"]
        return {"design_id": design_id, **_questionnaire(v),
                "requirements": [_requirement(q) for q in v["requirements"]]}

    def design(self, design_id: str, detail: str | None = None) -> dict:
        """The architecture as it is now. detail: None (summary), "checks", "calcs", "trade", "slot:<id>"."""
        a = self._get(f"{B}/designs/{design_id}/analysis")
        if detail is None:
            return _design_summary(design_id, a)
        if detail == "checks":
            return {"design_id": design_id, "checks": [_check(c) for c in a.get("checks") or []]}
        if detail == "calcs":
            calcs = a.get("calcs") or {}
            rows = calcs.values() if isinstance(calcs, dict) else calcs
            return {"design_id": design_id, "calcs": [_calc(c) for c in rows]}
        if detail == "trade":
            return {"design_id": design_id, "trade": a.get("trade") or []}
        if detail.startswith("slot:"):
            slot = detail.split(":", 1)[1]
            p = (a.get("picks") or {}).get(slot)
            if p is None:
                raise T2SError(f"no slot {slot!r}; slots are {', '.join(a.get('picks') or {})}")
            return {"design_id": design_id, **_pick(p, full=True)}
        raise T2SError(f"unknown detail {detail!r}: use checks, calcs, trade or slot:<id>")

    def choose_part(self, design_id: str, slot: str, component_id: str | None, qty: int = 1) -> dict:
        self._post(f"{B}/designs/{design_id}/selection", {"slot": slot, "component": component_id, "qty": qty})
        return self.design(design_id)

    def catalog(self, category: str | None = None, text: str | None = None) -> dict:
        r = self._get(f"{B}/catalog", category=category)
        rows = r["components"]
        if text:
            words = text.lower().split()
            rows = [c for c in rows if all(w in _haystack(c) for w in words)]
        return {"categories": r["categories"], "count": len(rows), "components": [_component(c) for c in rows]}

    def component(self, component_id: str) -> dict:
        r = self._get(f"{B}/catalog/{component_id}")
        return {"component": r["component"], "unpublished": r.get("unpublished")}

    def send(self, design_id: str, switch: bool = True) -> dict:
        r = self._post(f"{B}/designs/{design_id}/send", {"switch": switch})
        return {"project": r.get("project"), "switched": r.get("switched"), "size": r.get("size"),
                "parts_sent": [_sent_part(p) for p in r.get("parts") or []],
                "not_packed": r.get("not_packed") or [], "warnings": r.get("warnings") or [],
                "not_enforced_by_optimiser": r.get("unenforced") or [], "disclaimer": r.get("disclaimer")}

    # ------------------------------------------------------------------------------------------- layout
    def run(self, max_seconds: float | None = None, cap_s: float = 300.0, poll_s: float = 2.0,
            on_progress: Callable[[dict], None] | None = None) -> dict:
        """Start (or resume) the layout search, let it run, pause it and return the best layout.

        The search never ends on its own. It runs for the app's recommended minimum for this CubeSat size, or
        max_seconds when given, at most cap_s of search time. Analysing new parts first does not count.
        on_progress gets {searched_s, target_s, status, evaluations, parts_still_analysing} at every poll."""
        h = self._get("/api/health")
        if h.get("run_status") != "SEARCHING":
            self._post("/api/run", {"action": "resume" if h.get("run_status") == "PAUSED" else "start"})
        prog = _progress(self._get("/api/health").get("progress")) or {}
        target = max_seconds if max_seconds is not None else (prog.get("recommended_min_s") or 60.0)
        target = max(1.0, min(float(target), cap_s))
        t0 = time.monotonic()
        start_s = prog.get("elapsed_s") or 0.0
        searched = 0.0
        while True:
            h = self._get("/api/health")
            p = _progress(h.get("progress")) or {}
            searched = (p.get("elapsed_s") or 0.0) - start_s
            if on_progress:
                on_progress({"searched_s": searched, "target_s": target, "status": h.get("run_status"),
                             "evaluations": h.get("evaluations"), "parts_still_analysing": h.get("building", 0)})
            if searched >= target or time.monotonic() - t0 > target + 600:   # 10 min for the parts' analysis
                break
            time.sleep(poll_s)
        self._post("/api/run", {"action": "pause"})
        best = self._get("/api/health").get("best_id")
        return {"searched_s": round(searched, 1), "target_s": target, "evaluations": h.get("evaluations"),
                "layouts_found": h.get("archive"),
                "best": self.layout(best) if best else None,
                "note": None if best else "No valid layout yet: run longer, or check the parts (get_layout lists "
                                          "the least-violating one when the app has it)."}

    def layout(self, layout_id: str | None = None) -> dict:
        if layout_id is None:
            r = self._get("/api/layouts", limit=50)
            layout_id = r.get("best_id")
            if layout_id is None:
                return {"best": None, "layouts": [_layout(e) for e in r.get("layouts", [])[:10]],
                        "note": "No validated layout for the current parts yet."}
        e = self._get(f"/api/layouts/{layout_id}")
        out = _layout(e)
        # the project's parts that this layout does not hold, by name and with the app's reason
        held = set(e.get("part_ids") or [])
        missing = [q for q in self._get("/api/project").get("parts") or [] if q.get("id") not in held]
        if missing:
            out["parts_not_placed"] = [{"name": q.get("name"), "status": q.get("status"),
                                        "reason": q.get("status_detail") or "not in this layout"} for q in missing]
        return out


# =============================================================================================== summaries
def _progress(p: dict | None) -> dict | None:
    if not p:
        return None
    keys = ("status", "elapsed_s", "recommended_min_s", "recommended_note", "best_length_mm", "best_g")
    return {k: p.get(k) for k in keys}


def _question(q: dict | None) -> dict | None:
    if q is None:
        return None
    out = {"qid": q["id"], "prompt": q["prompt"], "kind": q["kind"], "help": q.get("help") or None}
    if q.get("options"):
        out["options"] = [{"value": o["value"], "label": o["label"], "explain": o.get("explain") or None}
                          for o in q["options"]]
    for k in ("unit", "min", "max"):
        if q.get(k) is not None:
            out[k] = q[k]
    out["default"] = q.get("default")
    out["default_why"] = q.get("default_why")
    return out


def _questionnaire(v: dict) -> dict:
    return {"next_question": _question(v.get("next")), "still_open": v.get("pending") or [],
            "completeness": v.get("completeness")}


def _requirement(r: dict) -> dict:
    return {"qid": r.get("qid"), "prompt": r.get("prompt"), "answer": r.get("display"),
            "source": r.get("source"), "why": r.get("answer_why") or r.get("note") or None}


def _item(i: dict) -> dict:
    out = {"id": i.get("id"), "name": f"{i.get('manufacturer', '')} {i.get('product', '')}".strip()}
    if i.get("qty", 1) != 1:
        out["qty"] = i["qty"]
    return out


def _pick(p: dict, full: bool = False) -> dict:
    out = {"slot": p.get("slot"), "label": p.get("label"), "status": p.get("status"),
           "parts": [_item(i) for i in p.get("items") or []], "why": p.get("why")}
    if p.get("flags"):
        out["flags"] = p["flags"]
    if full:
        out["need"] = p.get("need")
        out["score"] = p.get("score")
        out["items"] = p.get("items")
        out["alternatives"] = p.get("alternatives")
    return out


def _check(c: dict) -> dict:
    out = {"rule": c.get("rule"), "status": c.get("status"), "title": c.get("title"), "detail": c.get("detail")}
    if c.get("fix"):
        out["fix"] = c["fix"]
    if c.get("items"):
        out["parts"] = c["items"]
    return out


def _calc(c: dict) -> dict:
    return {k: c.get(k) for k in ("id", "label", "value", "unit", "equation", "explain", "missing")
            if c.get(k) is not None}


def _design_summary(design_id: str, a: dict) -> dict:
    orbit = a.get("orbit") or {}
    picks = a.get("picks") or {}
    checks = a.get("checks") or []
    summary = a.get("check_summary") or {}
    return {
        "design_id": design_id,
        "design_version": a.get("design_version"),
        "size": a.get("size_label"),
        "size_why": a.get("size_why"),
        "orbit": {k: orbit.get(k) for k in ("alt_km", "inc_deg", "sso", "ltdn_h", "why") if orbit.get(k) is not None},
        "overall": summary.get("overall"),
        "check_counts": summary.get("counts"),
        "problems": [_check(c) for c in checks if c.get("status") in PROBLEM],
        "picks": [_pick(p) for p in picks.values() if p.get("items")],
        "empty_slots": [p.get("slot") for p in picks.values() if not p.get("items")],
        "failures": a.get("failures") or [],
        "missing_hardware": a.get("missing_hardware") or [],
        "flags": a.get("flags") or [],
        "open_advanced_questions": len(a.get("open_questions") or []),
        "disclaimer": a.get("disclaimer"),
        "more": "detail='checks' | 'calcs' | 'trade' | 'slot:<id>'",
    }


def _haystack(c: dict) -> str:
    keys = ("id", "category", "category_name", "manufacturer", "product", "description", "fits")
    return " ".join(str(c.get(k) or "") for k in keys).lower()


def _component(c: dict) -> dict:
    price = c.get("price") or {}
    power = c.get("power_w") or {}
    return {"id": c.get("id"), "category": c.get("category"),
            "name": f"{c.get('manufacturer', '')} {c.get('product', '')}".strip(), "fits": c.get("fits"),
            "mass_kg": c.get("mass_kg"), "dims_mm": c.get("dims_mm"),
            "power_w": {k: v for k, v in power.items() if v is not None} or None,
            "price": ({"value": price.get("value"), "currency": price.get("currency")} if price.get("value")
                      else price.get("kind")),
            "cad": c.get("cad")}


def _left_out(parts: list[dict]) -> list[dict]:
    """Parts the search cannot use (WITHHELD: no mass properties; NEEDS_UNITS: units not confirmed), with why."""
    return [{"name": q.get("name"), "status": q.get("status"), "reason": q.get("status_detail")}
            for q in parts if q.get("status") not in ("VALID", "REPAIRED")]


def _sent_part(p: dict) -> dict:
    keys = ("name", "catalog_id", "slot", "origin", "mass_kg")
    return {k: p.get(k) for k in keys if p.get(k) is not None}


def _layout(e: dict) -> dict:
    metrics = e.get("metrics") or {}
    out = {"id": e.get("id"), "status": e.get("status"), "stage": e.get("stage"), "algorithm": e.get("algorithm"),
           "metrics": {k: v for k, v in metrics.items() if isinstance(v, (int, float, str, bool)) or v is None},
           "score_g": (e.get("scores") or {}).get("g"), "parts": len(e.get("part_ids") or []),
           "current": e.get("current"), "created": e.get("created")}
    for k in ("label", "verdict"):
        if e.get(k):
            out[k] = e[k]
    if e.get("violations_engineering"):
        out["engineering_violations"] = e["violations_engineering"]
    return out
