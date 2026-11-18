"""list_catalog: the Builder catalog parts a brief can name, read-only (the Brief screen's picker, `t2s4 catalog`).

The rows come from V3's Builder catalog (backend/src/t2s/builder/catalog/data) through the same helpers the brief
check uses (engine.parts: role_for, subsystem_fits, frame_size), so a part the picker offers for a job is one
validate_brief accepts for it. Nothing is written.
"""
from __future__ import annotations

from .. import contract as C
from .. import paths
from ..engine.parts import SUBSYSTEM_SLOTS, _source_url, catalog_version, frame_size, role_for, subsystem_fits

paths.ensure_import_paths()

SOURCE = "V3 Builder catalog (backend/src/t2s/builder/catalog/data), compiled 2026-10-25 from makers' pages and datasheets"


def _row(c: dict) -> C.CatalogRow:
    from t2s.builder import catalog as K
    cat = c["category"]
    dims = K.dims_mm(c)
    role = role_for(cat, None)
    return C.CatalogRow(
        catalog_id=c["id"], name=f"{c['manufacturer']} {c['product']}", vendor=c["manufacturer"], category=cat,
        category_label=K.CATEGORIES.get(cat, cat.replace("_", " ")),
        subsystems=[s for s in SUBSYSTEM_SLOTS if subsystem_fits(cat, s)],
        role=role, mass_kg=K.mass_kg(c),
        dims_mm=[float(x) for x in dims] if dims else None,
        frame_for=frame_size(c) if cat == "structure" else None,
        v4_can_pack=role != "packed" or dims is not None, source_url=_source_url(c))


def list_catalog(inp: C.ListCatalogIn) -> C.ListCatalogOut:
    from t2s.builder import catalog as K
    words = (inp.query or "").lower().split()
    rows = []
    for c in sorted(K.components(), key=lambda c: (c["category"], c["manufacturer"], c["product"], c["id"])):
        if inp.category and c["category"] != inp.category:
            continue
        hay = " ".join((c["id"], c["manufacturer"], c["product"], c["category"])).lower()
        if any(w not in hay for w in words):
            continue
        rows.append(_row(c))
    return C.ListCatalogOut(source=SOURCE, catalog_version=catalog_version(), count=len(rows), parts=rows)
