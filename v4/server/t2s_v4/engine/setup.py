"""The Stage 2 packer setup V3's coordinator uses for a sent Builder project, rebuilt in process (03-v4-parity.md).

A Builder send makes a project with V3's DEFAULT_SETTINGS (service/project.py); the benchmark adapter then selects
Stage 2. The coordinator turns that into its search context with service/context.build_context(records, 2,
stage2_mode=mode_for(cable slider), am_allowed=bracket budget > 0, am_level=mfg.rules.am_level(bracket budget),
com_first=com_first_mode(sliders, am_level)) and packs and validates with ctx.stage2_model() (coordinator.py
_refresh_inputs, _stage2_mode, _am_allowed, _am_level, _com_first). V4 calls the same functions with the same
settings, so the same parts get the same frame, rails, harness channel, mounting pads, bracket reach and bracket
choice. bench/variants.make_setup alone would build Stage2Model(records, "default"), whose bracket budget step is 1
where the coordinator's default (bracket budget 50) is 2.

The search setup (`coordinator_setup`) is bench/variants.Setup built as make_setup builds its Stage 2 branch, with
the coordinator's model as the box decoder.
"""
from __future__ import annotations

from .. import paths

paths.ensure_import_paths()

SEED = 99      # bench/variants.make_setup's default seed for the cost calibration and the normaliser


def project_settings() -> dict:
    """V3's settings for a freshly sent Builder project, at Stage 2 (what the benchmark adapter selects)."""
    import json

    from t2s.service.project import DEFAULT_SETTINGS
    s = json.loads(json.dumps(DEFAULT_SETTINGS))
    s["stage"] = 2
    return s


def model_options(settings: dict | None = None) -> dict:
    """The Stage 2 options the coordinator derives from the project settings."""
    from t2s.constraints.stage2_model import com_first_mode, mode_for
    from t2s.mfg.rules import am_level
    s = settings or project_settings()
    sl = s["sliders"]
    budget = float(sl.get("bracket_budget", 50))
    lvl = am_level(budget)
    return {"stage2_mode": mode_for(float(sl.get("cable", 0))), "am_allowed": budget > 0, "am_level": lvl,
            "com_first": int(s.get("stage", 1)) == 2 and com_first_mode(sl, lvl)}


def stage2_model(records: dict, form_factor: str, settings: dict | None = None):
    """The coordinator's Stage2Model for these records: build_context(...).stage2_model()."""
    from t2s.service.context import build_context
    ctx = build_context(records, 2, part_scale=1.0, form_factor=form_factor, **model_options(settings))
    return ctx.stage2_model()


def coordinator_setup(instance, preset: str, form_factor: str):
    """bench/variants.Setup for a Stage 2 instance with the coordinator's Stage2Model as its box decoder, built as
    make_setup builds its Stage 2 branch (one box decoder, cost 1, a normaliser from 300 random keys after 60
    calibration rows, the preset's slider weights) but without make_setup's own default model."""
    import numpy as np
    from t2s.bench.variants import Setup
    from t2s.core.formfactor import COM_BOX
    from t2s.objectives.metrics import part_phys
    from t2s.optimise.brkga import Evaluator
    from t2s.optimise.scalarize import PRESETS, Normaliser, alpha_from, slider_weights
    recs = instance.records
    model = stage2_model(recs, form_factor)
    ids = list(recs)
    ev = Evaluator(model, ids, {i: part_phys(recs[i]) for i in ids}, {i: recs[i].orient_bounds for i in ids},
                   float(model.inner[0][2]), com_box=COM_BOX.copy())
    rng = np.random.default_rng(SEED)
    keys = rng.random((60, ev.dim))
    for row in keys[:21]:            # make_setup's cost calibration rows (they also warm the decoder's caches)
        ev.evaluate(row)
    raws = [ev.evaluate(k).raw for k in rng.random((300, ev.dim))]
    norm = Normaliser()
    norm.update_from([r for r in raws if "D" in r])
    return Setup(instance, preset, slider_weights(PRESETS[preset], 2), alpha_from(PRESETS[preset]), norm,
                 {"box": model}, {"box": 1.0}, {"box": ev})
