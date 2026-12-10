"""V6's checks and design flow as V4 operations, so an agent can call each one (see v6/README.md, V6-CHANGES.md).

check_power, check_battery, check_thermal, check_orbit_life, check_radiation
    One discipline's items from get_pipeline's Verification stage: V3's Builder analysis, V4's own checks (battery
    depth of discharge and cycles, the radiation dose) and V6's first estimates (t2s_v6.extra_checks, folded into
    the pipeline by pipeline.v6_items). Reading them from the pipeline keeps the tool and the pipeline in step.
what_would_work
    V6's "what if" answers (t2s_v6.design.what_would_work) for a run whose power does not balance or whose parts do
    not fit. Nothing in the run changes.
start_design, get_design
    V6's whole flow (python -m t2s_v6.design) as a background process, one at a time. The process writes its steps to
    <V4 data>/v6-designs/<design_id>/log.txt and its record to design.json beside it, so a design outlives the MCP
    session that started it, and any process on the same data folder can follow it.
"""
from __future__ import annotations

import json
import os
import secrets
import shlex
import subprocess
import sys
import threading
import time

from .. import contract as C
from .. import paths
from ..paths import REPO
from . import core
from .errors import ServiceError

ESTIMATE_NOTE = ("Items whose source starts with 'V6 estimate' are V6's first estimates from closed-form equations; "
                 "they never count toward certification, which only the certifier decides (certify_layout). An "
                 "unproven item lacks published data to decide it; it is not a pass.")


def _v6_on_path() -> None:
    v6_server = str(REPO / "v6" / "server")
    if v6_server not in sys.path:
        sys.path.insert(0, v6_server)


def library_on() -> bool:
    """T2S_V6_LIBRARY=1: V6's parts library (459 parts) joins the Builder catalog when the service loads. Off by
    default, because it changes V4's own answers: the Builder then fills a missing subsystem from the library
    (measured 2026-12-07: an attitude unit became lib-adcole-mai-400 instead of bct-xact-15, and seven V4 tests
    fail). Off, the library loads only when a V6 tool or a run with library parts needs it, as in V6; from then on
    the process's catalog includes it, so a V6 estimate read before and after can differ (open decision, see
    docs/agent/V4V6-MERGE-BRIEF.md)."""
    return os.environ.get("T2S_V6_LIBRARY", "0") == "1"


def ensure_library() -> None:
    if not library_on():
        return
    _v6_on_path()
    try:
        from t2s_v6 import library
    except ImportError:          # a clone without v6/: V4 alone
        return
    library.install()


# ---------------------------------------------------------------------------------------------- one discipline
_GROUP = {"power": "power", "battery": "power", "thermal": "thermal", "orbit_life": "orbit", "radiation": "radiation"}


def check_discipline(discipline: str, inp: C.DisciplineCheckIn) -> C.DisciplineCheckOut:
    from ..pipeline import V6_BATTERY_KEYS, _answer, worst
    from .pipeline import get_pipeline
    pl = get_pipeline(C.GetPipelineIn(run_id=inp.run_id, variant_id=inp.variant_id, detail="full"))
    stage = next(s for s in pl.stages if s.key == "verification")
    group = next((g for g in stage.groups if g.key == _GROUP[discipline]), None)
    if group is None or group.status == "not_applicable":
        raise ServiceError("not_applicable", (group.sentence if group is not None else "")
                           or f"Run {inp.run_id} has no {discipline.replace('_', ' ')} checks: they apply to a "
                              "CubeSat in orbit, not to a custom box.")
    items = group.items
    sentence = group.sentence
    if discipline == "battery":
        items = [i for i in items if i.key in V6_BATTERY_KEYS]
        sentence = " ".join(i.sentence for i in items if i.status == "fail") or (
            "The battery's checks pass." if items else "The run's analysis has no battery to check.")
    elif discipline == "power":
        items = [i for i in items if i.key not in V6_BATTERY_KEYS]
    return C.DisciplineCheckOut(
        run_id=inp.run_id, variant_id=pl.variant_id,
        discipline=discipline, status=worst(i.status for i in items) if items else "not_checked",
        answer=_answer(items), sentence=sentence, items=items, note=ESTIMATE_NOTE)


def _one(discipline: str):
    def op(inp: C.DisciplineCheckIn) -> C.DisciplineCheckOut:
        return check_discipline(discipline, inp)
    op.__name__ = op.__qualname__ = next(k for k, v in C.DISCIPLINE_OPS.items() if v == discipline)
    op.__doc__ = f"{op.__name__}: the {discipline.replace('_', ' ')} items of get_pipeline's Verification stage."
    return op


check_power = _one("power")
check_battery = _one("battery")
check_thermal = _one("thermal")
check_orbit_life = _one("orbit_life")
check_radiation = _one("radiation")


# ---------------------------------------------------------------------------------------------- what would work
_WWW_LOCK = threading.Lock()      # V6's fix loop keeps module state (COULD_NOT_PLACE): one at a time


def what_would_work(inp: C.WhatWouldWorkIn) -> C.WhatWouldWorkOut:
    from ..pipeline import builder_analysis
    rd = core._rd(inp.run_id)
    run = rd.read_run()
    ba = builder_analysis(run)
    if not ba:
        raise ServiceError("not_applicable", "what_would_work answers for a CubeSat's power and size; this run is a "
                                             "custom box or a size the Builder has no frame for.")
    design, a, _ = ba
    statement = (run.brief or {}).get("mission_summary") or ""
    if not statement.strip():
        raise ServiceError("not_applicable", "The run's brief has no mission sentence to work from.")
    unplaced: list[str] = []
    if run.best_variant_id and run.best_variant_id in rd.variant_ids():
        v = core._variant(rd, run.best_variant_id)
        unplaced = sorted({pid.split(".")[0] for pid in v.unplaced})
    _v6_on_path()
    from t2s_v6 import design as v6_design, library
    picked = [i.get("id", "") for pk in (a.get("picks") or {}).values() for i in (pk.get("items") or [])]
    if any(str(x).startswith("lib-") for x in picked):      # a V6 design: its parts come from the library
        library.install()
    saved = {"kind": "cubesat", "statement": statement, "analysis": a, "requirements": design.get("requirements"),
             "layout_rounds": [{"run_id": run.run_id, "kept": True, "unplaced": unplaced}]}
    with _WWW_LOCK:
        options = v6_design.what_would_work(saved)
    margin = v6_design.power_margin(a)
    return C.WhatWouldWorkOut(
        run_id=inp.run_id, statement=statement, energy_margin_pct=margin,
        options=[C.WorkOption(about=o["about"], title=o["title"], text=o["text"]) for o in options],
        note=("Worked out by V6 from the mission sentence with the Builder's own part picks at each size, not from "
              "this run's exact parts; a new size is not packed until you run it. Nothing in the run changed."))


# ---------------------------------------------------------------------------------------------- start_design
_LOCK = threading.Lock()
_POPEN: dict[str, subprocess.Popen] = {}
EXIT_MARK = "[exit] "
_pythonpath_first: list[str] = []     # tests put a stand-in t2s_v6 here
STEP_MARK = "[step] "


def designs_dir():
    return paths.data_dir() / "v6-designs"


def _folder(design_id: str):
    if not design_id.startswith("design-") or "/" in design_id or ".." in design_id:
        raise ServiceError("invalid_argument", f"{design_id!r} is not a design id from start_design.")
    f = designs_dir() / design_id
    if not (f / "job.json").is_file():
        raise ServiceError("invalid_argument", f"There is no design {design_id!r} in this data folder.",
                           sorted(p.name for p in designs_dir().glob("design-*"))[-10:] if designs_dir().is_dir()
                           else None)
    return f


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _read(design_id: str) -> tuple[dict, list[str], int | None]:
    f = _folder(design_id)
    p = _POPEN.get(design_id)
    if p is not None and p.poll() is not None:      # reap our own child, so its pid does not linger
        _POPEN.pop(design_id, None)
    job = json.loads((f / "job.json").read_text(encoding="utf-8"))
    try:
        lines = (f / "log.txt").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    code = None
    for line in lines:
        if line.startswith(EXIT_MARK):
            try:
                code = int(line[len(EXIT_MARK):].strip())
            except ValueError:
                code = -1
    return job, lines, code


def _status(design_id: str) -> str:
    job, _, code = _read(design_id)
    if code is None:
        return "running" if _alive(int(job["pid"])) else "failed"
    return "done" if code == 0 and (_folder(design_id) / "design.json").is_file() else "failed"


def _running() -> str | None:
    if not designs_dir().is_dir():
        return None
    for f in sorted(designs_dir().glob("design-*")):
        if (f / "job.json").is_file() and _status(f.name) == "running":
            return f.name
    return None


NEXT = ("Follow it with get_design (wait_s up to 30) until status is done. Then get_pipeline with run_id gives every "
        "stage; check_power, check_battery, check_thermal, check_orbit_life and check_radiation give one discipline; "
        "what_would_work answers a short energy margin or parts left out; get_steps tells how the parts were packed.")


def start_design(inp: C.StartDesignIn) -> C.DesignOut:
    sentence = " ".join(inp.sentence.split())
    with _LOCK:
        busy = _running()
        if busy:
            raise ServiceError("busy", f"One design runs at a time and {busy} is still running. Follow it with "
                                       "get_design, then start this one.")
        design_id = "design-" + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        folder = designs_dir() / design_id
        folder.mkdir(parents=True, exist_ok=False)
        cmd = [sys.executable, "-u", "-m", "t2s_v6.design", sentence, "--name", design_id]
        if inp.size_u is not None:
            cmd += ["--size", f"{inp.size_u:g}"]
        if inp.launch:
            cmd += ["--launch", inp.launch]
        if not inp.structure:
            cmd.append("--no-structure")
        if inp.parts is not None:
            (folder / "parts.json").write_text(json.dumps({"required_parts": inp.parts}), encoding="utf-8")
            cmd += ["--parts", str(folder / "parts.json")]
        env = dict(os.environ)
        path = [*_pythonpath_first, str(REPO / "v6" / "server"), str(REPO / "v4" / "server"), str(REPO),
                str(REPO / "backend" / "src")]
        env["PYTHONPATH"] = os.pathsep.join(path + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        env["T2S_V4_DATA"] = str(paths.data_dir())
        env["T2S_V6_DESIGNS"] = str(designs_dir())     # design.json lands in this folder
        env.setdefault("T2S_V4_WORKERS", "0")
        log = folder / "log.txt"
        shell = (" ".join(shlex.quote(x) for x in cmd) + f" > {shlex.quote(str(log))} 2>&1; "
                 f"echo \"{EXIT_MARK}$?\" >> {shlex.quote(str(log))}")
        p = subprocess.Popen(["/bin/sh", "-c", shell], cwd=str(REPO / "backend"), env=env, start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _POPEN[design_id] = p
        (folder / "job.json").write_text(json.dumps({"design_id": design_id, "sentence": sentence, "pid": p.pid,
                                                     "started": time.time(), "command": cmd[3:]}, indent=1),
                                         encoding="utf-8")
    return _out(design_id)


def get_design(inp: C.GetDesignIn) -> C.DesignOut:
    deadline = time.monotonic() + float(inp.wait_s)
    while _status(inp.design_id) == "running" and time.monotonic() < deadline:
        time.sleep(0.5)
    return _out(inp.design_id)


def _out(design_id: str) -> C.DesignOut:
    job, lines, code = _read(design_id)
    status = _status(design_id)
    steps = [line[len(STEP_MARK):] for line in lines if line.startswith(STEP_MARK)]
    out = C.DesignOut(design_id=design_id, sentence=job["sentence"], status=status, steps=steps,
                      seconds=round(time.time() - float(job["started"]), 1), next=NEXT)
    if status == "failed":
        tail = [line for line in lines if line.strip() and not line.startswith((STEP_MARK, EXIT_MARK))][-3:]
        out.problem = ("The design stopped before it finished (the process is gone)." if code is None else
                     f"The design stopped with exit code {code}. " + " | ".join(tail))[:800]
        out.next = "Read the error; start_design again, or read_sentence to see what the sentence gives."
        return out
    if status == "running":
        return out
    try:
        rec = json.loads((_folder(design_id) / "design.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        out.status, out.problem = "failed", f"The design finished but its record could not be read ({type(e).__name__})."
        return out
    a = rec.get("analysis") or {}
    compare = rec.get("compare") or {}
    rows = compare.get("rows") or []
    run = rec.get("run") or {}
    out.seconds = rec.get("seconds", out.seconds)
    out.kind = "cubesat" if rec.get("kind") == "cubesat" else "box"
    if out.kind == "cubesat" and a.get("size_u") is not None:
        out.size = "%gU" % a["size_u"]
    elif (rec.get("found_in_statement") or {}).get("container"):
        inner = rec["found_in_statement"]["container"].get("inner_mm")
        out.size = " x ".join(f"{x:g}" for x in inner) + " mm" if inner else None
    out.run_id = rec.get("run_id")
    out.variant_id = run.get("best_variant_id") or (rows[0]["variant_id"] if rows else None)
    out.certified = bool(rows and rows[0].get("certified")) if rows else None
    out.summary = ((rec.get("pipeline") or {}).get("headline") or compare.get("summary")
                   or (rec.get("layout") or {}).get("why"))
    launch = (rec.get("launch") or {}).get("environment")
    out.launch = launch if launch in ("gevs", "spacex", "nanoracks") else None
    st = rec.get("structure")
    out.structure = ("not applicable" if out.kind == "box" else
                     (st or {}).get("status") if st else "not run")
    out.parts = len(rec.get("parts") or []) or None
    out.swaps_kept = len([x for x in rec.get("fix_log") or [] if x.get("kept")])
    out.next = ("Give the person the headline (size, certified or not, structure). Then get_pipeline with run_id for "
                "every stage, or check_power, check_battery, check_thermal, check_orbit_life and check_radiation for "
                "one discipline; what_would_work when the energy margin is short or parts were left out.")
    return out
