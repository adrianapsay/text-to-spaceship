"""Run record (plan Phase 4, redone 2026-11-15): one static index.html that keeps the working record of a run.

The page follows CDFAM's ClaudeBot case study (a working record: status and "so far" totals first, then the process,
the issue log, the latest iteration and the parts) and the gripper build log (one time axis, numbered stages, who
acted), drawn in the paper system of DESIGN.md (warm paper, square-bullet section labels, ruled lines with end ticks,
big plain headings, nTop-style boxed values). See docs/agent/04-story-brief.md and docs/agent/04-story-design.md.

    header: verdict, Status. and So far. (layouts, certified, evaluations, wall time by stage, model and tokens when an
            agent drove it), brief title, recorded date, concept-level label, totals strip
    The process: timeline (milestones from events.jsonl on one time axis, numbered, by actor), how the layout is
            decided (design space drawn May use / Must keep / Must avoid), every variant as a small drawing (dark
            band), step drawings from variants/<vid>/steps.json (t2s-steps/1) when the run recorded them
    Issue log: failed checks, failures and fixes (when, what happened, whose, what it cost and where it stands)
    Latest layout: the best layout drawn with its measurements, a part picker, the checks, its files
    Parts: what each part does, why it is here, mass and source, size, file links; the BOM
    Not checked yet, every event, the source files with sha256

Everything comes from the run's t2s-run/1 files (run.json, events.jsonl, the variant files, geometry.json,
steps.json); nothing is free-written. Drawings are simplified isometric views of the recorded part boxes, made on the
server and labelled "simplified drawing". The page has inline CSS, the display face embedded as a data: URI and a few
lines of inline JS, loads nothing from the network, and is the same for the same run files and output folder (no
generation time is written). File links are relative to the output folder and only made when the file and the
folder share the repo or the V4 data folder; certificate.json and proof.md are linked only for certified variants,
failure_report.md for the rest.

    write_build_log(run_dir, out_dir) -> {path, size_bytes, sha256, events, variants, verdict, steps, gaps}
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import math
import re

from .names import kind as names_kind
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import buildlog_draw as D
from . import contract as C
from . import paths

GENERATOR = "t2s4 buildlog/2"
MARKER = '<meta name="generator" content="t2s4 buildlog'
STEPS_SCHEMA = "t2s-steps/1"

SECTION_TITLES = ("The brief", "Timeline", "How the layout is decided", "Variants", "Step drawings", "Issue log",
                  "Latest layout", "Parts", "Not checked yet")

GAP_SIZING = ("V4 does not record sizing equations yet, so this log cannot show which equation chose a part or a size.")
GAP_PROPOSER = ("The run records the poses of each proposed layout but not why the proposer chose them; the changes shown "
                "are computed by comparing poses.")
GAP_DRAWINGS = ("V4 does not make manufacturing drawings or mounting hardware yet. The drawings here are simplified "
                "isometric views of the recorded part boxes, and the BOM is the only output.")
GAP_STEPS = ("The layout ranked first has no recorded placement steps (variants/<id>/steps.json), so the placement order and "
             "the search are not drawn.")
GAP_AGENT = ("Layouts came through propose_layout, but the run files do not record who called it, which model or how "
             "many tokens it used.")

CHECK_LABEL = C.CHECK_LABEL      # the names the story uses too (frontend model.ts CHECK_LABEL)
SUB_WORD = {"payload": "payload", "adcs": "attitude control (ADCS)", "power": "power", "comms": "communications",
            "obc": "on-board computer", "gnss": "GNSS receiver", "structure": "structure", "propulsion": "propulsion"}
ROLE_TEXT = {"packed": "Packed", "external": "External, not packed", "frame": "Frame, not packed"}
WHY_TEXT = {"brief": "Named in the brief", "builder": "Added by V3's Builder", "user": "Your STL part",
            "proposed": "Added by the proposer", "default": "Default part"}
LANES = ("System", "Proposer", "Packer", "Certifier", "Agent")
# Checks whose result depends only on the parts, never on where they sit (frontend model.ts LAYOUT_FREE).
LAYOUT_FREE = (C.FORM_FACTOR, C.CONTAINER, C.REQUIRED_PARTS, C.REQUIRED_SUBSYSTEMS, C.MAX_MASS)


# ============================================================================================ loading
@dataclass
class RunData:
    root: Path
    run: C.RunRecord
    events: list[C.Event]
    variants: dict[str, C.VariantRecord]          # in the order their first event landed
    layout: str                                   # "run-folder" or "fixture"
    sha: dict[str, str] = field(default_factory=dict)   # run-relative path -> sha256, for files that exist
    out_dir: Path | None = None                   # where index.html goes (for relative links); None: no links
    _json: dict[str, Any] = field(default_factory=dict)

    def file_sha(self, rel: str) -> str | None:
        if rel not in self.sha:
            p = self.root / rel
            if p.is_file() and self.root in p.resolve().parents:
                self.sha[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
            else:
                self.sha[rel] = ""
        return self.sha[rel] or None

    def read_json(self, rel: str) -> Any:
        """A run-relative JSON file, or None when it is missing or unreadable (cached)."""
        if rel not in self._json:
            val = None
            if self.file_sha(rel):
                try:
                    val = json.loads((self.root / rel).read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    val = None
            self._json[rel] = val
        return self._json[rel]

    def geometry(self, vid: str) -> dict | None:
        g = self.read_json(f"variants/{vid}/geometry.json")
        return g if isinstance(g, dict) else None

    def steps(self, vid: str) -> dict | None:
        s = self.read_json(f"variants/{vid}/steps.json")
        if not isinstance(s, dict):
            return None
        from .engine import why as W
        from .engine.steps import reconcile  # older notes: the certifier's number on the last frame
        v = self.variants.get(vid)
        s = reconcile(s, v) if v is not None else s
        # the facts for a record from before them, and one account of the centre-of-mass shift (as get_steps gives it)
        frames = (s.get("placement") or {}).get("frames") or []
        if any(isinstance(f, dict) and "why" not in f for f in frames):
            parts = self.read_json(f"variants/{vid}/parts.json") or []
            names = {p["part_id"]: p.get("name") or p["part_id"] for p in parts if isinstance(p, dict) and "part_id" in p}
            try:
                s = W.explain(s, self.geometry(vid), names)
            except (KeyError, TypeError, ValueError, IndexError):
                pass
        return W.agree(s)


def load_run(root: Path) -> RunData:
    """Read a t2s-run/1 folder. Raises FileNotFoundError or ValueError (pydantic) on a folder that is not one."""
    root = Path(root).resolve()
    run = C.RunRecord.model_validate_json((root / "run.json").read_text(encoding="utf-8"))
    events: list[C.Event] = []
    ev_path = root / "events.jsonl"
    if ev_path.is_file():
        for line in ev_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                events.append(C.Event.model_validate_json(line))
    found: dict[str, C.VariantRecord] = {}
    vdir = root / "variants"
    layout = "run-folder"
    if vdir.is_dir():
        for p in sorted(vdir.iterdir()):
            f = p / "variant.json"
            if f.is_file():
                v = C.VariantRecord.model_validate_json(f.read_text(encoding="utf-8"))
                found[v.variant_id] = v
    elif (root / "variants.json").is_file():
        layout = "fixture"
        for x in json.loads((root / "variants.json").read_text(encoding="utf-8")):
            v = C.VariantRecord.model_validate(x)
            found[v.variant_id] = v
    order: list[str] = []
    for e in events:
        if e.variant_id and e.variant_id in found and e.variant_id not in order:
            order.append(e.variant_id)
    order += [vid for vid in found if vid not in order]
    return RunData(root=root, run=run, events=events, variants={vid: found[vid] for vid in order}, layout=layout)


# ============================================================================================ small formatters
def plain_how(how: str) -> str:
    """The packer's recorded account without its code names: BRKGA and box-decode equivalents."""
    how = how.replace(" (BRKGA)", "").replace(" (box-decode equivalents)", "").replace(" (local search)", "")
    return how


def esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


# Older runs recorded the certifier's sentences with V3's status words in them; they read as plain words here.
_OLD_WORDS = (
    (re.compile(r"The layout is (?:INFEASIBLE|REJECTED), not VALIDATED, with (\d+ problems?)\."),
     r"The certifier found \1 with this layout."),
    (re.compile(r" \(VALIDATED, ENGINEERING-CONSTRAINED\)"), ""),
    (re.compile(r"\bthe Stage 2 model\b"), "V3's frame model"),
    (re.compile(r"\bV3's Stage 2 frame model\b"), "V3's CubeSat frame model"),
    (re.compile(r"\bStage 2 frame model\b"), "CubeSat frame model"),
    (re.compile(r"\bStage 2 model\b"), "V3's frame model"),
    (re.compile(r"\bthe (?:\w+ )?Stage 2 (?:frame )?room\b"), "the frame room"),
    (re.compile(r" \(Stage 2, VALIDATED, ENGINEERING-CONSTRAINED\)"), ""),
    (re.compile(r" \(container\.com_box_mm\)"), ""),
    (re.compile(r",? as t2s\.core\.formfactor\b"), ""),
    (re.compile(r"\bthe layout_validated check\b"), "the layout check"),
    (re.compile(r" \(IDEALIZED, simplified shape\)"), ", a simplified shape"),
    (re.compile(r",? labelled IDEALIZED\b"), ""),
    (re.compile(r"\ban IDEALIZED\b"), "a simplified"),
    (re.compile(r"\bIDEALIZED\b"), "simplified"),
    (re.compile(r" \(simplified shape\)"), ""),
    (re.compile(r", VALIDATED for a plain box with no CubeSat frame rules\."),
     ". It is a plain box, so no CubeSat frame rules apply."),
)


def plain_words(s: str) -> str:
    for rx, to in _OLD_WORDS:
        s = rx.sub(to, s)
    return s


def no_dash(s: str) -> str:
    """Dashes become commas, and the event log's "x is not certified: 6 of 9 checks pass" reads as two sentences.
    Older certifier sentences lose V3's status words (plain_words)."""
    s = C.check_ids_to_labels(plain_words(s)).replace(" — ", ", ").replace("—", ", ")
    return re.sub(r"\b(is (?:not )?certified|seed \d+): (\w)", lambda m: f"{m.group(1)}. {m.group(2).upper()}", s)


def num(v: Any, nd: int = 3) -> str:
    if isinstance(v, bool) or v is None:
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            return str(v)
        s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
        return "0" if s in ("-0", "") else s
    return str(v)


def grouped(n: int) -> str:
    return f"{n:,}"


def qty_unit(v: Any, unit: str | None) -> str:
    if unit in (None, "", "size", "status") or isinstance(v, str):
        return no_dash(str(v))
    return f"{num(v)} {unit}"


def dur(s: float | None) -> str:
    if s is None:
        return "an unrecorded time"
    if s < 1:
        return "under 1 s"
    if s < 60:
        return f"{num(round(s, 1), 1)} s"
    m = int(s // 60)
    return f"{m} min {round(s - 60 * m)} s"


def offset(run: C.RunRecord, ts: datetime) -> str:
    return "+" + dur(max(0.0, (ts - run.created_at).total_seconds())).replace("under 1 s", "0 s")


def clock(ts: datetime) -> str:
    return ts.strftime("%H:%M:%S")


def recorded(ts: datetime) -> str:
    off = ts.utcoffset()
    tz = ""
    if off is not None:
        mins = int(off.total_seconds() // 60)
        sign = "+" if mins >= 0 else "-"
        h, m = divmod(abs(mins), 60)
        tz = f" UTC{sign}{h}" + (f":{m:02d}" if m else "")
    return f"{ts:%b} {ts.day}, {ts.year} {ts:%H:%M}{tz}"


def short(sha: str | None) -> str:
    return (sha or "")[:12]


def safe_url(u: str | None) -> str | None:
    return u if u and re.match(r"^https?://", u) else None


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def join_words(xs: list[str]) -> str:
    xs = [x for x in xs if x]
    if len(xs) <= 1:
        return "".join(xs)
    return ", ".join(xs[:-1]) + " and " + xs[-1]


def check_label(c: str) -> str:
    return CHECK_LABEL.get(c, c.replace("_", " "))


def mm3(v: list[float]) -> str:
    return " × ".join(num(x, 1) for x in v)


# ============================================================================================ marks
def _shape_svg(kind: str, size: int = 14, dark: bool = False) -> str:
    inner = D.status_shape(kind, size / 2, size / 2, size / 2 - 1.5)
    if dark:
        inner = (inner.replace("#1e7a46", "#5ee39a").replace("#b42318", "#ff7b72").replace("#8a5a00", "#f6c46b")
                 .replace("#6e6a62", "#a1a1a6"))
    return (f'<svg class="shape" width="{size}" height="{size}" viewBox="0 0 {size} {size}" aria-hidden="true">'
            f'{inner}</svg>')


VERDICT_KIND = {"certified": ("ok", "Certified"), "not_certified": ("fail", "Not certified"),
                "no_certified_layout": ("fail", "No certified layout"), "not_checked_yet": ("none", "Not checked yet")}


def status(kind: str, word: str, dark: bool = False, extra: str = "") -> str:
    """Status always as shape, word and colour together (paper system)."""
    tail = f'<span class="st-x">{esc(extra)}</span>' if extra else ""
    return f'<span class="st st-{kind}">{_shape_svg(kind, dark=dark)}<span class="st-w">{esc(word)}</span>{tail}</span>'


def mark(verdict: str, passed: int | None = None, total: int | None = None, dark: bool = False) -> str:
    """A variant's or the run's verdict; a not-certified layout also says N of M checks pass, never rounded up."""
    kind, word = VERDICT_KIND.get(verdict, ("none", "Not checked yet"))
    extra = f"{passed} of {total} checks pass" if verdict == "not_certified" and total else ""
    return status(kind, word, dark=dark, extra=extra)


def check_status(c: C.CheckResult) -> str:
    """Pass, Fails, Not proven, or (a check that measured nothing for this layout) Does not apply, never a pass."""
    if not C.counted(c):
        return status("none", "Does not apply")
    if c.passed:
        return status("ok", "Pass")
    if c.conclusive is False or c.level == "INDETERMINATE":
        return status("maybe", "Not proven")
    return status("fail", "Fails")


def label(text: str, sq: str = "") -> str:
    """A square-bullet section label (nTop "■ A NEW APPROACH"): written in sentence case, capitalised by CSS."""
    return f'<p class="lbl"><span class="sq"{sq} aria-hidden="true"></span>{esc(text)}</p>'


RULE = '<div class="rule" aria-hidden="true"></div>'


# ============================================================================================ the story model
@dataclass
class Round:
    n: int
    variant_ids: list[str]
    events: list[C.Event]


class Story:
    def __init__(self, d: RunData):
        self.d = d
        self.run = d.run
        self.parts = {p.part_id: p for p in d.run.parts}
        self.by_kind: dict[str, list[C.Event]] = {}
        for e in d.events:
            self.by_kind.setdefault(e.kind, []).append(e)
        self.ev_by_variant: dict[str, list[C.Event]] = {}
        for e in d.events:
            if e.variant_id:
                self.ev_by_variant.setdefault(e.variant_id, []).append(e)
        self.rounds = self._rounds()
        self.flip = self._flip()
        self.gaps = [GAP_SIZING, GAP_DRAWINGS]
        if any(v.packer == "proposed" for v in d.variants.values()) and not self.by_kind.get("fix.proposed"):
            self.gaps.insert(1, GAP_PROPOSER)
        best = self.best()
        if best is not None and best.packer != "proposed" and not self.steps_ok(best.variant_id):
            self.gaps.append(GAP_STEPS)
        if any(v.packer == "proposed" for v in d.variants.values()) and not self.models() and not self.tokens()[0]:
            self.gaps.append(GAP_AGENT)

    def _flip(self) -> bool:
        """Draw every view from the side away from the harness channel, so it never hides the inside."""
        env = self.run.envelope
        iso = D.Iso(env.lo_mm, env.hi_mm)
        _, _, avoid, _ = _room(self)
        wide = [b for b in avoid if sorted(h - lo for lo, h in zip(*b))[1] >= 12]
        if not wide:
            return False
        lo, hi = wide[0]
        return iso.sv * (lo[iso.v] + hi[iso.v]) / 2 > 0

    # ------------------------------------------------------------------------------------------- lookups
    def name(self, pid: str) -> str:
        p = self.parts.get(pid)
        if p is None:
            return pid
        m = re.search(r"\.(\d+)$", pid)
        return f"{p.name} ({m.group(1)})" if m and pid != p.catalog_id else p.name

    def label(self, v: C.VariantRecord) -> str:
        from .names import layout_name
        # unique within the run, and a later batch says how it differs (names.py)
        peers = [{"packer": x.packer, "seed": x.seed, "variant_id": x.variant_id, "budget_evals": x.budget_evals,
                  "form_factor": x.form_factor} for x in self.d.variants.values()]
        return layout_name(v.packer, v.seed, v.variant_id, peers)

    def notes(self, stage: str | None = None, variant_id: str | None = None) -> list[C.Event]:
        return [e for e in self.by_kind.get("note", [])
                if (stage is None or e.stage == stage) and (variant_id is None or e.variant_id == variant_id)]

    def finished_notes(self) -> list[C.Event]:
        return [e for e in self.notes() if e.actor.role == "system" and e.data.get("text", "").startswith("Run finished")]

    def _rounds(self) -> list[Round]:
        """Rounds are the stretches between the service's "Run finished" notes: one job each (start_run's six
        variants, then each generate_variants or propose_layout call). Without such notes (the fixture), one round."""
        segs: list[list[C.Event]] = [[]]
        for e in self.d.events:
            segs[-1].append(e)
            if e.kind == "note" and e.actor.role == "system" and e.data.get("text", "").startswith("Run finished"):
                segs.append([])
        out = []
        for seg in segs:
            vids = []
            for e in seg:
                if e.kind == "variant.packed" and e.variant_id in self.d.variants and e.variant_id not in vids:
                    vids.append(e.variant_id)
            if vids:
                out.append(Round(n=len(out) + 1, variant_ids=vids, events=seg))
        seen = {v for r in out for v in r.variant_ids}
        rest = [vid for vid in self.d.variants if vid not in seen]
        if rest:
            out.append(Round(n=len(out) + 1, variant_ids=rest, events=[]))
        return out

    def seqs(self, vid: str, kind: str | None = None) -> list[int]:
        return [e.seq for e in self.ev_by_variant.get(vid, []) if kind is None or e.kind == kind]

    def check_event(self, vid: str, check: str) -> C.Event | None:
        for e in self.ev_by_variant.get(vid, []):
            if e.kind == "check.result" and e.data.get("result", {}).get("check") == check:
                return e
        return None

    def first_event(self, vid: str, kind: str) -> C.Event | None:
        for e in self.ev_by_variant.get(vid, []):
            if e.kind == kind:
                return e
        return None

    def best(self) -> C.VariantRecord | None:
        vid = self.run.best_variant_id
        if vid and vid in self.d.variants:
            return self.d.variants[vid]
        rows = sorted((self._row(v) for v in self.d.variants.values()), key=C.rank_key)
        return self.d.variants[rows[0].variant_id] if rows else None

    @staticmethod
    def _row(v: C.VariantRecord) -> C.CompareRow:
        m = v.metrics
        return C.CompareRow(variant_id=v.variant_id, certified=v.certified, checks_passed=v.checks_passed,
                            checks_total=v.checks_total, fill_pct=m.fill_pct if m else None,
                            mass_kg=m.mass_kg if m else None, com_offset_mm=m.com_offset_mm if m else None,
                            min_clearance_mm=m.min_clearance_mm if m else None,
                            min_clearance_exact=m.min_clearance_exact if m else False, packer=v.packer, seed=v.seed,
                            status=v.status, verdict=v.verdict)

    def ranked(self) -> list[C.CompareRow]:
        return sorted((self._row(v) for v in self.d.variants.values()), key=C.rank_key)

    def tied_first(self) -> int:
        """How many other layouts tie with the first-ranked one on everything rank_key compares before the variant
        id (verdict, checks passed, fill), so the order among them is only alphabetical."""
        rows = self.ranked()
        if not rows:
            return 0
        k0 = C.rank_key(rows[0])[:-1]
        return sum(1 for r in rows[1:] if C.rank_key(r)[:-1] == k0)

    def first_words(self) -> str:
        """'ranked first', or 'ranked first, tied on fill with 2 others' when the ranking only broke a tie by id."""
        t = self.tied_first()
        return f"ranked first, tied on fill with {plural(t, 'other')}" if t else "ranked first"

    def tie_sentence(self) -> str:
        """' It ties ...' after a sentence that names the first-ranked layout, or '' when nothing ties with it."""
        t = self.tied_first()
        if not t:
            return ""
        return (f" It ties with {plural(t, 'other layout')} on verdict, checks passed and fill, and a tie is ordered "
                "by variant id, so being first says nothing more about it.")

    def models(self) -> list[str]:
        ms = {e.actor.model for e in self.d.events if e.actor.model}
        if self.run.model:
            ms.add(self.run.model)
        return sorted(ms)

    def tokens(self) -> tuple[int, float]:
        t = sum(e.cost.tokens for e in self.d.events if e.cost)
        u = sum(e.cost.usd for e in self.d.events if e.cost)
        return t, u

    def agent_driven(self) -> bool:
        return bool(self.models()) or self.run.proposer.kind == "llm" or self.tokens()[0] > 0

    def steps_ok(self, vid: str) -> bool:
        s = self.d.steps(vid)
        return bool(s and s.get("schema") == STEPS_SCHEMA and s.get("available"))

    # ------------------------------------------------------------------------------------------- fixes
    def base_of(self, vid: str) -> C.VariantRecord | None:
        """What a proposed layout changed from: the previous proposal when that one was not certified (the fix loop),
        else the earlier layout of the same parts with the fewest pose changes (latest on a tie)."""
        ids = list(self.d.variants)
        v = self.d.variants[vid]
        earlier = [self.d.variants[x] for x in ids[: ids.index(vid)]]
        mine = {p.part_id for p in v.placements}
        same = [e for e in earlier if e.placements and {p.part_id for p in e.placements} == mine]
        if not same:
            return None
        prev = [e for e in same if e.packer == "proposed"]
        if prev and not prev[-1].certified:
            return prev[-1]
        return min(reversed(same), key=lambda e: len(self.pose_changes(e, v)))

    def pose_changes(self, a: C.VariantRecord, b: C.VariantRecord) -> list[dict]:
        pa = {p.part_id: p for p in a.placements}
        out = []
        for p in b.placements:
            q = pa.get(p.part_id)
            if q is None:
                continue
            delta = [round(x - y, 3) for x, y in zip(p.position_mm, q.position_mm)]
            moved = any(abs(x) > 1e-3 for x in delta)
            if moved or p.orient != q.orient:
                out.append({"part_id": p.part_id, "delta": delta, "moved": moved, "orient_from": q.orient,
                            "orient_to": p.orient})
        return out

    def fixed_by(self, vid: str) -> C.VariantRecord | None:
        """The first later certified proposal whose base is this layout (the fix that answered its feedback)."""
        ids = list(self.d.variants)
        for x in ids[ids.index(vid) + 1:]:
            v = self.d.variants[x]
            if v.packer == "proposed" and v.certified:
                b = self.base_of(x)
                if b is not None and b.variant_id == vid:
                    return v
        return None

    def next_proposal(self, vid: str) -> C.VariantRecord | None:
        ids = list(self.d.variants)
        for x in ids[ids.index(vid) + 1:]:
            v = self.d.variants[x]
            if v.packer == "proposed":
                b = self.base_of(x)
                if b is not None and b.variant_id == vid:
                    return v
        return None


# ============================================================================================ sentences
def _same_failure(a: C.Failure, b: C.Failure) -> bool:
    ha, hb = a.hint, b.hint
    return (a.unit == b.unit and a.measured == b.measured and a.limit == b.limit and sorted(a.parts) == sorted(b.parts)
            and (ha.axis if ha else None) == (hb.axis if hb else None) and (ha.mm if ha else None) == (hb.mm if hb else None))


def failure_kind(v: C.VariantRecord, f: C.Failure) -> str:
    """What one failure payload of the layout check (or the engineering rules) is about, read from the payload the
    certifier recorded (engine/certify.py): the layout check carries clearance, containment and placement failures
    and a copy of each engineering failure. Frontend model.ts failureKind says the same."""
    if f.unit == "parts":
        return "unplaced"
    if f.level == "OVERLAP":
        return "overlap"
    if f.level == "INDETERMINATE":
        return "unproven"
    eng = f.check == C.ENGINEERING_VIOLATIONS or any(
        isinstance(g, C.Failure) and g.check == C.ENGINEERING_VIOLATIONS and _same_failure(f, g) for g in v.failures)
    if eng:
        if f.unit == "mm":
            return "com" if isinstance(f.limit, (int, float)) and f.limit > 0 else "overflow"
        if f.limit == "mounted":
            return "mount"
        if f.measured == "NOT ASSESSABLE":
            return "com_na"
        if f.measured == "infeasible":
            return "infeasible"
        return "other"
    if f.unit == "mm" and len(f.parts) == 2:
        return "gap"
    if f.unit == "mm" and len(f.parts) == 1:
        return "wall"
    if f.unit == "mm" and len(f.parts) > 2:
        return "com"
    return "other"


_CLEARANCE = ("overlap", "unproven", "gap", "wall")


def layout_text(s: Story, v: C.VariantRecord, passed: bool) -> str:
    """The layout check's result in one line, from its failure payloads: "Proven clear" when it passes; "Gaps proven
    clear, but the centre of mass is outside the CDS box" when the gaps hold and something else fails."""
    if passed:
        return "Proven clear"
    fs = [f for f in v.failures if isinstance(f, C.Failure) and f.check == C.LAYOUT_VALIDATED]
    kinds = [failure_kind(v, f) for f in fs]
    bad = [p for p in v.pairs if not p.ok]
    if not v.placements:
        clear = None
    elif "overlap" in kinds or any(p.level == "OVERLAP" for p in bad):
        clear = "parts overlap"
    elif "unproven" in kinds or any(p.level == "INDETERMINATE" for p in bad):
        clear = "a gap is not proven"
    elif "gap" in kinds or "wall" in kinds or bad:
        clear = "parts are closer than allowed"
    else:
        clear = "proven"
    causes: list[str] = []
    for f, k in zip(fs, kinds):
        names = join_words(list(dict.fromkeys(s.name(p) for p in f.parts)))
        text = {"unplaced": f"{names} {'is' if len(f.parts) == 1 else 'are'} not placed",
                "com": f"the centre of mass is outside {_box_name(s)}",
                "overflow": "parts reach past the end plate",
                "mount": f"no bracket can hold {names}",
                "com_na": "the centre of mass cannot be worked out",
                "infeasible": "V3's frame model marks the layout infeasible"}.get(k)
        if text and text not in causes:
            causes.append(text)
    if clear == "proven" and causes:
        return "Gaps proven clear, but " + join_words(causes)
    allc = ([clear] if clear and clear != "proven" else []) + causes
    if not allc:
        return "Fails"
    out = join_words(allc)
    return out[:1].upper() + out[1:]


def failure_sentence(s: Story, f: C.Failure) -> str:
    names = [s.name(p) for p in f.parts]
    who = join_words(names)
    if f.level == "OVERLAP":
        return f"{who} overlap, settled at level OVERLAP, where {qty_unit(f.limit, f.unit)} is needed."
    if f.unit == "parts" and f.check in (C.LAYOUT_VALIDATED, C.ALL_PARTS_PLACED) and names:
        return f"The packer could not place {who}."
    if f.unit == "status":
        verb = "is" if len(names) == 1 else "are"
        return f"{who} {verb} not {no_dash(str(f.limit))} ({no_dash(str(f.measured))})."
    if f.unit == "mm" and len(names) == 2 and isinstance(f.measured, (int, float)):
        lvl = f" (level {f.level})" if f.level else ""
        return f"{names[0]} and {names[1]} are at least {num(f.measured)} mm apart where {num(f.limit)} mm is needed{lvl}."
    if f.unit == "mm" and len(names) == 1 and isinstance(f.measured, (int, float)):
        if f.check == C.ENGINEERING_VIOLATIONS:
            return f"{who} reaches {num(f.measured)} mm past the envelope, where the limit is {num(f.limit)} mm."
        return f"{who} sits {num(f.measured)} mm from a wall where {num(f.limit)} mm is needed."
    base = f"Measured {qty_unit(f.measured, f.unit)} against a limit of {qty_unit(f.limit, f.unit)}"
    if len(names) > 2:
        return base + f", for the {len(names)} packed parts together."
    return base + (f" for {who}." if who else ".")


def hint_sentence(s: Story, f: C.Failure, v: C.VariantRecord | None = None) -> str | None:
    h = f.hint
    if h is None:
        return None
    mover = s.name(f.parts[-1]) if 0 < len(f.parts) <= 2 else None   # more parts: the packed mass as a whole (CoM)
    kind = failure_kind(v, f) if v is not None and f.check in (C.LAYOUT_VALIDATED, C.ENGINEERING_VIOLATIONS) else None
    if kind is None and f.check == C.COM_OFFSET:
        kind = "com_offset"
    # Each hint says what it fixes, so it never reads as the fix for another problem in the same row.
    if kind in ("com", "com_offset") and len(f.parts) != 1:
        mover = None          # moving one of several parts moves the centre of mass by less: say the parts as a whole
    fixes = {"com": f"would bring the centre of mass inside {_box_name(s)}",
             # the brief's limit is a distance from the centre: centring one axis is what the hint gives, not a fix
             "com_offset": f"would bring the centre of mass to the middle along {(h.axis or ' ?')[1:]}",
             "overflow": "would bring the parts back inside the end plate",
             "gap": "would give the pair the gap it needs", "wall": "would clear the wall"}.get(kind or "", "would fix it")
    if h.axis and h.mm is not None:
        return (f"Moving {mover} by {num(h.mm)} mm along {h.axis} {fixes}." if mover
                else f"Shifting the packed parts by {num(h.mm)} mm along {h.axis} {fixes}.")
    if h.direction:
        d = ", ".join(num(x, 2) for x in h.direction)
        return f"Moving {mover or 'the part'} along ({d}) would separate them."
    return None


def change_sentence(s: Story, ch: dict, hints: dict[str, C.Hint]) -> str:
    nm = s.name(ch["part_id"])
    bits = []
    if ch["moved"]:
        nz = [(i, x) for i, x in enumerate(ch["delta"]) if abs(x) > 1e-3]
        if len(nz) == 1:
            i, x = nz[0]
            bits.append(f"moved {num(abs(x))} mm along {'+' if x > 0 else '-'}{'xyz'[i]}")
        else:
            dist = math.sqrt(sum(x * x for x in ch["delta"]))
            bits.append(f"moved {num(dist)} mm by ({', '.join(num(x) for x in ch['delta'])}) mm")
    if ch["orient_from"] != ch["orient_to"]:
        bits.append(f"turned from orientation {ch['orient_from']} to {ch['orient_to']}")
    text = f"{nm} {join_words(bits)}."
    h = hints.get(ch["part_id"])
    if h is not None and h.axis and h.mm is not None:
        text += f" The certifier's hint for it was {num(h.mm)} mm along {h.axis}."
    return text


# ============================================================================================ evidence and links
def ev_link(seq: int) -> str:
    return f'<a class="seq" href="#ev-{seq}">event {seq}</a>'


def ev_range(seqs: list[int]) -> str:
    if not seqs:
        return ""
    seqs = sorted(set(seqs))
    if len(seqs) == 1:
        return ev_link(seqs[0])
    return (f'<a class="seq" href="#ev-{seqs[0]}">events {seqs[0]}</a><span class="muted"> to </span>'
            f'<a class="seq" href="#ev-{seqs[-1]}">{seqs[-1]}</a>')


def href_for(d: RunData, target: Path) -> str | None:
    """A relative link from the output folder to a file, only when both sit in the repo or both in the V4 data
    folder (so a link never walks through unrelated folders). Never an absolute path."""
    if d.out_dir is None:
        return None
    try:
        target = target.resolve()
        out = d.out_dir.resolve()
    except OSError:
        return None
    if not target.is_file():
        return None
    # up to the shared root and back down, so a page copied to a folder of the same depth under that root (the
    # committed evidence) keeps working links; V4 data first, since it may sit inside the repo
    roots = [paths.data_dir().resolve(), paths.REPO.resolve()]
    root = next((r for r in roots if r in target.parents and (out == r or r in out.parents)), None)
    if root is None:
        return None
    rel = "../" * len(out.relative_to(root).parts) + target.relative_to(root).as_posix()
    return quote(rel)


def file_ref(d: RunData, rel: str, note: str | None = None, text: str | None = None) -> str:
    """A run file: a relative link when one can be made, its name and its sha256."""
    sha = d.file_sha(rel)
    shown = text or rel
    if sha is None and d.layout == "fixture":
        m = re.match(r"variants/([^/]+)/variant\.json$", rel)
        if m and d.file_sha("variants.json"):
            shown, sha, rel = f"variants.json, entry {m.group(1)}", d.file_sha("variants.json"), "variants.json"
    href = href_for(d, d.root / rel) if sha else None
    name = f'<a href="{esc(href)}"><code>{esc(shown)}</code></a>' if href else f"<code>{esc(shown)}</code>"
    tail = (f' <span class="sha" title="sha256 {esc(sha)}">sha256 {esc(short(sha))}</span>' if sha
            else ' <span class="muted">not in this folder</span>')
    extra = f' <span class="muted">{esc(note)}</span>' if note else ""
    return f'<span class="file">{name}{tail}{extra}</span>'


def report_files(d: RunData, v: C.VariantRecord) -> list[str]:
    """Hard limit 6: a certificate and a proof are linked only for a variant the gate certified, even when an older
    run folder holds them for one it did not; anything else links its failure report."""
    vid = v.variant_id
    rels = ((f"variants/{vid}/certificate.json", f"variants/{vid}/proof.md") if v.certified else
            (f"variants/{vid}/failure_report.md",))
    return [r for r in rels if d.file_sha(r)]


# ============================================================================================ drawings
def _room(s: Story) -> tuple[list[float], list[float], list[tuple[list[float], list[float]]], str | None]:
    """May use (the usable room) and Must avoid (rails, harness channel) from any variant's geometry.json; without
    one, the envelope itself and no keep-outs."""
    env = s.run.envelope
    for vid in s.d.variants:
        g = s.d.geometry(vid)
        if not g:
            continue
        eb = g.get("envelope_bounds") or {}
        lo, hi = eb.get("lo"), eb.get("hi")
        avoid = []
        for name, b in sorted((g.get("static_boxes") or {}).items()):
            if isinstance(b, dict) and b.get("kind") in ("rail", "harness", "keepout", "keep_out"):
                avoid.append((list(b["lo"]), list(b["hi"])))
        if lo and hi:
            return list(lo), list(hi), avoid, f"variants/{vid}/geometry.json"
    return list(env.lo_mm), list(env.hi_mm), [], None


def _com_box(s: Story) -> tuple[list[float], list[float]] | None:
    """The centre-of-mass box: the CDS box for a CubeSat, the brief's own box for a custom container, or None when a
    container brief gives none."""
    h = s.run.envelope.com_box_mm
    if h is None:
        return None
    return [-h[0], -h[1], -h[2]], [h[0], h[1], h[2]]


def _custom(s: Story) -> bool:
    return s.run.envelope.container is not None


def _where(r: C.RunRecord) -> str:
    """'3U' for a CubeSat run; for a custom container its name and inside size (never called a CubeSat)."""
    box = r.envelope.container
    if box is None:
        return r.form_factor
    size = " x ".join(num(x, 1) for x in box.inner_mm)
    return f"the custom container{' ' + box.name if box.name else ''} ({size} mm inside)"


def _box_name(s: Story) -> str:
    return "the brief's centre-of-mass box" if _custom(s) else "the CDS box"


def part_colour(s: Story, pid: str, dark: bool = False) -> str:
    p = s.parts.get(pid)
    return D.subsystem_colour(p.subsystem if p else None, dark)[1]


def variant_boxes(s: Story, v: C.VariantRecord, dark: bool = False, flagged: set[str] | None = None) -> list[D.Box]:
    return [D.Box(p.world_min_mm, p.world_max_mm, colour=part_colour(s, p.part_id, dark), label=s.name(p.part_id),
                  part_id=p.part_id, highlight=bool(flagged and p.part_id in flagged)) for p in v.placements]


def variant_scene(s: Story, v: C.VariantRecord, dark: bool = False, flagged: set[str] | None = None) -> D.Scene:
    env = s.run.envelope
    return D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, parts=variant_boxes(s, v, dark, flagged))


def parts_row_scene(s: Story) -> D.Scene:
    """The packed parts laid out in a row along the long axis beside an empty frame, grouped by job."""
    env = s.run.envelope
    size = [h - l for l, h in zip(env.lo_mm, env.hi_mm)]
    ax = max(range(3), key=lambda i: (size[i], -i))
    packed = [p for p in s.run.parts if p.role == "packed"]
    packed.sort(key=lambda p: (p.subsystem or "~", -(p.mass_kg or 0), p.part_id))
    boxes = []
    gap = 6.0
    total = sum(sorted(p.dimensions_mm)[1] for p in packed) + gap * max(0, len(packed) - 1)
    cursor = -total / 2
    for p in packed:
        d = sorted(p.dimensions_mm)          # stand each part on its largest face: thin side along the row
        w, t, h = d[1], d[0], d[2]
        lo = [0.0, 0.0, 0.0]
        hi = [0.0, 0.0, 0.0]
        others = [i for i in range(3) if i != ax]
        lo[ax], hi[ax] = cursor, cursor + w
        lo[others[0]], hi[others[0]] = -h / 2, h / 2
        lo[others[1]], hi[others[1]] = env.lo_mm[others[1]], env.lo_mm[others[1]] + t
        boxes.append(D.Box(lo, hi, colour=part_colour(s, p.part_id), label=s.name(p.part_id), part_id=p.part_id))
        cursor += w + gap
    return D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, parts=boxes, frame=False)


def pose_box(s: Story, pid: str, pose: Any) -> tuple[list[float], list[float]] | None:
    """A steps.json pose (the shape get_variant uses for a placed part) as a world box; the world box when the
    pose carries one, else rebuilt from the part's file-frame box, orient and position."""
    if not isinstance(pose, dict):
        return None
    lo, hi = pose.get("world_min_mm"), pose.get("world_max_mm")
    try:
        if isinstance(lo, list) and isinstance(hi, list) and len(lo) == 3 and len(hi) == 3:
            return [float(x) for x in lo], [float(x) for x in hi]
        p = s.parts.get(pid)
        if p is None:
            return None
        o, t = int(pose.get("orient", 0)), pose.get("position_mm")
        if not (0 <= o < 24 and isinstance(t, list) and len(t) == 3):
            return None
        return D.world_box(p.bbox_min_mm, p.bbox_max_mm, o, [float(x) for x in t])
    except (TypeError, ValueError):
        return None


def figure(svg: str, caption: str, cls: str = "fig") -> str:
    return f'<figure class="{cls}">{svg}<figcaption>{caption}</figcaption></figure>'


def subsystem_legend(s: Story, pids: list[str] | None = None, dark: bool = False) -> str:
    seen: dict[str, str] = {}
    for p in s.run.parts:
        if p.role == "packed" and (pids is None or p.part_id in pids):
            nm, col = D.subsystem_colour(p.subsystem, dark)
            seen.setdefault(nm, col)
    items = "".join(f'<li><i class="sw" style="background:{c}"></i>{esc(nm)}</li>' for nm, c in seen.items())
    return f'<ul class="legend" aria-label="Part colours by job">{items}</ul>'


def drawing_with_tags(dr: D.Drawing, caption: str) -> str:
    pins = "".join(f'<span class="pin" style="left:{num(x, 2)}%;top:{num(y, 2)}%">{n}</span>'
                   for n, x, y, _ in dr.pins if x >= 0)
    items = []
    for n, _, _, t in dr.pins:
        val = f' <span class="boxv">{esc(t.value)}</span>' if t.value else ""
        unit = f' <span class="unit">{esc(t.unit)}</span>' if t.unit else ""
        items.append(f'<li><span class="pin pin-s">{n}</span><span class="pl-k">{esc(t.key)}</span>{val}{unit}</li>')
    return (f'<figure class="fig tagged"><div class="fig-wrap">{dr.svg}<div class="pins" aria-hidden="true">{pins}'
            f'</div></div><ol class="pinlist">{"".join(items)}</ol><figcaption>{caption}</figcaption></figure>')


# ============================================================================================ header
def so_far(s: Story) -> str:
    r = s.run
    vs = list(s.d.variants.values())
    n_cert = sum(v.certified for v in vs)
    packed = [v for v in vs if v.packer != "proposed"]
    used = sum(v.evals_used or 0 for v in packed)
    missing = sum(1 for v in packed if v.evals_used is None)
    evals = f"{grouped(used)}{' or more' if missing else ''} evaluations"
    parts = [plural(len(vs), "layout"), f"{n_cert} certified", evals,
             f"{dur(r.wall_s)} from the brief to the last verdict" if r.wall_s is not None else "still running"]
    text = join_words(parts) + "."
    setup = sum(v.setup_s or 0 for v in packed)
    pack = sum(v.pack_s or 0 for v in packed)
    cert = sum(v.certify_s or 0 for v in vs)
    if packed:
        text += (f" The packers spent {dur(setup)} on setup and {dur(pack)} packing, and the certifier "
                 f"{dur(cert)}, added up over variants that ran side by side.")
    props = [v for v in vs if v.packer == "proposed"]
    tokens, usd = s.tokens()
    models = s.models()
    if s.agent_driven():
        bits = [f"Driven by {r.proposer.name}"]
        if models:
            bits.append(f"model {join_words(models)}")
        bits.append(f"{grouped(tokens)} tokens recorded" + (f" (US${num(usd, 2)})" if usd else ""))
        text += " " + ", ".join(bits) + "."
    elif props:
        text += (f" {plural(len(props), 'layout')} came through propose_layout; the run files do not record who "
                 "called it, which model or how many tokens.")
    else:
        text += f" Parts were chosen by {r.proposer.name}, and no language model drove the run, so no tokens were spent."
    return text


def status_line(s: Story) -> str:
    r = s.run
    best = s.best()
    rows = s.ranked()
    n_cert = sum(x.certified for x in rows)
    if r.status != "done":
        return f"Not checked yet. The run is still going; {plural(len(s.d.events), 'event')} so far."
    if r.verdict == "certified" and best:
        m = best.metrics
        where = (f"in {_where(r)}, a plain box, so this is not a CubeSat certification" if _custom(s)
                 else f"in {best.form_factor}")
        bits = [f"Certified. {s.label(best)} passes all {best.checks_total} checks {where}"]
        if m and m.min_clearance_mm is not None and m.min_clearance_mm >= 0:
            bits.append(f"with a smallest gap of {'' if m.min_clearance_exact else 'at least '}"
                        f"{num(m.min_clearance_mm, 1)} mm")
        if m and m.com_offset_mm is not None:
            bits.append(f"its centre of mass {num(m.com_offset_mm, 1)} mm off centre")
        return ", ".join(bits) + f". {n_cert} of {len(rows)} layouts are certified."
    # The reason opens with "None of the N variants passed every check", so it is not said twice; check ids in an
    # older run's reason read as the labels the page uses.
    reason = C.check_ids_to_labels(no_dash(r.verdict_reason or "")).strip()
    return "No certified layout. " + (reason or f"None of the {plural(len(rows), 'layout')} passes every check.")


def totals(s: Story) -> str:
    r = s.run
    vs = list(s.d.variants.values())
    n_cert = sum(v.certified for v in vs)
    packed = [v for v in vs if v.packer != "proposed"]
    used = sum(v.evals_used or 0 for v in packed)
    verdict = r.verdict if r.status == "done" else "not_checked_yet"
    tokens, _ = s.tokens()
    tok = grouped(tokens) if s.agent_driven() else "0"
    tok_key = "Tokens" if s.agent_driven() else ("Tokens, not recorded" if any(v.packer == "proposed" for v in vs)
                                                 else "Tokens, rules only")
    cells = [
        (mark(verdict), "Verdict"),
        (f'<span class="fig-n">{len(vs)}</span>', "Layouts"),
        (f'<span class="fig-n">{n_cert}</span>', "Certified"),
        (f'<span class="fig-n">{grouped(used)}</span>', "Evaluations"),
        (f'<span class="fig-n">{esc(dur(r.wall_s)) if r.wall_s is not None else "running"}</span>', "Wall time"),
        (f'<span class="fig-n">{esc(tok)}</span>', tok_key),
    ]
    return ('<dl class="totals">' + "".join(f'<div class="cell"><dt>{esc(k)}</dt><dd>{v}</dd></div>' for v, k in cells)
            + "</dl>")


def _unit_words(req: list[dict]) -> str:
    """The units a brief names, such as 5 catalog units, or 3 catalog units and 2 user units."""
    cat = sum(int(p.get("qty", 1)) for p in req if "stl_path" not in p)
    user = sum(int(p.get("qty", 1)) for p in req if "stl_path" in p)
    if not user:
        return plural(cat, "catalog unit")
    return (f"{plural(cat, 'catalog unit')} and " if cat else "") + plural(user, "user unit")


def brief_block(s: Story) -> str:
    """The brief's limits as nTop-style boxed values, then one plain sentence on what it asks for."""
    r, b = s.run, s.run.brief
    cons = b.get("constraints") or {}
    req = b.get("required_parts") or []
    if _custom(s):
        text = f"A layout of {_unit_words(req)} in {_where(r)}, a plain box, not a CubeSat"
    else:
        text = f"A {r.form_factor} CubeSat built from {_unit_words(req)}"
    if cons.get("max_mass_kg") is not None:
        text += f", at most {num(cons['max_mass_kg'])} kg"
    best = s.best()
    if best and best.checks_total:
        text += f", judged by {best.checks_total} hard checks"
    text += "."
    if req:
        n_user = sum(1 for p in req if "stl_path" in p)
        kinds = plural(len(req) - n_user, "catalog part") + (f" and {plural(n_user, 'user STL part')}" if n_user else "")
        text += f" The brief names {kinds}."
    box = r.envelope.container
    tags = ([("Container inside", " × ".join(num(x, 1) for x in box.inner_mm), "mm")] if box is not None
            else [("Size", r.form_factor, "")])
    if cons.get("max_mass_kg") is not None:
        tags.append(("Mass limit", num(cons["max_mass_kg"], 2), "kg"))
    if cons.get("com_offset_max_mm") is not None:
        tags.append(("Centre of mass within", num(cons["com_offset_max_mm"], 1), "mm"))
    if cons.get("min_clearance_mm") is not None:
        tags.append(("Smallest gap", num(cons["min_clearance_mm"], 1), "mm"))
    subs = cons.get("required_subsystems") or []
    if subs:
        tags.append(("Required subsystems", str(len(subs)), ""))
    items = "".join(f'<li><span class="sq" aria-hidden="true"></span><span class="rk">{esc(k)}</span>'
                    f'<span class="boxv">{esc(v)}</span>' + (f'<span class="unit">{esc(u)}</span>' if u else "")
                    + "</li>" for k, v, u in tags)
    sub_txt = (f'<p class="reqs-note">The required subsystems are {esc(join_words([SUB_WORD.get(x, x) for x in subs]))}.</p>'
               if subs else "")
    return f'<p class="brief-lead">{esc(text)}</p><ul class="reqs" aria-label="The brief\'s limits">{items}</ul>{sub_txt}'


# ============================================================================================ timeline
@dataclass
class Milestone:
    n: int
    ts: datetime
    seqs: list[int]
    shape: str            # brief | pack | certify | fix
    lane: str
    title: str
    who: str
    verdict: str | None = None
    scene: D.Scene | None = None
    vid: str | None = None


def lane_of(e: C.Event) -> str:
    if e.actor.model or e.actor.role == "user":
        return "Agent"
    return {"system": "System", "proposer": "Proposer", "certifier": "Certifier"}.get(
        e.actor.role, "Proposer" if e.actor.who == "propose_layout" else "Packer")


def milestones(s: Story) -> list[Milestone]:
    r = s.run
    env = r.envelope
    out: list[Milestone] = []
    room_lo, room_hi, avoid, _ = _room(s)
    many = len(s.d.variants) > 12
    done_vids: set[str] = set()
    best_so_far: list[C.VariantRecord] = []

    def add(**kw):
        out.append(Milestone(n=len(out) + 1, **kw))

    for e in s.d.events:
        if e.kind == "brief.validated":
            ok = e.data.get("ok")
            add(ts=e.ts, seqs=[e.seq], shape="brief", lane=lane_of(e), who=e.actor.who,
                title="Brief validated" if ok else "Brief has errors",
                scene=D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, may_use=(room_lo, room_hi)))
        elif e.kind == "brief.revised":
            add(ts=e.ts, seqs=[e.seq], shape="brief", lane=lane_of(e), who=e.actor.who,
                title=f"Brief revised to rev {e.data.get('brief_rev')}",
                scene=D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, may_use=(room_lo, room_hi)))
        elif e.kind == "parts.chosen":
            n = sum(int(p.get("qty", 1)) for p in e.data.get("parts", []) if p.get("role") == "packed")
            add(ts=e.ts, seqs=[e.seq], shape="brief", lane=lane_of(e), who=e.actor.who,
                title=f"{plural(n, 'packed part')} chosen", scene=parts_row_scene(s))
        elif e.kind == "certify.verdict" and e.variant_id in s.d.variants and not many:
            v = s.d.variants[e.variant_id]
            if v.variant_id in done_vids:
                continue
            done_vids.add(v.variant_id)
            best_so_far.append(v)
            pk = s.first_event(v.variant_id, "variant.packed")
            seqs = ([pk.seq] if pk else []) + [e.seq]
            if v.packer == "proposed":
                title = f"{s.label(v)} " + ("certified" if v.certified else "not certified")
            else:
                title = f"{s.label(v)} " + ("packed and certified" if v.certified else "packed, not certified")
            # the actor the record stored ("V1 packer") as the screens name the packer ("Builder packer")
            who = re.sub(r"\b(V\d+) packer\b", lambda m: f"{names_kind(m.group(1))} packer", pk.actor.who if pk else f"{v.packer} packer")
            add(ts=(pk.ts if pk else e.ts), seqs=seqs, shape="certify" if v.certified else "fix",
                lane=lane_of(pk) if pk else "Packer", who=who, title=title, verdict=v.verdict,
                scene=variant_scene(s, v), vid=v.variant_id)
        elif e.kind == "variant.packed" and e.variant_id in s.d.variants:
            v = s.d.variants[e.variant_id]
            if v.status in ("timed_out", "failed") and v.variant_id not in done_vids and not many:
                done_vids.add(v.variant_id)
                add(ts=e.ts, seqs=[e.seq], shape="fix", lane=lane_of(e), who=e.actor.who,
                    title=f"{s.label(v)} {v.status.replace('_', ' ')}", verdict=v.verdict,
                    scene=D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip), vid=v.variant_id)
            elif many:
                best_so_far.append(v)
        elif e.kind == "fix.proposed":
            add(ts=e.ts, seqs=[e.seq], shape="fix", lane=lane_of(e), who=e.actor.who,
                title=f"Fix proposed for {check_label(e.data.get('failed_check', '')).lower()}",
                scene=None)
        elif e.kind == "note" and e.actor.role == "system" and e.data.get("text", "").startswith("Run finished"):
            seg = [s.d.variants[x] for x in s.d.variants if x in {v.variant_id for v in best_so_far}]
            n_c = sum(v.certified for v in seg)
            top = sorted((Story._row(v) for v in seg), key=C.rank_key)
            sc = variant_scene(s, s.d.variants[top[0].variant_id]) if top else None
            add(ts=e.ts, seqs=[e.seq], shape="certify", lane="System", who=e.actor.who,
                title=f"Run finished, {n_c} of {len(seg)} certified", scene=sc,
                vid=top[0].variant_id if top else None)
        elif e.kind == "output.made" and e.variant_id in s.d.variants:
            v = s.d.variants[e.variant_id]
            add(ts=e.ts, seqs=[e.seq], shape="pack", lane=lane_of(e), who=e.actor.who,
                title=f"{str(e.data.get('kind', 'output')).upper()} written for {v.variant_id}",
                scene=variant_scene(s, v), vid=v.variant_id)
    return out


SHAPE_WORD = {"brief": "Brief", "pack": "Pack or output", "certify": "Certified or verdict", "fix": "Fix or failure"}


def _shape_glyph(shape: str, x: float, y: float, r: float, fill: str) -> str:
    if shape == "brief":
        return f'<circle cx="{D.f2(x)}" cy="{D.f2(y)}" r="{D.f2(r)}" fill="{fill}"/>'
    if shape == "pack":
        return f'<rect x="{D.f2(x - r)}" y="{D.f2(y - r)}" width="{D.f2(2 * r)}" height="{D.f2(2 * r)}" fill="{fill}"/>'
    if shape == "certify":
        return (f'<path d="M{D.f2(x)} {D.f2(y - r * 1.2)}L{D.f2(x + r * 1.2)} {D.f2(y)}L{D.f2(x)} {D.f2(y + r * 1.2)}'
                f'L{D.f2(x - r * 1.2)} {D.f2(y)}Z" fill="{fill}"/>')
    return (f'<path d="M{D.f2(x)} {D.f2(y - r * 1.15)}L{D.f2(x + r * 1.2)} {D.f2(y + r * .95)}H{D.f2(x - r * 1.2)}Z" '
            f'fill="{fill}"/>')


def shape_legend_icon(shape: str) -> str:
    return f'<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">{_shape_glyph(shape, 6, 6, 4.2, "#18213d")}</svg>'


def event_shape(e: C.Event) -> str | None:
    if e.kind in ("brief.validated", "brief.revised", "parts.chosen"):
        return "brief"
    if e.kind in ("variant.packed", "output.made"):
        return "pack"
    if e.kind == "certify.verdict":
        return "certify" if e.data.get("certified") else "fix"
    if e.kind == "check.result":
        return None if e.data.get("result", {}).get("passed") else "fix"
    if e.kind == "fix.proposed":
        return "fix"
    if e.kind == "note" and e.data.get("text", "").startswith("Run finished"):
        return "certify"
    return None


def _time_map(times: list[float], width: float, gap_w: float = 64.0):
    """Piecewise-linear time to x: quiet stretches longer than a fifth of the run (and 2 s) are squeezed to gap_w
    px and marked, as the gripper log squeezes its pauses. Returns (x(t), [(t0, t1, x0, x1)] squeezed)."""
    ts = sorted(set(times))
    span = max(1e-3, ts[-1] - ts[0]) if ts else 1.0
    gaps = [(a, b) for a, b in zip(ts, ts[1:]) if b - a > max(2.0, 0.2 * span)]
    lin = span - sum(b - a for a, b in gaps)
    k = (width - gap_w * len(gaps)) / max(1e-3, lin)
    if k <= 0:
        gaps, k = [], width / span
    t0 = ts[0] if ts else 0.0

    def x(t: float) -> float:
        acc, prev = 0.0, t0
        for a, b in gaps:
            if t <= a:
                break
            if t < b:
                return acc + (a - prev) * k + gap_w * (t - a) / (b - a)
            acc += (a - prev) * k + gap_w
            prev = b
        return acc + (t - prev) * k

    return x, [(a, b, x(a), x(b)) for a, b in gaps]


def swimlane(s: Story, ms: list[Milestone]) -> str:
    """The gripper's one time axis: numbered stages on top, a lane per actor, an event shape per kind."""
    r = s.run
    evs = s.d.events
    if not evs:
        return ""
    t0 = r.created_at
    rel = [max(0.0, (e.ts - t0).total_seconds()) for e in evs]
    lanes = [ln for ln in LANES if ln != "Agent" or any(lane_of(e) == "Agent" for e in evs)]
    W, left, right = 1184.0, 112.0, 28.0
    top, lane_h = 52.0, 30.0
    H = top + lane_h * len(lanes) + 40
    xmap, squeezed = _time_map([0.0] + rel, W - left - right)

    def X(t: float) -> float:
        return left + xmap(t)

    g = []
    yb = top + lane_h * len(lanes)
    for a, b, x0, x1 in squeezed:
        g.append(f'<rect x="{D.f2(left + x0)}" y="{D.f2(top - 2)}" width="{D.f2(x1 - x0)}" height="{D.f2(yb - top + 2)}" '
                 f'fill="url(#t2s-quiet)"/><text class="tl-q" x="{D.f2(left + (x0 + x1) / 2)}" y="{D.f2(yb + 32)}" '
                 f'text-anchor="middle">{esc(dur(b - a))} quiet</text>')
    for i, ln in enumerate(lanes):
        y = top + lane_h * i + lane_h / 2
        g.append(f'<text class="tl-lane" x="0" y="{D.f2(y + 4)}">{esc(ln)}</text>')
        g.append(f'<line x1="{left}" x2="{W - right}" y1="{D.f2(y)}" y2="{D.f2(y)}" stroke="#c9bfae" stroke-width="1"/>')
    g.append(f'<line x1="{left}" x2="{W - right}" y1="{D.f2(yb)}" y2="{D.f2(yb)}" stroke="#6e6a62"/>')
    # ticks: the start, the end of the run and both sides of each squeezed stretch, never closer than 56 px
    marks = sorted({0.0, max(rel)} | {a for a, _, _, _ in squeezed} | {b for _, b, _, _ in squeezed})
    lastx = -1e9
    for t in marks:
        x = X(t)
        if x - lastx < 56:
            continue
        lastx = x
        g.append(f'<line x1="{D.f2(x)}" x2="{D.f2(x)}" y1="{D.f2(yb)}" y2="{D.f2(yb + 5)}" stroke="#6e6a62"/>')
        g.append(f'<text class="tl-tick" x="{D.f2(x)}" y="{D.f2(yb + 18)}" text-anchor="middle">+{num(t, 1)} s</text>')
    # event marks
    for e, t in zip(evs, rel):
        sh = event_shape(e)
        ln = lane_of(e)
        if sh is None or ln not in lanes:
            continue
        y = top + lane_h * lanes.index(ln) + lane_h / 2
        fill = "#b42318" if sh == "fix" else ("#1e7a46" if sh == "certify" else "#18213d")
        g.append(f'<g><title>Event {e.seq}, {esc(offset(r, e.ts))}. {esc(no_dash(e.summary))}</title>'
                 f'{_shape_glyph(sh, X(t), y, 4.2, fill)}</g>')
    # numbered stages, pushed apart when they would touch and kept inside the axis, each tied to its time
    want = [X(max(0.0, (m.ts - t0).total_seconds())) for m in ms]
    pos: list[float] = []
    for x in want:
        pos.append(max(x, (pos[-1] + 24) if pos else x))
    hi = W - right
    for i in range(len(pos) - 1, -1, -1):
        lim = hi - 24 * (len(pos) - 1 - i)
        if pos[i] > lim:
            pos[i] = lim
    for m, x, cx in zip(ms, want, pos):
        g.append(f'<line x1="{D.f2(x)}" x2="{D.f2(cx)}" y1="{D.f2(top - 6)}" y2="26" stroke="#18213d" '
                 f'stroke-opacity=".45"/>')
        g.append(f'<g><title>Stage {m.n}. {esc(m.title)}</title><circle cx="{D.f2(cx)}" cy="15" r="10.5" fill="#18213d"/>'
                 f'<text class="tl-n" x="{D.f2(cx)}" y="19" text-anchor="middle">{m.n}</text></g>')
    span = max(rel)
    desc = (f"The run on one time axis, {dur(span)} from the brief to the last event: {plural(len(ms), 'numbered stage')} "
            f"and the events of {join_words([x.lower() for x in lanes])}"
            + (f", with {plural(len(squeezed), 'quiet stretch', 'quiet stretches')} squeezed" if squeezed else "") + ".")
    return (f'<div class="tl-scroll" tabindex="0" role="region" aria-label="Time axis"><svg class="tl" viewBox="0 0 {W} '
            f'{D.f2(H)}" width="{W}" height="{D.f2(H)}" role="img" aria-label="{esc(desc)}">{"".join(g)}</svg></div>')


def timeline_cards(s: Story, ms: list[Milestone]) -> str:
    r = s.run
    cards = []
    for m in ms:
        fig = ""
        if m.scene is not None:
            dr = D.render(m.scene, width=240, desc=f"Simplified drawing for stage {m.n}, {m.title}", cls="dwg thumb",
                          pad=8)
            fig = dr.svg
        else:
            fig = f'<div class="ms-glyph">{shape_legend_icon(m.shape)}</div>'
        st = mark(m.verdict) if m.verdict else ""
        cards.append(
            f'<li class="ms ms-{m.shape}"><div class="ms-line" aria-hidden="true"><span class="ms-dot"></span></div>'
            f'<div class="ms-fig">{fig}</div>'
            f'<p class="ms-when"><span class="ms-n">{m.n}</span>{esc(offset(r, m.ts))} · {esc(clock(m.ts))}</p>'
            f'<p class="ms-title">{shape_legend_icon(m.shape)}<span>{esc(m.title)}</span></p>'
            f'<p class="ms-who">{esc(m.lane)}, {esc(m.who)} · {ev_range(m.seqs)}</p>{st}</li>')
    return f'<ol class="ms-grid">{"".join(cards)}</ol>'


def timeline_section(s: Story) -> str:
    ms = milestones(s)
    legend = "".join(f'<li>{shape_legend_icon(k)}{esc(v)}</li>' for k, v in SHAPE_WORD.items())
    lanes_used = sorted({m.lane for m in ms}, key=LANES.index)
    lead = (f"{plural(len(ms), 'stage')} from the brief to the last event, on one time axis. Each stage says who "
            f"acted ({join_words([x.lower() for x in lanes_used])}) and links its events.")
    return (f'<div class="block" id="timeline">{label("Timeline")}<p class="lede">{esc(lead)}</p>'
            f'<ul class="legend shapes" aria-label="Event shapes">{legend}</ul>{swimlane(s, ms)}'
            f'{timeline_cards(s, ms)}</div>')


# ============================================================================================ how the layout is decided
def decided_section(s: Story) -> str:
    r = s.run
    env = r.envelope
    room_lo, room_hi, avoid, src = _room(s)
    keep = _com_box(s)
    rails = [b for b in avoid if (b[1][0] - b[0][0]) < 12 and (b[1][1] - b[0][1]) < 12]
    harness = [b for b in avoid if b not in rails]
    room = [h - lo for lo, h in zip(room_lo, room_hi)]
    iso = D.Iso(env.lo_mm, env.hi_mm, flip=s.flip)

    def on_top(lo: list[float], hi: list[float], along: float) -> list[float]:
        """A point on a box's top face, `along` of the way down its long axis as drawn (0 = upper left)."""
        blo, bhi = iso.box(lo, hi)
        p = [(x + y) / 2 for x, y in zip(lo, hi)]
        p[iso.w] = hi[iso.w]
        p[iso.u] = (blo[0] + along * (bhi[0] - blo[0])) / iso.su
        return p

    tags = [D.Tag("Room", mm3(room), "mm", anchor=on_top(room_lo, room_hi, 0.12), swatch=D.MAY_USE)]
    kb = [h - lo for lo, h in zip(*keep)] if keep else None
    if keep:
        tags.append(D.Tag("Centre-of-mass box", mm3(kb), "mm", anchor=on_top(keep[0], keep[1], 0.5),
                          swatch=D.MUST_KEEP, swatch_kind="outline"))
    if rails:
        def nearness(b):
            blo, bhi = iso.box(*b)
            return (blo[1] + bhi[1]) / 2 + (blo[2] + bhi[2]) / 2
        rl, rh = max(rails, key=nearness)
        side = sorted(h - lo for lo, h in zip(rl, rh))[0]
        tags.append(D.Tag("Corner rails", num(side, 1), "mm square", anchor=on_top(rl, rh, 0.25), swatch_kind="hatch"))
    if harness:
        hl, hh = harness[0]
        w = sorted(h - lo for lo, h in zip(hl, hh))
        tags.append(D.Tag("Harness channel", f"{num(w[0], 1)} × {num(w[1], 1)}", "mm", anchor=on_top(hl, hh, 0.8),
                          swatch_kind="hatch"))
    scene = D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, may_use=(room_lo, room_hi),
                    must_keep=[keep] if keep else [], must_avoid=avoid)
    space = _where(r) if _custom(s) else f"the {env.form_factor}"
    keep_txt = (f"the centre-of-mass box they must keep the centre of mass inside ({mm3(kb)} mm)" if keep else
                "no centre-of-mass box, because the brief gives none")
    dr = D.render(scene, width=760, max_h=560, desc=(f"Simplified drawing of the design space of {space}: the room parts "
                                                     f"may use ({mm3(room)} mm), {keep_txt} and the regions they must "
                                                     "avoid"),
                  tags=tags, tag_room=140, cls="dwg big", shadow=True)
    if _custom(s):
        src_txt = (f"Read from {src}." if src else "Drawn from the brief's container.")
        cap = (f"Simplified drawing, lying on its side with the long axis to the lower right. {src_txt} The room is "
               "the inside of your container less the wall clearance; it has no CubeSat rails or harness channel. "
               + ("The centre-of-mass box is the brief's own." if keep else "The brief gives no centre-of-mass box."))
    else:
        src_txt = (f"Read from {src}." if src else "The run folder has no geometry.json, so the drawing uses the outer "
                   "envelope and leaves out the rails and the harness channel.")
        cap = (f"Simplified drawing, lying on its side with the long axis to the lower right. {src_txt} The "
               f"centre-of-mass box is the CDS box ({plain_words(env.source)}).")
    legend = ('<ul class="legend ds" aria-label="Design space colours">'
              '<li><i class="sw sw-may"></i>May use</li><li><i class="sw sw-keep"></i>Must keep</li>'
              '<li><svg class="sw" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><rect x=".5" y=".5" '
              'width="9" height="9" fill="url(#t2s-hatch)" stroke="#c0471a"/></svg>Must avoid</li></ul>')
    budgets = sorted({v.budget_evals for v in s.d.variants.values() if v.packer != "proposed"})
    budget = (f"{grouped(budgets[0])} evaluations" if len(budgets) == 1 else
              (f"{grouped(budgets[0])} to {grouped(budgets[-1])} evaluations" if budgets else "its budget"))
    props = [v for v in s.d.variants.values() if v.packer == "proposed"]
    avoid_words = []
    if rails:
        avoid_words.append(f"the {plural(len(rails), 'corner rail')}")
    if harness:
        avoid_words.append("the harness channel")
    paras = [
        "Every layout in this run comes out of a packer or a proposal, never a sketch.",
        ("The packer is given a volume it may use"
         + (", a box the centre of mass must stay inside" if keep else "")
         + f" and the regions it must avoid{', ' + join_words(avoid_words) if avoid_words else ''}."
         + " It searches over the order, orientation and "
         "placement rule of the parts; its decoder places them one at a time, and the search keeps the best layout it "
         f"finds within {budget}."),
        ("The certifier then checks every gap, the mass and the centre of mass. It proves each gap on the shape the "
         "run has for each part: the part's own mesh where there is one, otherwise a box of its catalog size, which "
         "contains the real part. Masses are the catalog's or the brief's figures; nothing is weighed. Only the "
         "certify gate, the same one the benchmark uses, can call a layout certified."),
        ("That makes the process deterministic. The same brief, try and budget always give the same layout, so when a "
         "layout changes, an input changed."),
    ]
    if props:
        paras.append(f"{plural(len(props), 'proposed layout')} skipped the packer. Their poses were given through "
                     "propose_layout and checked by the same certifier.")
    elif not s.agent_driven():
        paras.append("No language model placed a part.")
    text = "".join(f"<p>{esc(p)}</p>" for p in paras)
    return (f'<div class="block" id="decided">{label("How the layout is decided")}<div class="split"><div class="prose">'
            f'{text}</div><div class="split-fig">{drawing_with_tags(dr, esc(cap))}{legend}</div></div></div>')


# ============================================================================================ variants band
def variant_tile(s: Story, v: C.VariantRecord, rank: int) -> str:
    m = v.metrics
    facts = []
    if m:
        facts.append(f"fill {num(m.fill_pct, 1)} %")
        if m.min_clearance_mm is not None and m.min_clearance_mm < 0:
            facts.append("parts overlap")
        elif m.min_clearance_mm is not None:
            facts.append(f"gap {'' if m.min_clearance_exact else '≥ '}{num(m.min_clearance_mm, 1)} mm")
        if m.com_offset_mm is not None:
            facts.append(f"CoM {num(m.com_offset_mm, 1)} mm off centre")
    elif v.status in ("timed_out", "failed"):
        facts.append(v.status.replace("_", " "))
    if v.placements:
        dr = D.render(variant_scene(s, v, dark=True), width=300, cls="dwg thumb dark", dark=True,
                      desc=f"Simplified drawing of {s.label(v)}, {plural(len(v.placements), 'placed part')}")
        fig = dr.svg
    else:
        fig = '<div class="no-layout">No layout</div>'
    return (f'<li class="vt" id="v-{esc(v.variant_id)}"><div class="vt-fig">{fig}</div><p class="vt-h"><span class="vt-r">'
            f'{rank}</span>{esc(s.label(v))} <code>{esc(v.variant_id)}</code></p>'
            f'{mark(v.verdict, v.checks_passed, v.checks_total, dark=True)}<p class="vt-f">{esc(" · ".join(facts))}</p>'
            f'</li>')


def variants_band(s: Story) -> str:
    rows = s.ranked()
    n_cert = sum(x.certified for x in rows)
    tiles = "".join(variant_tile(s, s.d.variants[x.variant_id], i) for i, x in enumerate(rows, 1))
    lead = ("Every layout of the run, failed ones included, ranked certified first and then by fill; an uncertified "
            "layout never ranks above a certified one.")
    return (f'<section class="band" id="variants" aria-labelledby="variants-h"><div class="wrap">'
            f'<p class="lbl lbl-dark" id="variants-h"><span class="sq" aria-hidden="true"></span>'
            f'{plural(len(rows), "variant")} · {n_cert} certified</p><p class="band-lede">{esc(lead)}</p>'
            f'<ol class="vt-grid">{tiles}</ol>{subsystem_legend(s, dark=True)}</div></section>')


# ============================================================================================ step drawings
def _thin(items: list, k: int) -> list:
    """At most k items: the first, the last and the rest evenly spaced."""
    if len(items) <= k:
        return list(items)
    idx = sorted({round(i * (len(items) - 1) / (k - 1)) for i in range(k)})
    return [items[i] for i in idx]


def steps_section(s: Story) -> str:
    best = s.best()
    head = label("Step drawings")
    if best is None:
        return f'<div class="block" id="steps">{head}<p class="lede">The run has no layout to draw step by step.</p></div>'
    if best.packer == "proposed":
        return (f'<div class="block" id="steps">{head}<p class="lede">{esc(s.label(best))} is a proposed layout. Its '
                'poses were given through propose_layout and then checked, so there is no placement order or search to '
                'draw.</p></div>')
    st = s.d.steps(best.variant_id)
    if not st:
        return (f'<div class="block" id="steps">{head}<p class="lede">{esc(s.label(best))} was packed before V4 recorded '
                'placement steps, so the order the parts went in and the better layouts the search found are not drawn. '
                'Runs packed since then carry them in variants/&lt;id&gt;/steps.json.</p></div>')
    if st.get("schema") != STEPS_SCHEMA:
        return (f'<div class="block" id="steps">{head}<p class="lede">steps.json for {esc(best.variant_id)} has schema '
                f'{esc(st.get("schema"))}, not {STEPS_SCHEMA}, so it is not drawn.</p></div>')
    if not st.get("available"):
        reason = st.get("reason") or "no reason recorded"
        return (f'<div class="block" id="steps">{head}<p class="lede">No step drawings for {esc(s.label(best))}. '
                f'{esc(no_dash(str(reason)))}</p></div>')
    env = s.run.envelope
    out = [f'<div class="block" id="steps">{head}']
    others = [vid for vid in s.d.variants if vid != best.variant_id and s.steps_ok(vid)]
    lead = (f"Recorded steps of {s.label(best)}, the layout {esc(s.first_words())}, from {file_ref(s.d, f'variants/{best.variant_id}/steps.json')}. "
            "Each sheet is a simplified drawing of a recorded frame, not an animation made afterwards.")
    if others:
        lead += f" {plural(len(others), 'other variant')} also recorded steps; they are not drawn here."
    out.append(f'<p class="lede">{lead}</p>')
    # placement order
    pl = st.get("placement") or {}
    frames = [f for f in (pl.get("frames") or []) if isinstance(f, dict)]
    if frames:
        how = no_dash(str(pl.get("how") or ""))
        order_note = ("" if pl.get("is_decoder_order") else
                      " This is a display order; the packer did not record its sequence.")
        shown = _thin(list(enumerate(frames)), 12)
        sheets = []
        placed: list[D.Box] = []
        boxes_at: dict[int, list[D.Box]] = {}
        for i, f in enumerate(frames):
            pid = str(f.get("part_id", ""))
            w = f.get("why") if isinstance(f.get("why"), dict) else None
            # where the packer first put it (before any centre-of-mass shift), as `how` and the notes say
            b = (([float(x) for x in w["decoded_min_mm"]], [float(x) for x in w["decoded_max_mm"]]) if w
                 else pose_box(s, pid, f.get("pose")))
            placed = [D.Box(x.lo, x.hi, colour=x.colour, label=x.label, part_id=x.part_id) for x in placed]
            if b is not None:
                placed.append(D.Box(b[0], b[1], colour=part_colour(s, pid), label=s.name(pid), part_id=pid,
                                    highlight=True))
            boxes_at[i] = list(placed)
        for i, f in shown:
            pid = str(f.get("part_id", ""))
            dr = D.render(D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, parts=boxes_at[i]), width=240, cls="dwg thumb",
                          desc=f"Simplified drawing, part {i + 1} of {len(frames)} placed, {s.name(pid)}")
            note = no_dash(str(f.get("note") or ""))
            sheets.append(f'<li class="sheet">{dr.svg}<p class="sheet-t">Placement · part {i + 1} of {len(frames)}</p>'
                          f'<p class="sheet-n">{esc(s.name(pid))}</p>'
                          + (f'<p class="sheet-x">{esc(note)}</p>' if note else "") + "</li>")
        thin_note = (f" Showing {len(shown)} of {len(frames)} frames, the first, the last and the rest evenly spaced."
                     if len(shown) < len(frames) else "")
        out.append(f'<h3 class="h3">The order the parts went in</h3><p class="note">{esc(how)}{esc(order_note)}'
                   f'{esc(thin_note)}</p><ol class="sheets">{"".join(sheets)}</ol>')
    # search improvements
    se = st.get("search") or {}
    imps = [x for x in (se.get("improvements") or []) if isinstance(x, dict)]
    if imps:
        rec, kept, drop = se.get("recorded"), se.get("kept"), se.get("dropped")
        total = se.get("evals_total")
        shown = _thin(imps, 12)
        # The first frame, the first that breaks no rule and the last are drawn; the others sit behind a click, so
        # the record never shows a wall of near-identical score lines.
        first_ok = next((x for x in shown if not ((x.get("score") or {}).get("cv") or 0) > 0), None)
        key_ids = {id(shown[0]), id(shown[-1])} | ({id(first_ok)} if first_ok is not None else set())
        sheets = []
        more: list[str] = []
        for x in shown:
            boxes = []
            poses = x.get("poses") or {}
            for pid in x.get("placed") or list(poses):
                b = pose_box(s, str(pid), poses.get(pid))
                if b is not None:
                    boxes.append(D.Box(b[0], b[1], colour=part_colour(s, str(pid)), label=s.name(str(pid)),
                                       part_id=str(pid)))
            # Labelled by the recorded frame (t2s-steps/1: index of recorded), so a thinned list still names it right.
            pos = x.get("index") if isinstance(x.get("index"), int) else imps.index(x) + 1
            of = rec if isinstance(rec, int) and rec >= len(imps) else len(imps)
            dr = D.render(D.Scene(lo=env.lo_mm, hi=env.hi_mm, flip=s.flip, parts=boxes), width=240, cls="dwg thumb",
                          desc=f"Simplified drawing of recorded improvement {pos} of {of}")
            sc = x.get("score") or {}
            ev = x.get("evals")
            note = no_dash(str(x.get("note") or ""))
            (sheets if id(x) in key_ids else more).append(
                f'<li class="sheet">{dr.svg}<p class="sheet-t">Improvement {pos} of {of}</p>'
                f'<p class="sheet-n">{esc(grouped(int(ev)) if isinstance(ev, (int, float)) else ev)} '
                f'{"evaluation" if isinstance(ev, (int, float)) and int(ev) == 1 else "evaluations"} · '
                + ('still breaks a rule' if (sc.get("cv") or 0) > 0 else f'score {esc(num(sc.get("g"), 4))}')
                + '</p>'
                + (f'<p class="sheet-x">{esc(note)}</p>' if note else "") + "</li>")
        counts = []
        if isinstance(rec, int) and isinstance(kept, int):
            counts.append(f"The search recorded {plural(rec, 'improvement')} and kept {kept}"
                          + (f"; {drop} were dropped to keep the record short." if drop else "."))
        if isinstance(total, (int, float)):
            counts.append(f"It used {grouped(int(total))} evaluations in all.")
        how = no_dash(str(se.get("how") or ""))
        thin_note = (f" Showing {len(shown)} of {len(imps)} kept frames, the first, the last and the rest evenly spaced."
                     if len(shown) < len(imps) else "")
        key_note = (" Drawn here are the first layout, the first that breaks no rule and the last; the others are "
                    "one click away." if more else "")
        rest = (f'<details class="raw more-sheets"><summary>The other {plural(len(more), "recorded frame")}</summary>'
                f'<ol class="sheets">{"".join(more)}</ol></details>' if more else "")
        out.append(f'<h3 class="h3">The better layouts the search found</h3><p class="note">{esc(" ".join(counts))} '
                   f'{esc(plain_how(how))} A layout that breaks a rule always loses to one that breaks none; between those, the '
                   f'lower score wins.{esc(thin_note)}{esc(key_note)}</p>'
                   f'{score_chart(imps, total)}<ol class="sheets">{"".join(sheets)}</ol>{rest}')
    out.append("</div>")
    return "".join(out)


def score_chart(imps: list[dict], total: Any) -> str:
    pts = []
    for x in imps:
        sc = x.get("score") or {}
        ev, g, cv = x.get("evals"), sc.get("g"), sc.get("cv")
        # only layouts that break no rule: a broken layout's weighted score is not what decides it, and plotting
        # it would draw the first, broken layout as the best
        if (isinstance(ev, (int, float)) and isinstance(g, (int, float)) and math.isfinite(g)
                and not (isinstance(cv, (int, float)) and cv > 0)):
            pts.append((float(ev), float(g), cv))
    if len(pts) < 2:
        return ""
    W, H, L, R, T, B = 720.0, 150.0, 56.0, 16.0, 12.0, 30.0
    xmax = float(total) if isinstance(total, (int, float)) and total > 0 else max(p[0] for p in pts)
    xmax = max(xmax, max(p[0] for p in pts), 1.0)
    gmin, gmax = min(p[1] for p in pts), max(p[1] for p in pts)
    if gmax - gmin < 1e-12:
        gmax = gmin + 1.0

    def X(v: float) -> float:
        return L + (W - L - R) * v / xmax

    def Y(v: float) -> float:
        return T + (H - T - B) * (gmax - v) / (gmax - gmin)

    d = f"M{D.f2(X(pts[0][0]))} {D.f2(Y(pts[0][1]))}"
    for (_, g0, _), (e1, g1, _) in zip(pts, pts[1:]):
        d += f"H{D.f2(X(e1))}V{D.f2(Y(g1))}"
    d += f"H{D.f2(X(xmax))}"
    dots = "".join(f'<circle cx="{D.f2(X(e))}" cy="{D.f2(Y(g))}" r="3.5" fill="#18213d"><title>{grouped(int(e))} '
                   f'evaluations, score {esc(num(g, 4))}</title></circle>' for e, g, cv in pts)
    axes = (f'<line x1="{L}" x2="{W - R}" y1="{H - B}" y2="{H - B}" stroke="#6e6a62"/>'
            f'<text class="tl-tick" x="{L}" y="{H - 10}">0</text>'
            f'<text class="tl-tick" x="{W - R}" y="{H - 10}" text-anchor="end">{grouped(int(xmax))} evaluations</text>'
            # the axis is stretched to the recorded scores, so it is labelled relative (figures on hover)
            f'<text class="tl-tick" x="{L - 8}" y="{D.f2(Y(gmax) + 4)}" text-anchor="end"><title>score '
            f'{esc(num(gmax, 6))}</title>higher</text>'
            f'<text class="tl-tick" x="{L - 8}" y="{D.f2(Y(gmin) + 4)}" text-anchor="end"><title>score '
            f'{esc(num(gmin, 6))}</title>lower</text>')
    desc = (f"Relative score of each recorded improvement against evaluations, lower is better, {len(pts)} points, "
            f"from {num(pts[0][1], 4)} to {num(pts[-1][1], 4)}")
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{esc(desc)}">'
            f'{axes}<path d="{d}" fill="none" stroke="#18213d" stroke-width="1.5"/>{dots}</svg>')


# ============================================================================================ issue log
@dataclass
class Issue:
    ts: datetime
    seqs: list[int]
    what: str
    whose: str
    cost: str
    stands: str            # one or more sentences
    kind: str              # ok (fixed) | fail (open) | maybe (inconclusive) | none (known limit)
    word: str              # Fixed | Open | Inconclusive | Known limit
    detail: str = ""       # html (payloads, hints), escaped


def _maker(s: Story, v: C.VariantRecord) -> str:
    if v.packer == "proposed":
        pk = s.first_event(v.variant_id, "variant.packed")
        if pk is not None and pk.actor.model:
            return f"Agent ({pk.actor.model})"
        return "Proposer, through propose_layout"
    from .names import kind
    return f"{kind(v.packer)} packer"


def _payload_html(s: Story, fs: list, owners: dict[int, C.VariantRecord] | None = None) -> str:
    """Each distinct hint once, then each distinct failure payload exactly as the certifier recorded it."""
    hints: list[str] = []
    pays: list[str] = []
    for f in fs:
        if isinstance(f, C.Failure):
            hs = hint_sentence(s, f, (owners or {}).get(id(f)))
            if hs and hs not in hints:
                hints.append(hs)
            js = json.dumps(f.model_dump(mode="json", exclude_none=True), indent=1)
            if js not in pays:
                pays.append(js)
    if not pays:
        return ""
    summary = "Failure payload" if len(pays) == 1 else f"{len(pays)} failure payloads"
    return ("".join(f'<p class="hint">{esc(h)}</p>' for h in hints)
            + f'<details class="raw"><summary>{summary}</summary>'
            + "".join(f"<pre>{esc(x)}</pre>" for x in pays) + "</details>")


def issues(s: Story) -> list[Issue]:
    out: list[Issue] = []
    r = s.run
    for e in s.by_kind.get("brief.validated", []):
        if not e.data.get("ok"):
            out.append(Issue(e.ts, [e.seq], no_dash(e.summary), "Brief", "The run could not start.",
                             "Open. The brief needs the fixes listed in the event.", "fail", "Open"))
        elif e.data.get("unsupported_reason"):
            out.append(Issue(e.ts, [e.seq], no_dash(str(e.data["unsupported_reason"])), "Brief",
                             "The brief is valid but not runnable yet.", "Open.", "fail", "Open"))
    for e in s.notes("parts"):
        text = no_dash(e.data.get("text", ""))
        if "No imported CAD" in text or "box of its" in text:
            out.append(Issue(e.ts, [e.seq], text, "Builder catalog",
                             "Those parts are packed and checked as boxes of their catalog size, a simplified shape.",
                             "Known limit. The boxes contain the real parts, so a gap measured on them is not smaller "
                             "than the real one.", "none", "Known limit"))
        elif "Builder" in text or e.actor.who.startswith("builder"):
            out.append(Issue(e.ts, [e.seq], text, "V3's Builder", "A part was filled in or left out by the Builder.",
                             "Known limit. Shown as recorded.", "none", "Known limit"))
    # failed checks: grouped by who made the layout and which check failed (across variants), then checks of the
    # same layouts that fail on one recorded cause (the same failure payload) are merged into one row
    groups: dict[tuple[str, str], list[C.VariantRecord]] = {}
    order: list[tuple[str, str]] = []
    for v in s.d.variants.values():
        if v.status in ("timed_out", "failed") and not v.checks:
            pk = s.first_event(v.variant_id, "variant.packed")
            why = "; ".join(no_dash(x) for x in v.violations) or "no reason recorded"
            out.append(Issue(pk.ts if pk else r.created_at, [pk.seq] if pk else [],
                             f"{s.label(v)} {v.status.replace('_', ' ')} before it had a layout ({why}).",
                             _maker(s, v), "1 layout not certified.", "Open.", "fail", "Open"))
            continue
        for c in v.checks:
            if c.passed:
                continue
            key = (v.variant_id if v.packer == "proposed" else _maker(s, v), c.check)
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(v)

    def payload_sig(v: C.VariantRecord, check: str) -> str | None:
        f = next((x for x in v.failures if x.check == check and isinstance(x, C.Failure)), None)
        return None if f is None else json.dumps(f.model_dump(mode="json", exclude={"check"}), sort_keys=True)

    merged: list[tuple[list[str], list[C.VariantRecord]]] = []
    sigs: dict[tuple, int] = {}
    for key in order:
        vs = groups[key]
        sig = payload_sig(vs[0], key[1])
        mk = (key[0], tuple(v.variant_id for v in vs), sig)
        if sig is not None and mk in sigs:
            merged[sigs[mk]][0].append(key[1])
        else:
            if sig is not None:
                sigs[mk] = len(merged)
            merged.append(([key[1]], vs))

    def chk(v: C.VariantRecord, name: str) -> C.CheckResult:
        return next(c for c in v.checks if c.check == name)

    for checks, vs in merged:
        v0 = vs[0]
        c0 = chk(v0, checks[0])
        labels = [check_label(c) for c in checks]
        lab0 = labels[0][:1].lower() + labels[0][1:]
        what = (f"The {lab0}{'' if lab0.endswith('check') else ' check'} fails. " if len(labels) == 1 else
                f"{plural(len(labels), 'check')} fail on one cause ({'; '.join(x[:1].lower() + x[1:] for x in labels)}). ")
        what += no_dash(c0.sentence)
        evs = [s.check_event(v.variant_id, c) for v in vs for c in checks]
        seqs = [e.seq for e in evs if e is not None]
        ts = min((e.ts for e in evs if e is not None), default=r.created_at)
        if len(vs) > 1:
            nums = [chk(v, checks[0]).measured for v in vs]
            nums = [x for x in nums if isinstance(x, (int, float)) and not isinstance(x, bool)]
            rng = ""
            if nums and len(set(nums)) > 1 and c0.unit:
                rng = f", measured {num(min(nums))} to {num(max(nums))} {c0.unit}"
            what += f" The same in {join_words([s.label(v) for v in vs])}{rng}."
        # A row merged on one cause carries only the payloads of that cause, so a hint for another problem of the same
        # check (the centre of mass, in a row about unplaced parts) is never offered as its fix.
        sig0 = payload_sig(v0, checks[0]) if len(checks) > 1 else None

        def on_cause(f: Any) -> bool:
            if sig0 is None or not isinstance(f, C.Failure):
                return True
            return json.dumps(f.model_dump(mode="json", exclude={"check"}), sort_keys=True) == sig0
        owners: dict[int, C.VariantRecord] = {}
        fs_all = []
        for v in vs:
            for f in v.failures:
                if f.check in checks and on_cause(f):
                    fs_all.append(f)
                    owners[id(f)] = v
        inconclusive = any(chk(v, c).level == "INDETERMINATE" for v in vs for c in checks) or any(
            isinstance(f, C.Failure) and f.level == "INDETERMINATE" for v in vs for f in v.failures if f.check in checks)
        proven = all(chk(v, c).conclusive is True for v in vs for c in checks)
        cost = f"{plural(len(vs), 'layout')} not certified."
        fix, base = None, None
        for v in vs:
            fix = s.fixed_by(v.variant_id)
            if fix:
                base = v
                break
        if fix is not None and base is not None:
            hints: dict[str, C.Hint] = {}
            for f in base.failures:
                if isinstance(f, C.Failure) and f.hint is not None and f.parts:
                    hints.setdefault(f.parts[-1], f.hint)
            moved = " ".join(change_sentence(s, ch, hints) for ch in s.pose_changes(base, fix))
            fixes = [e for e in s.by_kind.get("fix.proposed", []) if e.data.get("new_variant_id") == fix.variant_id]
            fx_ev = s.first_event(fix.variant_id, "variant.packed")
            stands = (f"Fixed by proposal {fix.variant_id}, which passes all {fix.checks_total} checks. "
                      f"{fix.variant_id} answers the certifier's feedback on {base.variant_id}. {moved}").strip()
            if fixes:
                stands += " " + " ".join(no_dash(e.summary) for e in fixes)
            seqs += [x.seq for x in fixes] + ([fx_ev.seq] if fx_ev else [])
            kind, word = "ok", "Fixed"
        elif inconclusive:
            stands = ("Inconclusive because the certifier could not settle the pair either way (level INDETERMINATE), "
                      "so the layout is not certified.")
            kind, word = "maybe", "Inconclusive"
        else:
            nxt = s.next_proposal(vs[-1].variant_id) if vs[-1].packer == "proposed" else None
            other = [x for x in s.d.variants.values() if x.certified and x.packer not in ("proposed", v0.packer)
                     and v0.packer != "proposed"]
            if proven:
                stands = "Open. The certifier proved that no layout of these parts can pass, so the parts have to change."
            elif all(c in LAYOUT_FREE for c in checks):
                stands = ("Open. This check depends only on the parts, not on where they sit, so every layout of these "
                          "parts fails it and the parts have to change.")
            elif nxt is not None:
                ch = s.pose_changes(v0, nxt)
                hints = {}
                for f in v0.failures:
                    if isinstance(f, C.Failure) and f.hint is not None and f.parts:
                        hints.setdefault(f.parts[-1], f.hint)
                stands = (f"Open. {s.label(nxt)} tried again and is "
                          f"{'certified' if nxt.certified else 'not certified either'}. "
                          + " ".join(change_sentence(s, x, hints) for x in ch)).strip()
            elif other:
                stands = (f"Open for the {names_kind(v0.packer)} packer. {s.label(other[0])} packs the same parts and passes, so "
                          "the run is certified without it.")
            elif s.run.verdict == "certified":
                stands = "Open for this layout. The run is certified by another layout."
            else:
                stands = "Open."
            kind, word = "fail", "Open"
        out.append(Issue(ts, sorted(set(seqs)), what, _maker(s, v0), cost, stands, kind, word,
                         _payload_html(s, fs_all, owners)))
    out.sort(key=lambda i: (i.ts, i.seqs[0] if i.seqs else 0))
    return out


def issue_section(s: Story) -> str:
    rows = issues(s)
    n = Counter(i.word for i in rows)
    if rows:
        bits = [f"{n[w]} {w.lower() if w != 'Known limit' else ('known limit' if n[w] == 1 else 'known limits')}"
                for w in ("Fixed", "Open", "Inconclusive", "Known limit") if n.get(w)]
        lede = (f"{plural(len(rows), 'issue')} {'is' if len(rows) == 1 else 'are'} logged from this run's events. "
                f"{join_words(bits).capitalize()}.")
    else:
        lede = "No issue is logged. Every layout passed every check, and no part was simplified."
    trs = []
    for i in rows:
        trs.append(
            f'<tr><td data-label="When" class="when"><span><span class="w1">{esc(offset(s.run, i.ts))}</span>'
            f'<span class="w2">{esc(clock(i.ts))}</span></span></td>'
            f'<td data-label="What happened"><p>{esc(i.what)}</p>{i.detail}</td>'
            f'<td data-label="Whose">{esc(i.whose)}</td>'
            f'<td data-label="What it cost and where it stands"><p>{esc(i.cost)}</p>'
            f'<p class="stands">{status(i.kind, i.word)}<span>{esc(i.stands.removeprefix(i.word + ".").strip())}</span>'
            f'</p><p class="evs">{ev_range(i.seqs)}</p></td></tr>')
    table = ('<div class="tablewrap"><table class="t log"><thead><tr><th>When</th><th>What happened</th><th>Whose</th>'
             f'<th>What it cost and where it stands</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
             if rows else "")
    return (f'<section class="sec" id="issues" aria-labelledby="issues-h"><div class="wrap">{RULE}'
            f'<h2 id="issues-h">Issue log</h2><p class="lede">{esc(lede)}</p>{table}{token_table(s)}</div></section>')


def token_table(s: Story) -> str:
    evs = [e for e in s.d.events if e.cost and (e.cost.tokens or e.cost.usd)]
    if not evs:
        return ""
    trs = "".join(f'<tr><td data-label="When">{esc(offset(s.run, e.ts))}</td><td data-label="What">'
                  f'{esc(no_dash(e.summary))}</td><td data-label="Who">{esc(e.actor.who)}</td>'
                  f'<td data-label="Model">{esc(e.actor.model or "")}</td>'
                  f'<td data-label="Tokens" class="num">{grouped(e.cost.tokens)}</td>'
                  f'<td data-label="US$" class="num">{num(e.cost.usd, 2)}</td></tr>' for e in evs)
    tok, usd = s.tokens()
    return (f'<h3 class="h3">Token use</h3><p class="note">Counted from the cost field of each event that carries one.</p>'
            '<div class="tablewrap"><table class="t"><thead><tr><th>When</th><th>What</th><th>Who</th><th>Model</th>'
            f'<th class="num">Tokens</th><th class="num">US$</th></tr></thead><tbody>{trs}</tbody><tfoot><tr>'
            f'<td colspan="4">Total</td><td class="num">{grouped(tok)}</td><td class="num">{num(usd, 2)}</td></tr>'
            '</tfoot></table></div>')


# ============================================================================================ latest layout
def latest_section(s: Story) -> str:
    best = s.best()
    head = (f'<section class="sec" id="latest" aria-labelledby="latest-h"><div class="wrap">{RULE}'
            f'<h2 id="latest-h">Latest layout</h2>')
    if best is None:
        return head + '<p class="lede">The run has no layout yet.</p></div></section>'
    env = s.run.envelope
    m = best.metrics
    flagged = {p for f in best.failures if isinstance(f, C.Failure) for p in f.parts}
    scene = variant_scene(s, best, flagged=flagged)
    keep = _com_box(s)
    scene.must_keep = [keep] if keep else []
    tags: list[D.Tag] = []
    placed = {p.part_id: p for p in best.placements}
    if m and m.min_clearance_pair and len(m.min_clearance_pair) == 2 and all(x in placed for x in m.min_clearance_pair):
        a, b = (placed[x] for x in m.min_clearance_pair)
        ca = [(x + y) / 2 for x, y in zip(a.world_min_mm, a.world_max_mm)]
        cb = [(x + y) / 2 for x, y in zip(b.world_min_mm, b.world_max_mm)]
        pa = [min(max(cb[i], a.world_min_mm[i]), a.world_max_mm[i]) for i in range(3)]
        pb = [min(max(ca[i], b.world_min_mm[i]), b.world_max_mm[i]) for i in range(3)]
        scene.gap = (pa, pb)
        tags.append(D.Tag("Smallest gap", ("" if m.min_clearance_exact else "≥ ") + num(m.min_clearance_mm, 1), "mm",
                          anchor=[(x + y) / 2 for x, y in zip(pa, pb)]))
    if m and m.com_mm is not None:
        scene.com = m.com_mm
        out = 0.0
        if keep:
            klo, khi = keep
            out = max([max(klo[i] - m.com_mm[i], m.com_mm[i] - khi[i]) for i in range(3)] + [0.0])
        if out > 0:   # the brief's distance can pass while the box fails: say the failing one
            tags.append(D.Tag("Centre of mass", num(out, 1), f"mm outside {_box_name(s)}", anchor=m.com_mm,
                              swatch_kind="fail"))
        else:
            tags.append(D.Tag("Centre of mass", num(m.com_offset_mm, 1), "mm off centre", anchor=m.com_mm,
                              swatch=D.MUST_KEEP, swatch_kind="outline"))
    if m:
        unit = f"kg of {num(m.mass_limit_kg, 2)} kg" if m.mass_limit_kg is not None else "kg"
        tags.append(D.Tag("Mass", num(m.mass_kg, 3), unit))
    kind = "ok" if best.certified else "fail"
    tags.append(D.Tag(f"{best.checks_passed} of {best.checks_total} checks pass", "", "", swatch_kind=kind))
    dr = D.render(scene, width=920, tags=tags, tag_room=160, cls="dwg big pick-target", shadow=True, max_h=620,
                  desc=(f"Simplified drawing of {s.label(best)}, {plural(len(best.placements), 'placed part')} in "
                        + (_where(s.run) if _custom(s) else f"the {env.form_factor} envelope")
                        + ", with the smallest gap and the centre of mass" + (" and its box" if keep else "")))
    cap = (f"Simplified drawing of {esc(s.label(best))}. Parts are their recorded boxes, coloured by job"
           + (", with the centre-of-mass box in blue." if keep else ".")
           + (" Outlined parts are named by a failed check." if flagged else ""))
    buttons = ['<button type="button" class="pk" aria-pressed="true" data-part="">Assembly</button>']
    for p in best.placements:
        buttons.append(f'<button type="button" class="pk" aria-pressed="false" data-part="{esc(p.part_id)}">'
                       f'{esc(s.name(p.part_id))}</button>')
    picker = f'<div class="picker" role="group" aria-label="Show one part">{"".join(buttons)}</div>'
    lead = (f"{s.label(best)} is ranked first in this run, and the BOM is for it.{s.tie_sentence()} "
            + (f"It passes all {best.checks_total} checks." if best.certified else
               f"It is not certified. {best.checks_passed} of {best.checks_total} checks pass."))
    # checks table
    trs = []
    for c in best.checks:
        e = s.check_event(best.variant_id, c.check)
        meas = qty_unit(c.measured, c.unit) if c.measured is not None else ""
        if (c.check == C.MIN_CLEARANCE and m and not m.min_clearance_exact and meas
                and isinstance(c.measured, (int, float)) and c.measured >= 0):
            meas = "at least " + meas
        lim = qty_unit(c.limit, c.unit) if c.limit is not None else ""
        if c.check == C.LAYOUT_VALIDATED and c.unit == "status":     # V3's status words, in plain words
            meas, lim = layout_text(s, best, c.passed), "No problems"
        trs.append(f'<tr><td data-label="Result">{check_status(c)}</td>'
                   f'<td data-label="Check"><strong>{esc(check_label(c.check))}</strong>'
                   f'<span class="sub">{esc(no_dash(c.sentence))}</span></td>'
                   f'<td data-label="Measured" class="num">{esc(meas)}</td>'
                   f'<td data-label="Limit" class="num">{esc(lim)}</td>'
                   f'<td data-label="Where the limit comes from" class="src">{esc(plain_words(c.source or ""))}</td>'
                   f'<td data-label="Event">{ev_link(e.seq) if e else ""}</td></tr>')
    custom_note = (" In a custom container a certified layout passes the geometry and the brief's limits for a plain "
                   "box; no CubeSat rule applies, so it is not a CubeSat certification. A check that measured nothing "
                   "here says Does not apply and is not counted." if _custom(s) else "")
    checks = ('<h3 class="h3">The checks</h3><p class="note">Certified means every hard check passed, read from the '
              'same certify gate the benchmark uses. Clearances read "at least" unless the pair was settled at level '
              f'G4.{esc(custom_note)}</p><div class="tablewrap"><table class="t checks"><thead>'
              '<tr><th>Result</th><th>Check</th><th class="num">Measured</th><th class="num">Limit</th>'
              f'<th>Where the limit comes from</th><th>Event</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>')
    files = [f"variants/{best.variant_id}/variant.json", f"variants/{best.variant_id}/geometry.json",
             *report_files(s.d, best)]
    files = [f for f in files if s.d.file_sha(f) or (s.d.layout == "fixture" and f.endswith("variant.json"))]
    flist = "".join(f"<li>{file_ref(s.d, f)}</li>" for f in files)
    return (head + f'<p class="lede">{esc(lead)}</p>{picker}{drawing_with_tags(dr, cap)}'
            f'{subsystem_legend(s, [p.part_id for p in best.placements])}{checks}'
            f'<h3 class="h3">Its files</h3><ul class="files">{flist}</ul></div></section>')


# ============================================================================================ parts
def part_files(s: Story, pid: str) -> list[str]:
    out = []
    rel = f"parts/{pid}.stl"
    if s.d.file_sha(rel):
        p = s.parts.get(pid)
        what = ("STL, simplified box" if p is not None and p.shape == "idealized_box" else
                "your STL" if p is not None and p.source == "user" else "STL")
        out.append(file_ref(s.d, rel, text=f"{pid}.stl") + f' <span class="muted">{what}</span>')
    # A user part's own STL is the run's copy above (parts/<id>.stl). The brief's repo path is not linked: the page is
    # served from the data folder, where a link above it cannot resolve.
    return out


def parts_section(s: Story) -> str:
    r = s.run
    ev = s.by_kind.get("parts.chosen", [])
    reasons = {}
    if ev:
        for pc in ev[0].data.get("parts", []):
            if pc.get("reason"):
                reasons[pc.get("catalog_id")] = pc["reason"]
    rows = []
    for p in r.parts:
        nm, col = D.subsystem_colour(p.subsystem)
        url = safe_url(p.source_url)
        src = (f'<a href="{esc(url)}" rel="noopener noreferrer">{esc(p.vendor)}</a>' if url else esc(p.vendor))
        why = WHY_TEXT.get(p.source, p.source)
        if p.catalog_id in reasons:
            why += f". {no_dash(reasons[p.catalog_id])}"
        shape = ('<span class="tagword">Simplified box</span>' if p.shape == "idealized_box" else
                 '<span class="tagword">User STL mesh</span>' if p.source == "user" else
                 '<span class="tagword">Imported CAD</span>')
        mass = (f'{num(p.mass_kg)} kg' if p.mass_kg is not None else "not published")
        files = part_files(s, p.part_id)
        rows.append(
            f'<tr><td data-label="Part"><span class="pname"><i class="sw" style="background:{col}"></i>'
            f'{esc(s.name(p.part_id))}</span><span class="cid">{esc(p.part_id)}</span></td>'
            f'<td data-label="What it does">{esc(nm)}, {esc(ROLE_TEXT.get(p.role, p.role).lower())}</td>'
            f'<td data-label="Why it is here">{esc(why)}</td>'
            f'<td data-label="Mass" class="num">{mass}<span class="sub">{esc(p.mass_source)}</span></td>'
            f'<td data-label="Size" class="num">{mm3(list(p.dimensions_mm))} mm<span class="sub">{shape}</span></td>'
            f'<td data-label="Source">{src}</td>'
            f'<td data-label="File">{"<br>".join(files) if files else "<span class=muted>no file</span>"}</td></tr>')
    n = Counter(p.role for p in r.parts)
    boxes = sum(1 for p in r.parts if p.role == "packed" and p.shape == "idealized_box")
    lead = (f"{plural(len(r.parts), 'part')}, {n['packed']} packed, {n['external']} external and {n['frame']} frame. "
            "Catalog parts are real parts you can buy today, and each links to its maker's datasheet.")
    how = no_dash(ev[0].data.get("reason")) if ev and ev[0].data.get("reason") else "The run does not say why these parts were chosen."
    if boxes:
        how += (f" {plural(boxes, 'packed unit')} {'has' if boxes == 1 else 'have'} no imported CAD and "
                f"{'is' if boxes == 1 else 'are'} packed as a simplified box of the catalog size.")
    table = ('<div class="tablewrap"><table class="t parts"><thead><tr><th>Part</th><th>What it does</th>'
             '<th>Why it is here</th><th class="num">Mass</th><th class="num">Size</th><th>Source</th><th>File</th>'
             f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    return (f'<section class="sec" id="parts" aria-labelledby="parts-h"><div class="wrap">{RULE}'
            f'<h2 id="parts-h">Parts</h2><p class="lede">{esc(lead)}</p><p class="note">{esc(how)}</p>{table}'
            f'{bom_block(s)}</div></section>')


def bom_block(s: Story) -> str:
    best = s.best()
    if best is None:
        return ""
    rel = f"variants/{best.variant_id}/bom.json"
    rows: list[C.BomRow]
    if s.d.file_sha(rel):
        rows = [C.BomRow.model_validate(x) for x in json.loads((s.d.root / rel).read_text(encoding="utf-8"))]
    else:
        rows = list(best.bom)
    if not rows:
        return ""
    out_ev = [e for e in s.by_kind.get("output.made", []) if e.variant_id == best.variant_id]
    tot = {k: sum((r.line_mass_kg or 0.0) for r in rows if r.role == k) for k in ("packed", "external", "frame")}
    total = sum(tot.values())
    missing = [r.name for r in rows if r.mass_kg is None]
    trs = []
    for r in rows:
        url = safe_url(r.source_url)
        src = f'<a href="{esc(url)}" rel="noopener noreferrer">{esc(r.vendor)}</a>' if url else esc(r.vendor)
        trs.append(f'<tr><td data-label="Part">{esc(r.name)}</td>'
                   f'<td data-label="Role">{esc(ROLE_TEXT.get(r.role, r.role))}</td>'
                   f'<td data-label="Qty" class="num">{r.qty}</td>'
                   f'<td data-label="Mass each" class="num">{num(r.mass_kg) + " kg" if r.mass_kg is not None else "not published"}</td>'
                   f'<td data-label="Line mass" class="num">{num(r.line_mass_kg) + " kg" if r.line_mass_kg is not None else ""}</td>'
                   f'<td data-label="Mass source">{esc(r.mass_source)}</td><td data-label="Vendor">{src}</td></tr>')
    lead = (f"{plural(len(rows), 'line')} for {best.variant_id}, {num(total)} kg in all at catalog masses "
            f"({num(tot['packed'])} kg packed, {num(tot['external'])} kg external, {num(tot['frame'])} kg frame).")
    if not best.certified:
        lead = f"These are the parts of {best.variant_id}, the top-ranked layout, which is not certified. " + lead
    if missing:
        lead += f" No published mass for {join_words(missing)}, so the total leaves {'it' if len(missing) == 1 else 'them'} out."
    src_ref = (file_ref(s.d, rel) if s.d.file_sha(rel) else
               file_ref(s.d, f"variants/{best.variant_id}/variant.json", "bom field"))
    return (f'<h3 class="h3" id="bom">Bill of materials</h3><p class="note">{esc(lead)} {ev_range([e.seq for e in out_ev])} '
            f'{src_ref}</p><div class="tablewrap"><table class="t bom"><thead><tr><th>Part</th><th>Role</th>'
            '<th class="num">Qty</th><th class="num">Mass each</th><th class="num">Line mass</th><th>Mass source</th>'
            f'<th>Vendor</th></tr></thead><tbody>{"".join(trs)}</tbody><tfoot><tr><td colspan="4">Total at catalog '
            f'masses</td><td class="num">{num(total)} kg</td><td colspan="2"></td></tr></tfoot></table></div>')


# ============================================================================================ not checked, events, sources
def not_checked_section(s: Story) -> str:
    nc = s.run.not_checked_yet
    base = C.CUSTOM_NOT_CHECKED_YET_BASE if _custom(s) else C.NOT_CHECKED_YET_BASE
    head = [x for x in nc if x in base] or nc[:7]
    more = [x for x in nc if x not in head]
    gaps = "".join(f"<li>{esc(x)}</li>" for x in s.gaps)
    more_html = (f'<details class="more"><summary>{plural(len(more), "more limit")} of this model</summary><ul class="plain">'
                 + "".join(f"<li>{esc(no_dash(x))}</li>" for x in more) + "</ul></details>" if more else "")
    return (f'<section class="sec nc" id="not-checked" aria-labelledby="nc-h"><div class="wrap">{RULE}'
            f'<div class="nc-grid"><div><h2 id="nc-h">Not checked yet</h2><p class="nc-sub">Concept-level design, '
            f'not flight hardware.</p></div><div><p class="nc-list">{esc(", ".join(head))} are not checked yet, so '
            f'every layout here is a concept.</p>{more_html}<h3 class="h3">What this record cannot show</h3>'
            f'<ul class="plain">{gaps}</ul></div></div></div></section>')


def events_section(s: Story) -> str:
    r = s.run
    rows = []
    for e in s.d.events:
        evs = ", ".join(esc(x.ref) for x in e.evidence)
        rows.append(f'<tr id="ev-{e.seq}"><td class="num">{e.seq}</td><td class="num">{esc(offset(r, e.ts))}</td>'
                    f'<td>{esc(e.stage)}</td><td><code>{esc(e.kind)}</code></td><td>{esc(e.actor.who)}</td>'
                    f'<td>{esc(e.variant_id or "")}</td><td>{esc(no_dash(e.summary))}'
                    + (f'<span class="sub">{evs}</span>' if evs else "") + "</td></tr>")
    return (f'<section class="sec events" id="events" aria-labelledby="events-h"><div class="wrap">{RULE}'
            f'<details id="events-d"><summary><span class="lbl"><span class="sq" aria-hidden="true"></span>'
            f'<span id="events-h">All {len(s.d.events)} events</span></span><span class="note">Every line of '
            'events.jsonl, in order. The event links above open this table.</span></summary>'
            '<div class="tablewrap"><table class="t ev"><thead><tr><th class="num">Seq</th><th class="num">Time</th>'
            '<th>Stage</th><th>Kind</th><th>Actor</th><th>Layout</th><th>Summary</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></details></div></section>')


def footer(s: Story) -> str:
    d, r = s.d, s.run
    file_sha = d.file_sha("brief.json")
    if file_sha is None:
        agree = "The run folder has no brief.json, so the brief is read from run.json, where it is embedded."
    elif file_sha == r.brief_sha256:
        agree = "The sha256 of brief.json matches the one recorded in run.json."
    else:
        agree = "The sha256 of brief.json does not match the one recorded in run.json."
    meta = (f"Run {r.run_id}, started {r.created_at.isoformat(timespec='seconds')}, format {r.format}, contract "
            f"{r.contract}, engine commit {short(r.engine_commit) or r.engine_commit}, catalog "
            f"{short(r.catalog_version)}, proposer {r.proposer.name}" + (f", model {r.model}" if r.model else "")
            + f", feedback {r.feedback}. Brief {r.brief.get('id')}, revision {r.brief_rev}.")
    src_files = ["run.json", "events.jsonl", "brief.json"] + (["variants.json"] if d.layout == "fixture" else [])
    src = "".join(f"<li>{file_ref(d, f)}</li>" for f in src_files)
    return (f'<footer class="foot"><div class="wrap">{RULE}<div class="foot-grid"><div>{label("Where this comes from")}'
            f'<p>Generated by <code>{esc(GENERATOR)}</code> from the run\'s t2s-run/1 files. Every number and sentence '
            'is read from them; nothing is written by hand or by a language model. File hashes are sha256 of the files '
            f'as they were when this record was made. {esc(agree)}</p><p class="muted">{esc(meta)}</p></div>'
            f'<ul class="files">{src}</ul></div><p class="honest-foot">Conceptual design only, not flight-qualified.</p>'
            '</div></footer>')


# ============================================================================================ page
def render(d: RunData) -> str:
    s = Story(d)
    r = s.run
    best = s.best()
    fixture = d.layout == "fixture" or r.run_id.endswith("-fixture")
    title = r.brief.get("title") or r.brief.get("id") or r.run_id
    # A trailing note in brackets ("(V4 slice demonstration)") is about the brief file, not the mission: it stays in the
    # page description and the brief block, not in the heading.
    heading = re.sub(r"\s*\([^)]*\)\s*$", "", str(title)) or str(title)
    verdict = r.verdict if r.status == "done" else "not_checked_yet"
    hero_fig = ""
    if best is not None and best.placements:
        dr = D.render(variant_scene(s, best), width=560, cls="dwg hero-d", shadow=True, max_h=430,
                      desc=f"Simplified drawing of {s.label(best)}, the layout {s.first_words()}")
        hero_fig = figure(dr.svg + subsystem_legend(s, [p.part_id for p in best.placements]),
                          f"Simplified drawing of {esc(s.label(best))}, {esc(s.first_words())}. Parts are their recorded "
                          "boxes, coloured by job.", "fig hero-fig")
    labels = " · ".join(esc(x) for x in r.labels)
    sample = ' <span class="sample">Sample data, hand-placed poses.</span>' if fixture else ""
    mission = r.brief.get("mission_summary") or ""
    # The verdict mark already says the verdict word, so the sentence beside it starts after it.
    status_rest = re.sub(r"^(Certified|Not certified|No certified layout|Not checked yet)\.\s+", "", status_line(s))
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{MARKER}{esc(GENERATOR.removeprefix('t2s4 buildlog'))}">
<meta name="color-scheme" content="light">
<link rel="icon" href="data:,">
<meta name="description" content="{esc(f'Run record of T2S V4 run {r.run_id}: {title}. Concept-level design, not flight hardware.')}">
<title>Run record {esc(r.run_id)}</title>
<style>{font_css()}{CSS}</style>
</head>
<body>
{D.DEFS}
<a class="skip" href="#main">Skip to the record</a>
<header class="top"><div class="wrap top-in"><span class="brand">Text-to-Spaceship</span><span class="brand-sub">Run record</span>
<span class="top-honest">{labels}</span></div></header>
<main id="main">
<div class="wrap">
<section class="hero" aria-labelledby="title-h">
<div class="hero-text">
<h1 id="title-h"{' class="long"' if len(heading) > 44 else ''}>{esc(heading)}</h1>
<p class="meta">Recorded {esc(recorded(r.created_at))} · {esc(r.run_id)}</p>
<p class="status-line">{mark(verdict)}<span class="status-s">{esc(status_rest)}</span></p>
<p class="subtitle">Concept-level design, not flight hardware.{sample}</p>
</div>
{hero_fig}
</section>
{totals(s)}
<nav class="tabs" aria-label="Sections of this record"><a href="#process" data-tab="process">The process</a><a href="#issues" data-tab="issues">Issue log</a><a href="#latest" data-tab="latest">Latest layout</a><a href="#parts" data-tab="parts">Parts</a></nav>
</div>
<div class="pane" data-pane="process">
<section class="sec" id="process" aria-labelledby="process-h"><div class="wrap">{RULE}
<h2 id="process-h">The process</h2>
<p class="lede so-far">{esc(so_far(s))}</p>
<blockquote class="mission"><p>{esc(mission)}</p><footer>The brief, in its author's words</footer></blockquote>
{brief_block(s)}
<p class="lede">The run in the order its events landed, from the brief to the last verdict, with the drawings of each stage. Every drawing on this page is simplified: parts are their recorded boxes.</p>
{timeline_section(s)}
{decided_section(s)}
</div></section>
{variants_band(s)}
<section class="sec sec-tight" aria-label="Step drawings"><div class="wrap">{steps_section(s)}</div></section>
{not_checked_section(s)}
{events_section(s)}
</div>
<div class="pane" data-pane="issues">{issue_section(s)}</div>
<div class="pane" data-pane="latest">{latest_section(s)}</div>
<div class="pane" data-pane="parts">{parts_section(s)}</div>
</main>
{footer(s)}
<script>{JS}</script>
</body>
</html>
"""
    return page


def write_build_log(run_dir: Path, out_dir: Path) -> dict:
    """Render the run in run_dir and write out_dir/index.html. Refuses to overwrite an index.html it did not make."""
    d = load_run(Path(run_dir))
    out = Path(out_dir).resolve() / "index.html"
    d.out_dir = out.parent
    text = render(d)
    if out.is_file() and MARKER not in out.read_text(encoding="utf-8", errors="replace")[:2000]:
        raise FileExistsError(f"{out} exists and was not made by the build log; choose another folder.")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    out.write_bytes(data)
    s = Story(d)
    return {"run_id": d.run.run_id, "path": str(out), "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "events": len(d.events), "variants": len(d.variants),
            "verdict": d.run.verdict if d.run.status == "done" else "not_checked_yet",
            "steps": list(SECTION_TITLES), "gaps": s.gaps}


# ============================================================================================ style and script
FONT_FILE = Path(__file__).resolve().parent / "assets" / "fonts" / "archivo-latin-wght-normal.woff2"


def font_css() -> str:
    """Archivo (OFL), embedded so the page stays self-contained; system faces stand in when the file is missing."""
    try:
        b64 = base64.b64encode(FONT_FILE.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return ("@font-face{font-family:'T2S Archivo';font-style:normal;font-weight:100 900;font-display:swap;"
            f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")


CSS = """
:root{color-scheme:light;--paper:#f7efe0;--raised:#fbf6ec;--sunken:#efe5d2;--edge:#d7cbb9;--rule:#c9bfae;
--ink:#18213d;--ink2:#5b5f6b;--ink3:#6e6a62;--box:#fffaf1;--focus:#3d55c4;--current:#3f7f8e;
--dark:#0d0c0b;--dark-t:#f6f2ef;--dark-t2:#a1a1a6;--ok:#1e7a46;--err:#b42318;--warn:#8a5a00;
--display:'T2S Archivo','Archivo',ui-sans-serif,-apple-system,'Helvetica Neue',Arial,sans-serif;
--sans:ui-sans-serif,-apple-system,BlinkMacSystemFont,'SF Pro Text','Segoe UI Variable Text','Segoe UI',Roboto,'Helvetica Neue',sans-serif;
--mono:ui-monospace,'SF Mono','Cascadia Mono',Menlo,Consolas,monospace;--gut:64px}
*,*::before,*::after{box-sizing:border-box}
html{scroll-padding-top:16px;-webkit-text-size-adjust:100%}
html,body{margin:0;background:var(--paper);color:var(--ink2)}
body{font:400 16px/1.55 var(--sans);-webkit-font-smoothing:antialiased;overflow-x:hidden}
h1,h2,h3,p,ul,ol,dl,dd,blockquote,figure{margin:0;padding:0}
ul,ol{list-style:none}
p,li,figcaption{text-wrap:pretty}h1,h2,h3{text-wrap:balance}
a{color:var(--ink);text-decoration-color:var(--rule);text-underline-offset:3px;text-decoration-thickness:1px}
a:hover{text-decoration-color:var(--ink)}
a:focus-visible,button:focus-visible,summary:focus-visible,.tl-scroll:focus-visible{outline:2px solid var(--focus);outline-offset:3px;border-radius:2px}
code{font:500 13px/1.4 var(--mono);color:var(--ink)}
b,strong{color:var(--ink);font-weight:650}
.muted{color:var(--ink3)}.num{font-variant-numeric:tabular-nums}
.skip{position:absolute;left:-9999px}.skip:focus{left:16px;top:12px;z-index:9;background:var(--ink);color:var(--paper);padding:8px 12px}
.wrap{max-width:1440px;margin:0 auto;padding:0 var(--gut)}
.top{padding:22px 0 0}
.top-in{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
.brand{font:700 15px/1 var(--display);letter-spacing:.14em;text-transform:uppercase;color:var(--ink)}
.brand-sub,.top-honest,.kicker,.lbl,.tabs a,.totals dt,.t th,.ms-when,.sheet-t,.pk,.legend,.vt-f,.st-x,.unit,.pl-k,.tagword{font-family:var(--display);text-transform:uppercase}
.brand-sub{font-size:12px;font-weight:500;letter-spacing:.14em;color:var(--ink3)}
.top-honest{margin-left:auto;font-size:11px;font-weight:600;letter-spacing:.1em;color:var(--ink)}
.tabs{display:flex;flex-wrap:wrap;gap:4px 32px;margin:28px 0 0;border-bottom:1px solid var(--rule)}
.tabs a{position:relative;display:inline-flex;align-items:center;min-height:48px;padding:0;font-size:12px;font-weight:600;letter-spacing:.12em;color:var(--ink3);text-decoration:none}
.tabs a:hover{color:var(--ink)}
.tabs a[aria-selected=true]{color:var(--ink)}
.tabs a[aria-selected=true]::after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:2px;background:var(--ink)}
.js .pane[hidden]{display:none}
.hero{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,.7fr);gap:56px;align-items:center;margin-top:48px}
h1{font:700 clamp(44px,5.2vw,72px)/.98 var(--display);letter-spacing:-.035em;color:var(--ink);max-width:16ch}
h1.long{font-size:clamp(38px,4.2vw,58px);max-width:18ch}
.meta{margin-top:18px;font:500 12px/1.4 var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--ink3)}
.status-line{margin-top:28px;display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 14px;font-size:19px;line-height:1.5;color:var(--ink);max-width:52ch}
.status-line .st{flex:none;font-size:13px}
.status-s{flex:1 1 30ch}
.subtitle{margin-top:20px;font:600 12px/1.3 var(--display);letter-spacing:.1em;text-transform:uppercase;color:var(--ink3)}
.sample{color:var(--warn)}
.mission{margin-top:28px;padding-left:20px;box-shadow:inset 2px 0 0 var(--ink);max-width:52ch}
.mission p{font-size:19px;line-height:1.5;color:var(--ink)}
.mission footer{margin-top:8px;font:600 11px/1.2 var(--display);letter-spacing:.1em;text-transform:uppercase;color:var(--ink3)}
.brief-lead{margin-top:18px;font-size:16px;color:var(--ink);max-width:54ch}
.reqs{display:flex;flex-wrap:wrap;gap:10px 22px;margin-top:14px}
.reqs li{display:inline-flex;align-items:center;gap:8px}
.reqs .sq{width:8px;height:8px;background:var(--ink);flex:none}
.rk{font:600 11px/1.2 var(--display);letter-spacing:.1em;text-transform:uppercase;color:var(--ink)}
.boxv{font:500 14px/1 var(--mono);color:var(--ink);padding:4px 8px;min-width:40px;text-align:right;border:1px solid var(--ink);background:var(--box);border-radius:2px}
.reqs-note{margin-top:10px;font-size:14px;color:var(--ink3);max-width:54ch}
.lead{margin-top:20px;font-size:18px;line-height:1.55;max-width:54ch}
.lead b{font-family:var(--display);font-weight:700}
.hero-fig{padding:0}
.hero-fig .dwg{width:100%;height:auto}
.fig figcaption{margin-top:10px;font-size:13px;line-height:1.45;color:var(--ink3);max-width:58ch}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:12px;font-size:11px;font-weight:600;letter-spacing:.1em;color:var(--ink)}
.legend li{display:inline-flex;align-items:center;gap:8px}
.sw{display:inline-block;width:10px;height:10px;flex:none}
.sw-may{background:rgba(140,135,125,.18);outline:1px dotted #8c877d;outline-offset:-1px}
.sw-keep{background:rgba(31,81,155,.12);box-shadow:inset 0 0 0 1.5px #1f519b}
.totals{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));margin-top:40px;border-top:1px solid var(--rule);border-bottom:1px solid var(--rule)}
.totals .cell{padding:18px 20px 20px;min-width:0}
.totals .cell+.cell{border-left:1px dashed var(--rule)}
.totals dt{font-size:11px;font-weight:600;letter-spacing:.1em;color:var(--ink3)}
.totals dd{margin-top:10px;min-height:34px;display:flex;align-items:center}
.fig-n{font:600 30px/1.1 var(--display);letter-spacing:-.01em;color:var(--ink);font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.sec{padding-top:96px}.sec-tight{padding-top:72px}
.rule{position:relative;height:1px;background:var(--rule);margin-bottom:28px}
.rule::before,.rule::after{content:'';position:absolute;top:-4px;width:1px;height:9px;background:var(--rule)}
.rule::before{left:0}.rule::after{right:0}
h2{font:700 clamp(36px,4vw,56px)/1.02 var(--display);letter-spacing:-.03em;color:var(--ink)}
.nc-sub{margin-top:16px;font:700 16px/1.3 var(--display);letter-spacing:.06em;text-transform:uppercase;color:var(--ink);max-width:24ch}
.h3{font:700 24px/1.15 var(--display);letter-spacing:-.015em;color:var(--ink);margin-top:56px}
.lede{margin-top:18px;font-size:18px;line-height:1.55;max-width:56ch}
.note{margin-top:10px;font-size:15px;line-height:1.55;max-width:58ch;color:var(--ink2)}
.lbl{display:flex;align-items:center;gap:10px;font-size:11px;font-weight:600;letter-spacing:.12em;color:var(--ink)}
.lbl .sq{width:8px;height:8px;background:var(--ink);flex:none}
.block{margin-top:64px}
.block>.lbl+.lede{margin-top:14px}
.shapes{margin-top:22px}
.tl-scroll{margin-top:18px;overflow-x:auto;padding-bottom:4px}
.tl{display:block;width:100%;min-width:880px;height:auto}
.tl-lane{font:600 11px/1 var(--display);letter-spacing:.1em;text-transform:uppercase;fill:var(--ink)}
.tl-tick{font:500 11px/1 var(--mono);fill:var(--ink3)}
.tl-n{font:700 11px/1 var(--display);fill:var(--paper)}
.tl-q{font:600 10px/1 var(--display);letter-spacing:.08em;text-transform:uppercase;fill:var(--ink3)}
.ms-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(196px,1fr));gap:40px 20px;margin-top:40px}
.ms{min-width:0}
.ms-line{position:relative;height:9px;margin-bottom:14px}
.ms-line::after{content:'';position:absolute;left:0;right:0;top:4px;height:1px;background:var(--ink);opacity:.55}
.ms-dot{position:absolute;left:0;top:0;width:9px;height:9px;border-radius:50%;background:var(--ink)}
.ms-fig{background:var(--raised);aspect-ratio:6/5;display:flex;align-items:center;justify-content:center;padding:8px}
.ms-fig .dwg{width:100%;height:100%}
.ms-glyph svg{width:28px;height:28px}
.ms-when{margin-top:14px;display:flex;align-items:center;gap:8px;font-size:11px;font-weight:600;letter-spacing:.1em;color:var(--ink3)}
.ms-n{display:inline-grid;place-items:center;min-width:20px;height:20px;padding:0 5px;border-radius:10px;background:var(--ink);color:var(--paper);font-size:11px;letter-spacing:0}
.ms-title{margin-top:6px;display:flex;gap:8px;align-items:baseline;font:600 16px/1.3 var(--display);color:var(--ink)}
.ms-title svg{flex:none;transform:translateY(1px)}
.ms-who{margin-top:4px;font-size:13px;color:var(--ink3)}
.ms .st{margin-top:8px}
.split{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:56px;margin-top:24px;align-items:start}
.prose p{font-size:18px;line-height:1.6;max-width:52ch;color:var(--ink2)}
.prose p+p{margin-top:16px}
.prose p:first-child{color:var(--ink);font-weight:500}
.fig-wrap{position:relative}
.tagged .dwg{width:100%;height:auto;display:block}
.tg-k,.tg-u{font:600 11px/1 var(--display);letter-spacing:.08em;fill:var(--ink)}
.tg-u{fill:var(--ink3)}
.tg-v{font:500 14px/1 var(--mono);fill:var(--ink)}
.pins{display:none}
.pin{display:inline-grid;place-items:center;width:20px;height:20px;border-radius:50%;background:var(--ink);color:var(--paper);font:700 11px/1 var(--display)}
.pins .pin{position:absolute;transform:translate(-50%,-50%)}
.pinlist{display:none}
.unit{font:600 11px/1.2 var(--display);letter-spacing:.1em;text-transform:uppercase;color:var(--ink3)}
.band{background:var(--dark);color:var(--dark-t2);margin-top:96px;padding:72px 0 80px}
.lbl-dark{color:var(--dark-t)}.lbl-dark .sq{background:var(--dark-t)}
.band-lede{margin-top:14px;font-size:16px;max-width:60ch;color:var(--dark-t2)}
.vt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:36px 20px;margin-top:36px}
.vt-fig{aspect-ratio:6/5;display:flex;align-items:center;justify-content:center;background:#151413}
.vt-fig .dwg{width:92%;height:92%}
.no-layout{font:600 11px/1 var(--display);letter-spacing:.1em;text-transform:uppercase;color:var(--dark-t2)}
.vt-h{margin-top:14px;display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;font:600 16px/1.3 var(--display);color:var(--dark-t)}
.vt-h code{color:var(--dark-t2);font-size:12px}
.vt-r{font-size:11px;color:var(--dark-t2);letter-spacing:.1em}
.vt .st{margin-top:6px}
.vt-f{margin-top:6px;font-size:11px;font-weight:600;letter-spacing:.08em;color:var(--dark-t2)}
.band .legend{color:var(--dark-t);margin-top:32px}
.st{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;font:600 14px/1.2 var(--display)}
.st .shape{flex:none}
.st-ok{color:var(--ok)}.st-fail{color:var(--err)}.st-maybe{color:var(--warn)}.st-none{color:var(--ink3)}
.band .st-ok{color:#5ee39a}.band .st-fail{color:#ff7b72}.band .st-maybe{color:#f6c46b}.band .st-none{color:#a1a1a6}
.st-x{font-size:11px;font-weight:600;letter-spacing:.08em;color:var(--ink3);padding-left:8px;border-left:1px solid currentColor}
.band .st-x{color:var(--dark-t2)}
.sheets{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:28px 16px;margin-top:24px}
.sheet{min-width:0}
.sheet .dwg{width:100%;height:auto;background:var(--raised);display:block;aspect-ratio:6/5}
.sheet-t{margin-top:10px;font-size:11px;font-weight:600;letter-spacing:.1em;color:var(--ink);padding-top:8px;border-top:1px solid var(--ink)}
.sheet-n{margin-top:4px;font-size:13px;color:var(--ink2)}
.sheet-x{margin-top:2px;font-size:13px;color:var(--ink3)}
.chart{display:block;width:100%;max-width:720px;height:auto;margin-top:20px}
.tablewrap{margin-top:28px;max-width:100%;overflow-x:auto}
.t{width:100%;border-collapse:collapse;font-size:15px;line-height:1.5;color:var(--ink)}
.t th{text-align:left;vertical-align:bottom;font-size:11px;font-weight:600;letter-spacing:.12em;color:var(--ink3);padding:0 20px 12px 0;border-bottom:2px solid var(--ink);white-space:nowrap}
.t td{padding:16px 20px 16px 0;border-bottom:1px solid var(--rule);vertical-align:top}
.t td p{max-width:58ch}
.t td p+p,.t td p+details,.t td .hint+details{margin-top:6px}
.t .num{text-align:right;white-space:nowrap}
.t .sub{display:block;font-size:13px;color:var(--ink3);margin-top:2px;white-space:normal}
.t .num .sub{white-space:nowrap}
.t tfoot td{font-weight:650;border-bottom:none}
.log td:first-child{width:96px}.log td:nth-child(3){width:180px}.log td:nth-child(2){min-width:320px}.log td:nth-child(4){min-width:300px}
.when .w1{display:block;font-variant-numeric:tabular-nums;font-weight:600}.when .w2{display:block;font:500 12px/1.4 var(--mono);color:var(--ink3)}
.stands{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.stands>span:last-child{color:var(--ink2)}
.evs{font-size:13px;margin-top:6px}
.hint{color:var(--ink);font-size:14px}.hint::before{content:'\\2192\\00a0'}
details.raw summary{cursor:pointer;font-size:13px;color:var(--ink3)}
details.raw pre{margin:6px 0 0;padding:10px 12px;background:var(--sunken);overflow-x:auto;font:500 12px/1.45 var(--mono);color:var(--ink);max-width:560px}
.checks td:nth-child(2){min-width:280px}.checks .num{white-space:normal;max-width:170px}.checks .src{min-width:180px;font-size:13px;color:var(--ink3)}
.parts td:first-child{min-width:220px}.parts td:nth-child(3){min-width:200px}
.pname{display:flex;align-items:center;gap:8px;font-weight:600}
.cid{display:block;font:500 12px/1.4 var(--mono);color:var(--ink3);margin-left:18px;overflow-wrap:anywhere}
.tagword{font-size:11px;font-weight:600;letter-spacing:.08em}
.picker{display:flex;flex-wrap:wrap;gap:8px;margin-top:28px}
.pk{min-height:36px;padding:0 14px;border:1px solid var(--edge);background:var(--raised);color:var(--ink);font-size:11px;font-weight:600;letter-spacing:.1em;cursor:pointer}
.pk:hover{border-color:var(--ink)}
.pk[aria-pressed=true]{background:var(--ink);color:var(--paper);border-color:var(--ink)}
#latest .fig{margin-top:20px;background:var(--raised);padding:16px 20px 18px}
#latest .fig-wrap{max-width:920px;margin:0 auto}
.pick-target .part{transition:opacity .2s}
.picking .pick-target .part{opacity:.12}.picking .pick-target .part.on{opacity:1}
.files{display:flex;flex-direction:column;gap:8px;margin-top:14px;font-size:14px}
.file{display:inline-flex;flex-wrap:wrap;align-items:baseline;gap:6px;min-width:0}
.file code{overflow-wrap:anywhere}
.sha{font:500 12px/1.4 var(--mono);color:var(--ink3)}
a.seq{font-variant-numeric:tabular-nums;white-space:nowrap;color:var(--ink2)}
.plain{display:flex;flex-direction:column;gap:8px;margin-top:12px;max-width:62ch}
.plain li{padding-left:16px;position:relative}
.plain li::before{content:'';position:absolute;left:0;top:.62em;width:6px;height:6px;background:var(--ink3)}
.nc-grid{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:56px}
.nc-list{font-size:18px;line-height:1.55;color:var(--ink);max-width:54ch}
details.more{margin-top:12px}details.more summary{cursor:pointer;font-size:14px;color:var(--ink2)}
.events summary{cursor:pointer;display:flex;flex-direction:column;gap:6px}
.events .t{font-size:13px}.events .t td:nth-child(7){min-width:320px}
tr.flash td{background:rgba(61,85,196,.10)}
.foot{padding:96px 0 48px}
.foot-grid{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,.8fr);gap:56px}
.foot-grid p{margin-top:12px;font-size:14px;max-width:62ch}
.honest-foot{margin-top:40px;font:600 11px/1.2 var(--display);letter-spacing:.12em;text-transform:uppercase;color:var(--ink)}
@media (max-width:1100px){:root{--gut:40px}.hero{grid-template-columns:minmax(0,1fr);gap:40px}.split,.nc-grid,.foot-grid{grid-template-columns:minmax(0,1fr);gap:32px}
.totals{grid-template-columns:repeat(3,minmax(0,1fr))}.totals .cell:nth-child(4){border-left:none}.totals .cell:nth-child(n+4){border-top:1px dashed var(--rule)}}
@media (max-width:899px){.tagged .tag{display:none}.pins{display:block}.pinlist{display:flex;flex-direction:column;gap:8px;margin-top:14px;font-size:14px;color:var(--ink)}
.pinlist li{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.pin-s{width:20px;height:20px}
.pl-k{font-size:11px;font-weight:600;letter-spacing:.1em}}
@media (max-width:719px){:root{--gut:16px}.tabs{margin-top:32px;gap:0 20px}.tabs a{min-height:44px;font-size:11px;letter-spacing:.08em}
.hero{margin-top:40px}.subtitle{font-size:15px}.mission p,.lead,.lede,.prose p,.nc-list{font-size:16px}
.totals{grid-template-columns:repeat(2,minmax(0,1fr));margin-top:40px}.totals .cell{padding:14px 12px 16px}.totals .cell:nth-child(4){border-left:1px dashed var(--rule)}
.totals .cell:nth-child(odd){border-left:none}.totals .cell:nth-child(n+3){border-top:1px dashed var(--rule)}.fig-n{font-size:24px}
.sec{padding-top:72px}.block{margin-top:48px}.band{margin-top:72px;padding:48px 0 56px}
.ms-grid{grid-template-columns:minmax(0,1fr);gap:24px}.ms{display:grid;grid-template-columns:112px minmax(0,1fr);column-gap:14px;padding-left:18px;position:relative}
.ms::before{content:'';position:absolute;left:4px;top:0;bottom:-24px;width:1px;background:var(--ink);opacity:.4}.ms:last-child::before{bottom:0}
.ms-line{position:absolute;left:0;top:0;margin:0;height:9px;width:9px}.ms-line::after{display:none}
.ms-fig{grid-row:1/span 4}.ms-when{margin-top:0}
.vt-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:24px 12px}.sheets{grid-template-columns:repeat(2,minmax(0,1fr))}
.t thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.t:not(.ev) tr{display:block;padding:12px 0;border-bottom:1px solid var(--rule)}
.t:not(.ev) td{display:flex;justify-content:space-between;gap:12px;border:none;padding:4px 0;text-align:right;width:auto!important;min-width:0!important}
.t:not(.ev) td::before{content:attr(data-label);font:600 11px/1.6 var(--display);letter-spacing:.1em;text-transform:uppercase;color:var(--ink3);text-align:left;flex:none;max-width:45%}
.t:not(.ev) td[data-label="What happened"],.t:not(.ev) td[data-label="What it cost and where it stands"],.t:not(.ev) td[data-label=Part],.t:not(.ev) td[data-label=Check],.t:not(.ev) td[data-label="Why it is here"]{display:block;text-align:left}
.t:not(.ev) td[data-label="What happened"]::before,.t:not(.ev) td[data-label="What it cost and where it stands"]::before,.t:not(.ev) td[data-label="Why it is here"]::before{display:block;max-width:none}
.t:not(.ev) td[data-label=Part]::before,.t:not(.ev) td[data-label=Check]::before{content:none}
.t tfoot tr{display:flex;justify-content:space-between}.t tfoot td{display:block;padding:6px 0}.t tfoot td:empty{display:none}
.t .num{white-space:normal}.cid{margin-left:0}.when .w1,.when .w2{display:inline;margin-left:6px}
.events .t td:nth-child(7){min-width:260px}.top-honest{margin-left:0;width:100%}}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
@media print{.tabs,.picker{display:none}.band{background:#fff;color:#000}details{display:block}}
"""

JS = """
(function(){
  document.documentElement.classList.add('js');
  var tabs=[].slice.call(document.querySelectorAll('.tabs a[data-tab]'));
  var panes=[].slice.call(document.querySelectorAll('.pane[data-pane]'));
  function activate(name){
    if(!panes.some(function(p){return p.getAttribute('data-pane')===name;}))name='process';
    panes.forEach(function(p){p.hidden=p.getAttribute('data-pane')!==name;});
    tabs.forEach(function(t){t.setAttribute('aria-selected',t.getAttribute('data-tab')===name?'true':'false');});
  }
  function paneOf(id){
    var el=id&&document.getElementById(id);
    var p=el&&el.closest&&el.closest('.pane[data-pane]');
    return p?p.getAttribute('data-pane'):null;
  }
  document.querySelector('.tabs')&&document.querySelector('.tabs').setAttribute('role','tablist');
  tabs.forEach(function(t){
    t.setAttribute('role','tab');
    t.addEventListener('click',function(e){
      e.preventDefault();
      var n=t.getAttribute('data-tab');
      activate(n);
      history.replaceState(null,'','#'+n);
    });
  });
  activate(paneOf(location.hash.slice(1))||'process');
  window.addEventListener('hashchange',function(){var n=paneOf(location.hash.slice(1));if(n)activate(n);});
  function show(id){
    if(!/^ev-\\d+$/.test(id))return;
    var pn=paneOf(id); if(pn)activate(pn);
    var d=document.getElementById('events-d'), row=document.getElementById(id);
    if(!d||!row)return;
    d.open=true;
    row.scrollIntoView({block:'center'});
    row.classList.add('flash');
    setTimeout(function(){row.classList.remove('flash');},1600);
  }
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a.seq');
    if(a){
      e.preventDefault();
      var id=a.getAttribute('href').slice(1);
      history.replaceState(null,'','#'+id);
      show(id);
      return;
    }
    var b=e.target.closest&&e.target.closest('button.pk');
    if(!b)return;
    var fig=document.getElementById('latest'), id=b.getAttribute('data-part');
    fig.querySelectorAll('button.pk').forEach(function(x){x.setAttribute('aria-pressed',x===b?'true':'false');});
    fig.classList.toggle('picking',!!id);
    fig.querySelectorAll('.pick-target .part').forEach(function(p){p.classList.toggle('on',p.getAttribute('data-part')===id);});
  });
  if(location.hash)show(location.hash.slice(1));
})();
"""
