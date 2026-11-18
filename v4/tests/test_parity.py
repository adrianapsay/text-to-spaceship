"""V3 parity (docs/agent/03-v4-parity.md): the same part set gets the same Stage 2 treatment in V4 as in V3.

The V3 side is built in process the way V3 builds it for a Builder send, with every write under a temporary folder:
the Builder design (as the V3 benchmark adapter makes it), builder.send.send() into a temporary projects root with a
temporary CadStore, the project's part records (build_part + ProjectStore.apply_entry), the adapter's Stage 2 switch,
and the coordinator's search context (service.context.build_context with the options the coordinator derives from
the project settings). The :8768 server is never called and V3's data/ is never touched.

Brief: deployables-12u-eo-xband-wings, where the V3 baseline found a Stage 2 VALIDATED layout
(benchmarks/results/2026-11-15-v3-baseline-60s.json).
"""
from __future__ import annotations

import numpy as np
import pytest

from benchmarks.brief import BRIEFS_DIR, load_brief

BRIEF = "deployables-12u-eo-xband-wings"


@pytest.fixture(scope="module")
def v3_side(tmp_path_factory):
    from t2s.builder.cad import CadStore
    from t2s.builder.send import send
    from t2s.constraints.stage2_model import com_first_mode, mode_for
    from t2s.mfg.rules import am_level
    from t2s.parts.build import build_part
    from t2s.service.context import build_context
    from t2s.service.project import ProjectStore

    from t2s_v4.engine.builder_fill import builder_design
    tmp = tmp_path_factory.mktemp("v3")
    b = load_brief(BRIEFS_DIR / f"{BRIEF}.json")
    d, a = builder_design(b, b.form_factor)
    sent = send(d, a, CadStore(tmp / "cad"), root=tmp / "projects")
    st = ProjectStore(sent["project"], root=tmp / "projects")
    st.settings["stage"] = 2                      # the adapter's PUT /api/settings {"stage": 2}
    recs = {}
    for pid, e in st.entries.items():             # what the coordinator's build jobs and apply_entry produce
        r = build_part(st.stl_path(e).read_bytes(), e.name, pid, units=e.units, units_confirmed=e.units_confirmed,
                       file=e.file)
        recs[pid] = ProjectStore.apply_entry(r, e)
    sl = st.settings["sliders"]                   # coordinator._stage2_mode/_am_allowed/_am_level/_com_first
    lvl = am_level(float(sl["bracket_budget"]))
    ctx = build_context(recs, 2, stage2_mode=mode_for(float(sl["cable"])), part_scale=1.0,
                        am_allowed=float(sl["bracket_budget"]) > 0, form_factor=st.settings["form_factor"],
                        am_level=lvl, com_first=com_first_mode(sl, lvl))
    units = {p["part_id"]: (p["catalog_id"], p["unit"]) for p in sent["parts"]}
    return {"brief": b, "sent": sent, "records": recs, "model": ctx.stage2_model(), "units": units,
            "ff": st.settings["form_factor"]}


@pytest.fixture(scope="module")
def v4_same_parts(v3_side):
    """V4's records and model for exactly the parts V3 sent, in V3's order."""
    from t2s_v4.contract import instance_id
    from t2s_v4.engine.parts import build_records, plan_parts
    from t2s_v4.engine.setup import stage2_model
    sent = v3_side["sent"]
    qty: dict[str, int] = {}
    slot: dict[str, str] = {}
    for p in sent["parts"]:
        qty[p["catalog_id"]] = qty.get(p["catalog_id"], 0) + 1
        slot[p["catalog_id"]] = p["slot"]
    plan = plan_parts(v3_side["brief"], v3_side["ff"], entries=[(c, q, slot[c], None) for c, q in qty.items()])
    recs = build_records(plan.parts, plan.stl)
    v4_id = {pid: instance_id(cid, n, qty[cid]) for pid, (cid, n) in v3_side["units"].items()}
    ordered = {v4_id[pid]: recs[v4_id[pid]] for pid in v3_side["records"]}      # V3's order
    return {"plan": plan, "records": ordered, "model": stage2_model(ordered, v3_side["ff"]), "map": v4_id}


def test_v3_sends_no_pc104_stack_and_v4_matches(v3_side, v4_same_parts):
    """V3's Builder send tags no part for the PC/104 stack (send.py), so 96 x 90 mm boards are free parts in both."""
    assert all(r.tags == [] for r in v3_side["records"].values())
    assert all(r.tags == [] for r in v4_same_parts["records"].values())
    assert v3_side["model"].pcb == [] and v4_same_parts["model"].pcb == []


def test_same_stage2_options(v3_side, v4_same_parts):
    m3, m4 = v3_side["model"], v4_same_parts["model"]
    for attr in ("mode", "am_level", "am_allowed", "com_first", "mfg", "reach", "harness_on", "com_shift_on"):
        assert getattr(m3, attr) == getattr(m4, attr), attr
    assert m3.am_level == 2           # the coordinator's default bracket budget (50); make_setup alone would give 1
    assert m3.fixed == m4.fixed == []
    for k in (0, 1):
        assert np.allclose(m3.inner[k], m4.inner[k])


def test_same_part_records(v3_side, v4_same_parts):
    m3, m4, mp = v3_side["model"], v4_same_parts["model"], v4_same_parts["map"]
    for pid, r3 in v3_side["records"].items():
        r4 = v4_same_parts["records"][mp[pid]]
        assert r3.mass_override_kg == r4.mass_override_kg and r3.mass_source == r4.mass_source, pid
        assert r3.subsystem == r4.subsystem and r3.status == r4.status, pid
        assert list(r3.allowed_orients) == list(r4.allowed_orients), pid
        assert np.allclose(r3.orient_bounds, r4.orient_bounds, atol=1e-6), pid
        assert np.isclose(r3.volume_mm3, r4.volume_mm3), pid
        p3, p4 = m3.pads[pid], m4.pads[mp[pid]]          # the mounting pad: face, axis and side
        assert np.allclose(p3[0], p4[0], atol=1e-6) and p3[1:] == p4[1:], pid
        assert m3.allowed[pid] == m4.allowed[mp[pid]], pid


def test_same_decoded_layouts(v3_side, v4_same_parts):
    """The same random keys decode to the same poses, mounts, brackets and overflow in both models."""
    m3, m4, mp = v3_side["model"], v4_same_parts["model"], v4_same_parts["map"]
    rng = np.random.default_rng(5)
    n = m3.n
    for _ in range(12):
        keys = rng.random(m3.dim)
        order = list(np.argsort(keys[:n]))
        r3 = m3.decode(order, keys[n:2 * n], keys[2 * n:])
        r4 = m4.decode(order, keys[n:2 * n], keys[2 * n:])
        assert [(mp[p], o) for p, o, _ in r3.poses] == [(p, o) for p, o, _ in r4.poses]
        assert all(np.allclose(t3, t4) for (_, _, t3), (_, _, t4) in zip(r3.poses, r4.poses))
        assert [mp[p] for p in r3.unplaced] == list(r4.unplaced)
        assert [mp[p] for p in r3.meta["unmounted"]] == r4.meta["unmounted"]
        assert r3.meta["overflow_mm"] == r4.meta["overflow_mm"]
        assert {mp[p]: o for p, o in r3.meta["pad_orients"].items()} == r4.meta["pad_orients"]
        assert [b["kind"] for b in r3.meta["brackets"]] == [b["kind"] for b in r4.meta["brackets"]]
        assert r3.penalty == pytest.approx(r4.penalty)


def test_builder_fill_takes_v3s_pick(v3_side):
    """The brief requires adcs and names no ADCS part: V4's rules proposer takes the part V3's Builder sends."""
    from t2s_v4.engine.parts import plan_parts
    b = v3_side["brief"]
    plan = plan_parts(b, b.form_factor, builder_fill=True)
    sent_ids = {p["catalog_id"] for p in v3_side["sent"]["parts"]}
    filled = [c for c in plan.choices if c.source == "builder"]
    assert [c.catalog_id for c in filled] == ["bct-xact-15"] and filled[0].subsystem == "adcs"
    assert filled[0].reason and "V3's Builder" in filled[0].reason
    assert {c.catalog_id for c in filled} <= sent_ids
    brief_ids = {p.catalog_id for p in b.required_parts}
    assert all(c.source == "brief" for c in plan.choices if c.catalog_id in brief_ids)
    # every V4 packed part is one V3 packs too; V3 also sends a GNSS receiver, which the brief does not require
    assert {p.catalog_id for p in plan.packed} <= sent_ids
    assert sent_ids - {p.catalog_id for p in plan.packed} == {"spacemanic-celeste"}
    assert "adcs" in {p.subsystem for p in plan.parts}
