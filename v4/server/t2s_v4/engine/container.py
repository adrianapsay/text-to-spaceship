"""Custom containers: pack and check inside a plain rectangular box that a brief gives (`container`), not a CubeSat.

A brief may name a container {inner_mm: [x, y, z], wall_mm?, name?, com_box_mm?} in place of a CubeSat size. V4 then
packs the brief's parts with the same V3 packers (bench/variants.run_variant, V1 and V4) and the same box decoder
(decoders/box_decoder.BoxDecoder), but the decoder's container is the brief's inner box, not V3's Stage 2 frame room:

* No CubeSat frame. There are no corner rails, 2 mm walls, end plates, harness channel, PC/104 stack or brackets, so
  Stage2Model is not used and none of its rules are checked. V3's own frame model stays untouched (backend/ is
  read-only for V4); this module only calls BoxDecoder, Evaluator, run_variant and the Validator with other bounds.
* Clearances. Parts keep the Stage 2 numbers by default, 2.2 mm from each other and 1.2 mm from the inside faces of
  the walls; a brief's min_clearance_mm above 2.2 mm raises the part gap the packer keeps and the certifier proves.
* The certifier is V3's collision ladder (collision/validate.Validator, G0 to G4) on a plain StageSpec: containment
  in the inner box less the wall clearance, and the part gap between every pair. There are no statics.
* The search scores length along z (from the -z face), the centre-of-mass distance to the container centre and the
  inertia, as V3's Stage 1 weights do (slider_weights(..., stage=1)). When the brief gives a centre-of-mass box it is
  a hard term of the search, as the CDS box is in Stage 2.

The coordinates are V3's: millimetres, origin at the container centre, so the inside spans -inner/2 to +inner/2.
"""
from __future__ import annotations

import math

from .. import paths

paths.ensure_import_paths()

SLACK = 0.002          # integer-µm rounding allowance on every gap the decoder keeps (as Stage2Model.SLACK)
PART_GAP_MM = 2.2      # V3 Stage 2 part-to-part clearance (constraints/stage2.C_PP), the default here too
WALL_GAP_MM = 1.2      # V3 Stage 2 part-to-wall clearance (constraints/stage2.C_WALL)
MODE = "custom container"


def job_container(brief) -> dict | None:
    """The plain-JSON container a pool job carries (None for a CubeSat brief)."""
    c = getattr(brief, "container", None)
    if c is None:
        return None
    lim = brief.constraints.min_clearance_mm
    return {"inner_mm": [float(v) for v in c.inner_mm], "wall_mm": c.wall_mm, "name": c.name,
            "com_box_mm": [float(v) for v in c.com_box_mm] if c.com_box_mm else None,
            "part_gap_mm": max(PART_GAP_MM, float(lim or 0.0)), "wall_gap_mm": WALL_GAP_MM}


def dims_text(v) -> str:
    return " x ".join(f"{float(x):g}" for x in v)


def describe(c: dict) -> str:
    """'the avionics bay, a plain box 300 x 200 x 120 mm inside' (name optional)."""
    name = (c.get("name") or "").strip()
    return (f"{name}, a plain box {dims_text(c['inner_mm'])} mm inside" if name else
            f"a plain box {dims_text(c['inner_mm'])} mm inside")


def room_mm(c: dict) -> list[float]:
    """The room a part's box must fit in: the inside less the wall clearance on both sides."""
    return [float(v) - 2 * float(c.get("wall_gap_mm", WALL_GAP_MM)) for v in c["inner_mm"]]


def fits_any_orientation(dims, room) -> bool:
    """True when a box of `dims` fits `room` in some axis-aligned orientation (sorted sides against sorted sides is
    exact for the 24 rotations, which only permute the axes)."""
    return all(a <= b + 1e-9 for a, b in zip(sorted(dims), sorted(room)))


class ContainerModel:
    """The decoder and the certifier's rules for one custom container. Duck-types the parts of Stage2Model that
    engine.worker reads: `inner`, `spec(meta, relaxed)`, `feasible(meta)` and `mode`."""

    mode = MODE

    def __init__(self, records: dict, container: dict):
        import numpy as np
        from t2s.decoders.box_decoder import BoxDecoder, ProxyPart
        self.container = dict(container)
        inner = np.asarray(container["inner_mm"], float)
        lo, hi = -inner / 2, inner / 2
        self.inner = (lo, hi)
        self.part_gap = float(container.get("part_gap_mm", PART_GAP_MM))
        self.wall_gap = float(container.get("wall_gap_mm", WALL_GAP_MM))
        gap = self.part_gap + SLACK
        # the box decoder inflates part boxes by half the part gap on every side, walls included (as Stage2Model)
        wall = self.wall_gap + SLACK - gap / 2
        ids = list(records)
        self.decoder = BoxDecoder([ProxyPart(i, records[i].boxes, records[i].allowed_orients) for i in ids],
                                  lo, hi, gap, wall)

    def spec(self, meta: dict | None = None, relaxed: bool = False):
        """The certifier's rules: every vertex inside the inner box less the wall clearance, every pair the part gap
        apart. A plain StageSpec (stage 1: V3 writes no Stage 2 frame block for it), no statics, nothing exempt."""
        from t2s.collision.validate import StageSpec
        lo, hi = self.inner
        return StageSpec(1, lo + self.wall_gap, hi - self.wall_gap, self.part_gap, self.wall_gap)

    def feasible(self, meta: dict | None = None) -> bool:
        return True          # no overflow (the decoder's bounds are the container) and no mounting model


def container_setup(instance, preset: str, model: ContainerModel):
    """bench/variants.Setup for a custom container: one box decoder (cost 1), Stage 1 slider weights, a normaliser
    from 300 random keys after 21 calibration rows, as make_setup builds its Stage 1 branch without the height-map
    decoder (V1 and V4 use only the box decoder)."""
    import numpy as np
    from t2s.bench.variants import Setup
    from t2s.objectives.metrics import part_phys
    from t2s.optimise.brkga import Evaluator
    from t2s.optimise.scalarize import PRESETS, Normaliser, alpha_from, slider_weights

    from .setup import SEED
    recs = instance.records
    ids = list(recs)
    com_box = model.container.get("com_box_mm")
    ev = Evaluator(model.decoder, ids, {i: part_phys(recs[i]) for i in ids}, {i: recs[i].orient_bounds for i in ids},
                   float(model.inner[0][2]), com_box=np.asarray(com_box, float) if com_box else None)
    rng = np.random.default_rng(SEED)
    keys = rng.random((60, ev.dim))
    for row in keys[:21]:
        ev.evaluate(row)
    raws = [ev.evaluate(k).raw for k in rng.random((300, ev.dim))]
    norm = Normaliser()
    norm.update_from([r for r in raws if "D" in r])
    return Setup(instance, preset, slider_weights(PRESETS[preset], 1), alpha_from(PRESETS[preset]), norm,
                 {"box": model.decoder}, {"box": 1.0}, {"box": ev})


def proof_preface(proof_md: str, layout_id: str, c: dict) -> str:
    """V3's proof text with its title and theorem replaced: V3 titles a plain StageSpec 'IDEALIZED (Stage 1)', which
    would read as simplified shapes and as zero clearance. Everything from Lemma 1 on is V3's, unchanged."""
    head = (f"# Proof that layout {layout_id} fits in a custom container\n\n"
            f"The container is the brief's custom container, {describe(c)}. It is not a CubeSat frame: it has no corner rails, end plates, harness "
            "channel, PC/104 stack or brackets, and none of those are checked.\n\n"
            f"**Theorem.** The parts below lie inside the container, at least {c.get('wall_gap_mm', WALL_GAP_MM):g} mm "
            f"from its inside faces and at least {c.get('part_gap_mm', PART_GAP_MM):g} mm from each other.\n")
    i = proof_md.find("## Lemma 1")
    return head + "\n" + (proof_md[i:] if i >= 0 else proof_md)


def fit_proof(own: list, c: dict, volumes: dict | None = None) -> str | None:
    """A sentence proving no layout of the brief's own packed parts fits the container, or None: one part that fits
    the room in none of its 24 orientations, or packed volumes above the room's whole volume."""
    room = room_mm(c)
    for p in own:
        if not fits_any_orientation(p.dimensions_mm, room):
            return (f"{p.name} ({dims_text(p.dimensions_mm)} mm) fits the custom container's room "
                    f"({dims_text(room)} mm inside the {c.get('wall_gap_mm', WALL_GAP_MM):g} mm wall clearance) in "
                    "none of its 24 orientations, so no layout of the brief's parts exists.")
    room_v = math.prod(room)
    vol = sum(((volumes or {}).get(p.part_id) or math.prod(p.dimensions_mm)) for p in own)
    if vol > room_v:
        return (f"The brief's packed parts take {vol / 1e3:.0f} cm3, more than the {room_v / 1e3:.0f} cm3 of the "
                f"custom container's whole room ({dims_text(room)} mm), so no layout of them exists.")
    return None
