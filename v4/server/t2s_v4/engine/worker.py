"""Pool worker: pack one variant (V3's coordinator Stage 2 setup + run_variant) or take proposed poses, then validate.

Each worker process is pinned to one form factor in its initializer (core/formfactor.py changes the envelope arrays
in place, per process, as bench/runner._init does). Form factor "custom" (the brief's own container) pins nothing:
its job carries the container, and engine.container packs and checks with explicit bounds, never V3's global arrays. run_variant counts box-decode equivalents and has no time limit,
so `wall_limit_s` is enforced here with SIGALRM; a variant that hits it comes back `timed_out` and is never certified.

Validation (spec section 4): Validator(geoms).validate(poses, model.spec(meta, relaxed=False)), always relaxed=False,
then build_certificate and proof_markdown. The result is plain JSON for the parent, which turns it into checks. The
worker writes no file: the certificate and proof come back as `certificate_json` and `proof_md`, and the parent
writes them only when the one gate certifies the layout (and never for a variant it already recorded timed_out).
"""
from __future__ import annotations

import contextlib
import os
import signal
import threading
import time
import traceback
import numpy as np

from .. import paths

paths.ensure_import_paths()

_W: dict = {"setups": {}, "geoms": {}, "form_factor": None}
PRESET = "balanced"          # the preset bench/runner uses for Stage 2 instances


def frame_preset() -> str:
    """The search's weights inside a CubeSat frame: PRESET, or the one T2S_V4_PRESET names. V6's own runs ask for
    com_priority: in a frame of fixed size a shorter layout is worth nothing and a balanced one is."""
    from t2s.optimise.scalarize import PRESETS
    asked = os.environ.get("T2S_V4_PRESET")
    return asked if asked in PRESETS else PRESET


class WallLimit(Exception):
    """The variant reached its wall-time limit."""


PARENT_CHECK_S = 1.0


def _exit_with_parent(ppid: int) -> None:
    """End this worker once the process that started it is gone. A worker holds both ends of the pool's queue, so
    it never sees the parent die; without this an MCP server that a client stopped (SIGTERM or SIGKILL, no atexit)
    left its workers running."""
    while True:
        time.sleep(PARENT_CHECK_S)
        if os.getppid() != ppid:
            os._exit(0)


def init(form_factor: str) -> None:
    """Pool initializer: pin this process to one form factor and one thread per numeric library, and end it with
    its parent."""
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS",
                "NUMBA_NUM_THREADS"):
        os.environ[var] = "1"
    threading.Thread(target=_exit_with_parent, args=(os.getppid(),), name="exit-with-parent", daemon=True).start()
    _pin(form_factor)


def _pin(form_factor: str) -> None:
    if form_factor != "custom":          # a custom container reads no V3 form-factor array
        from t2s.core import formfactor
        formfactor.set_form_factor(form_factor)
    _W["form_factor"] = form_factor


@contextlib.contextmanager
def wall_guard(seconds: float | None):
    """Raise WallLimit after `seconds` (main thread only; elsewhere the parent's timeout is the only guard)."""
    if (not seconds or threading.current_thread() is not threading.main_thread()
            or not hasattr(signal, "SIGALRM")):         # Windows: the parent's timeout is the only guard
        yield
        return

    def _alarm(signum, frame):
        raise WallLimit(f"wall-time limit of {seconds:g} s reached")
    old = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, float(seconds))
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0.0)
        signal.signal(signal.SIGALRM, old)


def _js(x):
    """numpy -> plain JSON values."""
    if isinstance(x, dict):
        return {str(k): _js(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_js(v) for v in x]
    if isinstance(x, np.ndarray):
        return _js(x.tolist())
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


STACK_KEYS = ("stack_z", "stack_span", "stack_block", "stack_ids", "rod_end", "rod_xy", "stack_xy")


def stack_facts(model, recs: dict, poses) -> dict:
    """The card stack's facts (Stage2Model.decode's meta keys) worked out from poses: the span and block of the
    stack's parts, their rods from the nearer end plate. {} when the layout has no stack."""
    boards = [(pid, o, t) for pid, o, t in poses if pid in set(model.pcb)]
    if not boards or model.mode == "continuous":
        return {}
    boxes = np.array([np.concatenate([recs[pid].orient_bounds[int(o)][:3] + np.asarray(t, float),
                                      recs[pid].orient_bounds[int(o)][3:] + np.asarray(t, float)]) for pid, o, t in boards])
    block = np.concatenate([boxes[:, :3].min(0), boxes[:, 3:].max(0)])
    lo, hi = model.inner
    end = "-z" if block[2] - lo[2] <= hi[2] - block[5] else "+z"
    facts = {"stack_z": float(block[2]), "stack_span": (float(block[2]), float(block[5])), "stack_block": block.tolist(),
             "stack_ids": [pid for pid, _, _ in boards], "rod_end": end, "rod_xy": model.rod_xy}
    axis = (round(float(block[0] + block[3]) / 2, 3), round(float(block[1] + block[4]) / 2, 3))
    if max(abs(axis[0]), abs(axis[1])) > 1.0:          # the stack stands in a column, off the frame's axis
        facts["stack_xy"] = list(axis)
    return facts


def proposed_meta(model, recs: dict, poses, stack: dict | None = None) -> dict:
    """Stage 2 facts for poses that did not come from the decoder: mounts and brackets from the model's own mount
    check, and the overflow beyond the end plate, as Stage2Model.decode computes them. `stack`: the card stack's
    facts as the decoder saved them (geometry.json meta "stack"); worked out from the poses when not given."""
    from t2s.constraints import stage2 as s2
    from t2s.constraints.stage2_model import ROD_MODEL
    meta = {"mode": model.mode, "rod_model": ROD_MODEL}
    meta.update(stack or stack_facts(model, recs, poses))
    _, mounts, _ = model.mount_check(poses, meta)
    meta["mounts"] = mounts
    meta["unmounted"] = [p for p, v in mounts.items() if not v["ok"]]
    meta["brackets"] = model.brackets(mounts)
    top = max((t[2] + recs[pid].orient_bounds[o][5] for pid, o, t in poses), default=model.inner[0][2])
    meta["overflow_mm"] = float(max(0.0, top - (model.inner[1][2] - s2.C_WALL)))
    return meta


def layout_rows(recs: dict, poses, decoded: dict | None = None) -> tuple[list, dict]:
    """A decoded layout as plain JSON: pose rows [part_id, orient, position_mm] in the decoder's order, with the
    orientation the decoder chose (`decoded`, Stage2Model meta["pad_orients"]) where it differs from the bare-part
    representative, and each part's world box (envelope frame, mm) from the representative's bounds, which have the
    same geometry. The final layout (validate_layout) and every recorded search step (engine.steps) use it."""
    rows, world = [], {}
    for pid, o, t in poses:
        t = np.asarray(t, float)
        b = recs[pid].orient_bounds[int(o)]
        rows.append([pid, int((decoded or {}).get(pid, o)), t.tolist()])
        world[pid] = [(b[:3] + t).tolist(), (b[3:] + t).tolist()]
    return rows, world


def _geoms(key: str, recs: dict) -> dict:
    from t2s.collision.geom import part_geom_from_record
    if key not in _W["geoms"]:
        _W["geoms"][key] = {p: part_geom_from_record(r) for p, r in recs.items()}
    return _W["geoms"][key]


def validate_layout(key: str, variant_id: str, recs: dict, model, poses, meta: dict, unplaced: list,
                    out_dir: str | None, files: dict, decoded: dict | None = None) -> dict:
    """Run the certifier on a layout and return everything the checks need, as plain JSON. `out_dir` is unused
    (kept for the job format); nothing is written here. `decoded`: part_id -> the orientation the decoder chose
    (Stage2Model meta["pad_orients"]), which also fixes the side its bracket pad is on. The certifier runs on `poses`
    (bare-part representatives, as V3 does); the poses returned carry the decoded orientation, which has the same
    geometry, so propose_layout given them back rebuilds the same mounts."""
    from t2s.collision.geom import to_world
    from t2s.collision.validate import Validator, separating_direction
    from t2s.core.rotations import ROTATIONS_F
    from t2s.objectives.metrics import part_phys
    from t2s.proof.certificate import build_certificate, proof_markdown
    t0 = time.perf_counter()
    geoms = _geoms(key, recs)
    spec = model.spec(meta, relaxed=False)
    rep = Validator(geoms).validate(poses, spec, want_planes=True) if poses else None
    pose_rows, world = layout_rows(recs, poses, decoded)
    mass = {}
    for pid, o, t in poses:
        ph = part_phys(recs[pid])
        mass[pid] = None if ph is None else {"mass_kg": float(ph.mass_kg),
                                             "com_mm": (ROTATIONS_F[int(o)] @ ph.com_can_mm + t).tolist()}
    tpose = {pid: (int(o), np.asarray(t, float)) for pid, o, t in poses}
    overlap_dirs = {}
    if rep is not None:
        for p in rep.pairs:
            if p.level == "OVERLAP":
                ha = to_world(geoms[p.a].hull_pts, *tpose[p.a])
                hb = to_world(geoms[p.b].hull_pts, *tpose[p.b])
                n, _ = separating_direction(ha, hb)
                if n is None:
                    n = np.mean(hb, 0) - np.mean(ha, 0)
                nn = float(np.linalg.norm(n))
                overlap_dirs[f"{p.a}|{p.b}"] = (np.asarray(n) / nn).tolist() if nn > 0 else [0.0, 0.0, 1.0]

    def pr(p):
        return {"a": p.a, "b": p.b, "level": p.level, "gap_lb_mm": float(p.gap_lb_mm),
                "required_mm": float(p.required_mm), "ok": bool(p.ok), "detail": p.detail}
    statics = {s.name: {"kind": s.kind, "lo": s.corners.min(0).tolist(), "hi": s.corners.max(0).tolist()}
               for s in spec.statics}
    cert_json = proof_md = None
    container = getattr(model, "container", None)
    if rep is not None:
        extra = {"engine": "t2s V3 (read-only import)", "v4": True,
                 "label": "Conceptual design only, not flight-qualified"}
        if container is not None:
            from .container import describe
            extra["container"] = {"kind": "custom container (plain rectangular box, not a CubeSat frame)",
                                  "description": describe(container), "inner_mm": container["inner_mm"],
                                  "part_gap_mm": container["part_gap_mm"], "wall_gap_mm": container["wall_gap_mm"],
                                  "cubesat_rules": "not applied"}
        # each mount's entry (reserved box, the solid in it, what it is fixed to and holds), as V3's per-part
        # bracket layout writes them (coordinator._bracket_cert): without them the stand-alone checker cannot
        # show that every part is held (2026-11-17: V4 certificates failed lemmas every_part_held and
        # exemptions_follow_rules for want of this list)
        brackets = None
        if container is None and meta.get("brackets"):
            from t2s.mfg.brackets import cert_entry
            brackets = [cert_entry(b) for b in meta["brackets"]]
        cert = build_certificate(variant_id, rep, recs, poses, spec, files, extra=extra, brackets=brackets)
        cert_json = _js(cert)
        proof_md = proof_markdown(cert, rep, {})
        if container is not None:
            from .container import proof_preface
            proof_md = proof_preface(proof_md, variant_id, container)
    mounts = {p: {"ok": bool(v.get("ok")), "how": v.get("how")} for p, v in (meta.get("mounts") or {}).items()}
    out = {
        "valid": bool(rep.valid) if rep is not None else False,
        "violations": list(rep.violations) if rep is not None else [],
        "containment": rep.containment if rep is not None else [],
        "pairs": [pr(p) for p in rep.pairs] if rep is not None else [],
        "statics": [pr(p) for p in rep.statics] if rep is not None else [],
        "static_pairs": [pr(p) for p in rep.static_pairs] if rep is not None else [],
        "levels": rep.levels if rep is not None else {},
        "static_boxes": statics,
        "envelope_bounds": {"lo": np.asarray(spec.lo).tolist(), "hi": np.asarray(spec.hi).tolist()},
        "inner_mm": {"lo": np.asarray(model.inner[0]).tolist(), "hi": np.asarray(model.inner[1]).tolist()},
        "feasible": bool(model.feasible(meta)),
        "container": container,
        "meta": {"mode": meta.get("mode"), "overflow_mm": float(meta.get("overflow_mm", 0.0) or 0.0),
                 "unmounted": list(meta.get("unmounted") or []), "mounts": mounts,
                 "brackets": [{"name": b["name"], "pid": b["pid"], "mass_kg": b.get("mass_kg"),
                               "reserve": b.get("reserve")} for b in meta.get("brackets") or []],
                 "com_shift_mm": meta.get("com_shift_mm"), "dropped": list(meta.get("dropped") or []),
                 "stack": ({k: meta.get(k) for k in STACK_KEYS} if meta.get("stack_span") is not None else None)},
        "poses": pose_rows,
        "unplaced": list(unplaced),
        "world": world,
        "mass": mass,
        "volume_mm3": {pid: (float(r.volume_mm3) if r.volume_mm3 is not None else None) for pid, r in recs.items()},
        "overlap_dirs": overlap_dirs,
        "certificate": None,              # set by the parent once certificate.json is written
        "certificate_json": cert_json,    # popped by the parent; written only for a certified layout
        "proof_md": proof_md,
        "validate_s": time.perf_counter() - t0,
    }
    return _js(out)


def run_job(job: dict) -> dict:
    """One variant. job: kind ('pack' | 'validate'), form_factor, key, variant_id, records, files, out_dir, and
    packer, seed, budget_evals, wall_limit_s, record_steps (pack; default true), live_path (pack; optional) or poses
    (validate). A pack with record_steps also returns `steps`, the search's recorded improvements (engine.steps);
    with live_path it also writes the best layout so far to that file while it packs (engine.live, t2s-live-steps/1)
    and returns `live`, the lines written and the seconds spent writing them."""
    t_start = time.perf_counter()
    out = {"variant_id": job["variant_id"], "status": "failed", "setup_s": None, "pack_s": None,
           "evals_used": None, "error": None, "geometry": None}
    try:
        if _W["form_factor"] != job["form_factor"]:
            _pin(job["form_factor"])
        recs = job["records"]
        key = job["key"]
        container = job.get("container")
        if job["kind"] == "pack":
            if job.get("live_path"):          # the parent reads this file appearing as "packing has started"
                from pathlib import Path
                Path(job["live_path"]).parent.mkdir(parents=True, exist_ok=True)
                Path(job["live_path"]).touch()
            from t2s.bench.instances import Instance
            from t2s.bench.variants import run_variant

            from . import steps
            from .container import ContainerModel, container_setup
            from .setup import coordinator_setup
            live = None
            try:
                with wall_guard(job.get("wall_limit_s")):
                    t0 = time.perf_counter()
                    setup = _W["setups"].get(key)
                    if setup is None and container is not None:
                        cm = ContainerModel(recs, container)
                        setup = container_setup(Instance(key, key, 1, recs), PRESET, cm)
                        _W["setups"][key] = setup
                        _W.setdefault("models", {})[key] = cm
                    elif setup is None:
                        setup = coordinator_setup(Instance(key, key, 2, recs), frame_preset(), job["form_factor"])
                        _W["setups"][key] = setup
                    out["setup_s"] = round(time.perf_counter() - t0, 3)
                    t0 = time.perf_counter()
                    record = job.get("record_steps", True)
                    if record and job.get("live_path"):
                        from .live import LiveWriter
                        live = LiveWriter(job["live_path"], recs, float(job["budget_evals"]))
                    with steps.recording(record, live) as rec:
                        res = run_variant(setup, job["packer"], int(job["seed"]), float(job["budget_evals"]))
                    out["pack_s"] = round(time.perf_counter() - t0, 3)
                    if live is not None:      # the final best, if it is still waiting for its interval
                        live.close(final=True)
                        out["live"] = {"lines": live.k, "improvements": live.seen, "write_s": round(live.write_s, 4),
                                       "error": live.broken}
            except WallLimit as exc:
                out["status"] = "timed_out"
                out["error"] = str(exc)
                out["pack_s"] = round(time.perf_counter() - t_start, 3)
                return out
            finally:
                if live is not None:
                    live.close(final=False)
            out["evals_used"] = int(round(res["used"]))
            b = res["best"]
            poses = [(pid, int(o), np.asarray(t, float)) for pid, o, t in b.poses]
            unplaced, meta = list(b.unplaced), dict(b.meta or {})
            model = _W["models"][key] if container is not None else setup.decoders["box"]
            if container is not None:
                meta["mode"] = model.mode
            decoded = {str(k): int(v) for k, v in (meta.get("pad_orients") or {}).items()}
            if rec is not None:
                if container is not None:
                    com_box = container.get("com_box_mm")
                else:
                    from t2s.core.formfactor import FORM_FACTORS
                    com_box = FORM_FACTORS[job["form_factor"]]["com_box_mm"]
                out["steps"] = steps.worker_payload(recs, rec, res["used"], com_box)
        else:
            poses = [(pid, int(o), np.asarray(t, float)) for pid, o, t in job["poses"]]
            decoded = {}
            placed = {p for p, _, _ in poses}
            unplaced = [p for p in recs if p not in placed]
            if container is not None:
                from .container import ContainerModel
                model = ContainerModel(recs, container)
                meta = {"mode": model.mode}
            else:
                from .setup import stage2_model
                model = stage2_model(recs, job["form_factor"])
                meta = proposed_meta(model, recs, poses)
        out["geometry"] = validate_layout(key, job["variant_id"], recs, model, poses, meta, unplaced,
                                          job.get("out_dir"), job["files"], decoded)
        out["status"] = "done"
    except WallLimit as exc:
        out["status"] = "timed_out"
        out["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001 - recorded on the variant, never hidden
        out["status"] = "failed"
        out["error"] = f"{type(exc).__name__}: {exc}"
        out["traceback"] = traceback.format_exc(limit=8)
    out["wall_s"] = round(time.perf_counter() - t_start, 3)
    return out
