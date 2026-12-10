"""Brief to parts: the rules proposer's part list and the part records the packer reads (spec section 4).

For each catalog part: STL bytes from V3's existing data/builder/cad through CadStore.entry() and stl_path() only
(never geometry(), whose fallback writes there), else a box of the catalog's dims_mm, labelled IDEALIZED,
"simplified shape". Then parts.build.build_part, with mass_override_kg and subsystem set as ProjectStore.apply_entry
does and tags = [] (no PC/104 tag, as send.py). External parts and the frame are not packed. No BuilderStore,
ProjectStore or other store that writes V3's data/ is ever instantiated.

A brief's user part (t2s-brief/1 {stl_path, mass_g, name, qty, slot?, subsystem?}) is the STL file itself, read from
the repo, built by the same build_part with the user's mass as a fixed mass (V3's USER_MASS). It is always packed,
its shape is "cad" (its real mesh), its source "user", its mass source "user", and its id is user_part_ids()'s.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from .. import paths
from ..contract import CUSTOM, PartChoice, RunPart, check_unique_part_ids, instance_id

paths.ensure_import_paths()

from benchmarks.brief import Brief, CatalogPart, UserPart  # noqa: E402

IDEALIZED_LABELS = ["IDEALIZED", "simplified shape"]
USER_CATEGORY = "user"                    # RunPart.category of a brief's user part (it has no catalog category)
USER_LABELS = ["user part"]
USER_VENDOR = "user-supplied"
# brief subsystem -> V3's project subsystem (builder/send.SUBSYSTEM's vocabulary), for a user part's PartEntry
V3_SUBSYSTEM = {"payload": "payload", "adcs": "adcs", "power": "power", "comms": "electronics", "obc": "electronics",
                "gnss": "electronics", "propulsion": "tanks", "structure": "structure"}

# catalog category -> brief subsystem (the job a part does), as benchmarks/backends/v3.py SUBSYSTEM_SLOTS
CATEGORY_SUBSYSTEM = {
    "camera": "payload", "adcs_unit": "adcs", "reaction_wheel": "adcs", "magnetorquer": "adcs",
    "star_tracker": "adcs", "sun_sensor": "adcs", "eps": "power", "battery": "power", "solar_panel": "power",
    "radio": "comms", "antenna": "comms", "obc": "obc", "gnss": "gnss", "propulsion": "propulsion",
    "structure": "structure",
}
PLACE_ROLE = {"internal": "packed", "external": "external", "frame": "frame"}
# brief subsystem -> the Builder slots that do that job (benchmarks/backends/v3.py SUBSYSTEM_SLOTS)
SUBSYSTEM_SLOTS = {
    "payload": ("payload",), "adcs": ("adcs", "wheels", "magnetorquer", "star_tracker", "sun_sensor"),
    "power": ("eps", "battery", "solar"), "comms": ("radio_ttc", "antenna_ttc", "radio_data", "antenna_data"),
    "obc": ("obc",), "gnss": ("gnss",), "propulsion": ("propulsion",), "structure": ("structure",),
}
PACKED_SIZES = ("3U", "6U", "12U")
STACK_BOARD = None      # V6 sets this to a function(catalog id) -> True for a PC/104 board that goes in the card stack
V6_OUTLINE_NAME = "unit-format-outline.stl"      # t2s_v6.library.UNIT_OUTLINE_NAME: the file name of V6's outlines
PREPARE_CAD = None      # V6 sets this to a function(catalog ids): it stores the shape of each part before the plan reads it


def v6_rules() -> None:
    """V6's rules in a spawned worker process: the parent's library.install() set STACK_BOARD and PREPARE_CAD for the
    parent only, but the worker inherits the environment (T2S_V6_LIBRARY=1, or T2S_V6_RULES=1 from V6's own flow)."""
    import os
    import sys
    if STACK_BOARD is not None or "1" not in (os.environ.get("T2S_V6_LIBRARY"), os.environ.get("T2S_V6_RULES")):
        return
    v6_server = str(paths.REPO / "v6" / "server")
    if v6_server not in sys.path:
        sys.path.insert(0, v6_server)
    try:
        from t2s_v6 import library
    except ImportError:          # a clone without v6/
        return
    library.install()


@dataclass
class PartsPlan:
    """What the rules proposer chose: one RunPart per physical unit, plus how it chose them."""
    parts: list[RunPart]
    choices: list[PartChoice]
    reason: str
    added_frame: str | None = None
    stl: dict[str, bytes] = field(default_factory=dict)      # part_id -> STL bytes (packed parts only)
    left_out: list[str] = field(default_factory=list)        # Builder picks the proposer could not take, and why
    missing: list[str] = field(default_factory=list)         # required subsystems the Builder fill left without a part

    @property
    def packed(self) -> list[RunPart]:
        return [p for p in self.parts if p.role == "packed"]


def catalog_version() -> str:
    h = hashlib.sha256()
    for f in sorted(paths.CATALOG_DATA.glob("*.json")):
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def _slot_places() -> tuple[dict[str, str], dict[str, str]]:
    from t2s.builder.recommend import SLOTS
    by_slot = {s.id: s.place for s in SLOTS}
    by_cat: dict[str, str] = {}
    for s in SLOTS:
        for c in s.categories:
            by_cat.setdefault(c, s.place)
    return by_slot, by_cat


def slot_fits(category: str, slot: str | None) -> bool:
    """True when `slot` is a Builder slot (recommend.SLOTS) that takes parts of this catalog category."""
    from t2s.builder.recommend import SLOT
    s = SLOT.get(slot) if slot else None
    return s is not None and category in s.categories


def subsystem_fits(category: str, subsystem: str | None) -> bool:
    """True when some Builder slot for this subsystem takes parts of this category (a radio can be payload; a
    battery cannot)."""
    from t2s.builder.recommend import SLOT
    return any(category in SLOT[s].categories for s in SUBSYSTEM_SLOTS.get(subsystem or "", ()) if s in SLOT)


def role_for(category: str, slot: str | None) -> str:
    """packed, external or frame. A slot decides only when it takes this category; otherwise the category's own
    default slot does, so a brief cannot turn an internal part external (never packed or checked) by its slot."""
    by_slot, by_cat = _slot_places()
    if category == "structure":
        return "frame"
    place = by_slot.get(slot) if slot_fits(category, slot) else None
    return PLACE_ROLE[place or by_cat.get(category, "internal")]


def frame_size(c: dict) -> str | None:
    """The packed size (3U, 6U, 12U) a catalog structure is made for, from its `fits` text; None for other sizes."""
    fits = (c.get("fits") or "").strip()
    return next((ff for ff in PACKED_SIZES if fits.startswith(f"{ff} ")), None)


def frame_fits(c: dict, form_factor: str) -> bool:
    return frame_size(c) == form_factor


def merge_entries(entries: list[tuple[str, int, str | None, str | None]]
                  ) -> list[tuple[str, int, str | None, str | None]]:
    """One entry per catalog id, quantities summed (the first slot and subsystem kept), so two entries for the same
    id can never become two units with one part_id."""
    out: dict[str, list] = {}
    for cid, qty, slot, sub in entries:
        if cid in out:
            out[cid][1] += qty
        else:
            out[cid] = [cid, qty, slot, sub]
    return [tuple(e) for e in out.values()]


def default_frame(form_factor: str) -> dict | None:
    """The lightest catalog structure made for this size with a published mass (the V3 Builder always fills its
    structure slot); None when the catalog has none."""
    from t2s.builder import catalog as K
    cands = [c for c in K.by_category("structure")
             if (c.get("fits") or "").startswith(f"{form_factor} ") and K.mass_kg(c) is not None]
    return min(cands, key=lambda c: (K.mass_kg(c), c["id"])) if cands else None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-") or "part"


def user_part_ids(brief: Brief) -> list[tuple[str, UserPart]]:
    """(id, part) for each user part of the brief, in brief order: "user-<slug of its name>", with -2, -3 ... when two
    names give the same slug. The id plays the catalog id's part: part ids are instance_id(id, n, qty), the BOM row
    and required_parts count it, and propose_layout takes it in `parts`."""
    out: list[tuple[str, UserPart]] = []
    seen: set[str] = set()
    for p in brief.required_parts:
        if isinstance(p, UserPart):
            base = f"user-{_slug(p.name)}"
            uid, k = base, 2
            while uid in seen:
                uid, k = f"{base}-{k}", k + 1
            seen.add(uid)
            out.append((uid, p))
    return out


def user_stl_path(up: UserPart) -> Path:
    """The user part's STL file inside the repo (links resolved). Raises ValueError when it is not one."""
    root = paths.REPO.resolve()
    p = (root / up.stl_path).resolve()
    if root not in p.parents:
        raise ValueError(f"{up.stl_path} resolves outside the repository")
    if not p.is_file():
        raise ValueError(f"there is no file at {up.stl_path}")
    return p


def user_subsystem(up: UserPart) -> str | None:
    """The user part's job: its own subsystem, else the subsystem whose slots include its slot."""
    if up.subsystem:
        return up.subsystem
    return next((sub for sub, slots in SUBSYSTEM_SLOTS.items() if up.slot in slots), None)


def _cad_store():
    """V3's CadStore, read-only: only when its folder already exists (its constructor would create it)."""
    from t2s.builder.cad import CAD_DIR, CadStore
    return CadStore(CAD_DIR) if CAD_DIR.is_dir() else None


# Catalog ids whose maker's CAD is imported but cannot be used (cad_mass_ok), for the run's "not checked yet" sentence.
CAD_OPEN: set[str] = set()


def cad_mass_ok(cid: str, data: bytes) -> bool:
    """Whether V3 can compute mass properties from this CAD mesh (parts.build.build_part gives a volume). Most makers'
    meshes are not closed solids (13 of the 14 V3 records, 2026-11-17): V3 then withholds the part's centre of mass,
    the certifier cannot assess the CDS box and no layout certifies. Judged once per file (SHA-256) and kept beside
    the CAD store (data/builder/cad_mass_v4.json, gitignored like the files), whatever data folder a run uses, since a
    large mesh takes up to a minute."""
    import hashlib
    import json

    from t2s.builder.cad import CAD_DIR
    sha = hashlib.sha256(data).hexdigest()
    f = CAD_DIR.parent / "cad_mass_v4.json"
    try:
        known = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        known = {}
    if sha in known:
        return bool(known[sha]["ok"])
    from t2s.parts.build import build_part
    try:
        ok = build_part(data, cid, cid).volume_mm3 is not None
    except Exception:  # noqa: BLE001 - an unreadable mesh is not usable
        ok = False
    known[sha] = {"id": cid, "ok": ok}
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(known, indent=1), encoding="utf-8")
    tmp.replace(f)
    return ok


def part_stl(cid: str, cad=None, in_frame: bool = True) -> tuple[bytes, str]:
    """(STL bytes, shape): the imported CAD when V3 has it and can compute its mass properties (cad_mass_ok), else a
    box of the catalog's published size. in_frame False: the part goes in a plain box, not a CubeSat frame."""
    from t2s.bench.instances import _box_stl
    from t2s.builder import catalog as K
    stored = cad.entry(cid) if cad is not None else None
    if stored and stored.get("source_name") == V6_OUTLINE_NAME and (STACK_BOARD is None or not in_frame):
        # V6's outline of a frame-width part (trimmed to a CubeSat's inner section, corners notched for its rails),
        # left in the store by a V6 run: V4 alone, and any plain box, packs the part's own box
        stored = None
    if stored:
        try:
            p = cad.stl_path(cid)
            if p.is_file() and p.suffix.lower() == ".stl":
                data = p.read_bytes()
                if cad_mass_ok(cid, data):
                    CAD_OPEN.discard(cid)
                    return data, "cad"
                CAD_OPEN.add(cid)
        except (KeyError, OSError):
            pass
    dims = K.dims_mm(K.by_id(cid))
    if dims is None:
        raise ValueError(f"{cid} has no published size")
    return _box_stl(dims), "idealized_box"


def _mass_source(c: dict) -> str:
    m = c.get("mass_kg") or {}
    if m.get("value") is None:
        return "not published"
    return f"catalog {m['source']}" if m.get("source") else "catalog"


def _source_url(c: dict) -> str | None:
    m = c.get("mass_kg") or {}
    src = (c.get("sources") or {}).get(m.get("source") or "S1") or {}
    return c.get("datasheet_url") or src.get("url")


def plan_parts(brief: Brief, form_factor: str, entries: list[tuple[str, int, str | None, str | None]] | None = None,
               with_geometry: bool = True, builder_fill: bool = False,
               brief_qty: dict[str, int] | None = None,
               users: list[tuple[str, UserPart, int]] | None = None) -> PartsPlan:
    """The rules proposer: the brief's catalog parts as given; with `builder_fill`, plus what V3's Builder engine
    recommends for each required subsystem the brief names no part for (engine.builder_fill); and a frame for the
    size when the brief names none (the Builder's pick with `builder_fill`, else the lightest catalog structure).
    entries (propose_layout): [(catalog_id, qty, slot, subsystem)] instead of the brief's, never filled.
    users: [(user part id, UserPart, qty)]; by default the brief's own user parts (none with `entries` unless given).
    brief_qty (propose_layout): catalog or user part id -> the quantity the brief asks for. Units up to it keep
    source "brief" (or "user"); any other unit is "proposed", so the "no layout of the brief's parts exists" and mass-floor proofs (which trust
    the brief label) never count parts the brief did not ask for.
    with_geometry: build the STL bytes and read each packed part's box from build_part (its canonical frame, the
    frame poses use).
    form_factor "custom" (the brief's own container, not a CubeSat): no frame is added and V3's Builder fill is not
    used (the Builder designs CubeSats), so the parts are exactly the brief's (or the proposer's)."""
    from t2s.builder import catalog as K
    v6_rules()
    custom = form_factor == CUSTOM
    if custom:
        builder_fill = False
    if entries is None:
        entries = [(p.catalog_id, p.qty, p.slot, p.subsystem) for p in brief.required_parts
                   if isinstance(p, CatalogPart)]
        if users is None:
            users = [(uid, up, up.qty) for uid, up in user_part_ids(brief)]
    users = list(users or [])
    entries = merge_entries(list(entries))
    # A frame made for another size is ignored (never a 3U frame's mass in a 12U BOM); the size's default frame
    # is added instead, and required_parts then says the brief's frame is missing.
    dropped = [cid for cid, *_ in entries
               if K.by_id(cid)["category"] == "structure" and not frame_fits(K.by_id(cid), form_factor)]
    rows = [dict(cid=cid, qty=qty, slot=slot, sub=sub, source="brief", why=None,
                 brief_qty=qty if brief_qty is None else min(qty, brief_qty.get(cid, 0)))
            for cid, qty, slot, sub in entries if cid not in dropped]
    for r in rows:
        if r["brief_qty"] == 0:
            r["source"] = "proposed"
            r["why"] = "The proposer added it; the brief does not ask for it."
    for uid, up, qty in users:
        bq = qty if brief_qty is None else min(qty, brief_qty.get(uid, 0))
        rows.append(dict(cid=uid, qty=qty, slot=up.slot, sub=user_subsystem(up), source="user" if bq else "proposed",
                         role="packed", user=up, brief_qty=bq,
                         why=f"The brief's own part: the mesh in {up.stl_path} with the {up.mass_g:g} g the user "
                             "gives for one unit."))
    for r in rows:
        if "user" in r:
            continue
        r["role"] = role_for(K.by_id(r["cid"])["category"], r["slot"])
        r["sub"] = _subsystem(K.by_id(r["cid"])["category"], r["sub"])
    added = None
    fill = None
    has_frame = any(r["role"] == "frame" for r in rows)
    if builder_fill:
        from .builder_fill import fill as builder_fill_parts
        fill = builder_fill_parts(brief, form_factor, {r["sub"] for r in rows} | ({"structure"} if has_frame else set()),
                                  {r["cid"] for r in rows}, need_frame=not has_frame)
        for f in fill.added:
            c = K.by_id(f.catalog_id)
            rows.append(dict(cid=f.catalog_id, qty=f.qty, slot=f.slot, sub=_subsystem(c["category"], f.subsystem),
                             source="builder", why=f.reason, role=role_for(c["category"], f.slot)))
        if fill.frame is not None:
            rows.append(dict(cid=fill.frame.catalog_id, qty=1, slot="structure", sub="structure", source="builder",
                             why=fill.frame.reason, role="frame"))
            added = fill.frame.catalog_id
            has_frame = True
    if not has_frame and not custom:
        fr = default_frame(form_factor)
        if fr is not None:
            rows.append(dict(cid=fr["id"], qty=1, slot="structure", sub="structure", source="default", role="frame",
                             why=f"The brief names no {form_factor} frame, so V4 adds the lightest {form_factor} "
                                 "catalog structure (not packed)."))
            added = fr["id"]
    if with_geometry and not custom and PREPARE_CAD is not None:
        # the same shapes whoever chose the parts (V6's picker or an agent's brief): library STLs, frame-width outlines
        PREPARE_CAD([r["cid"] for r in rows if "user" not in r])
    cad = _cad_store() if with_geometry else None
    parts: list[RunPart] = []
    choices: list[PartChoice] = []
    stl: dict[str, bytes] = {}
    for r in rows:
        cid, qty, role, sub = r["cid"], r["qty"], r["role"], r["sub"]
        up: UserPart | None = r.get("user")
        if up is not None:      # the user's own mesh, always: its size comes from it even without geometry
            c = {"manufacturer": USER_VENDOR, "product": up.name, "category": USER_CATEGORY,
                 "mass_kg": {"value": up.mass_g / 1000.0}}
            dims = None
            data, shape = user_stl_path(up).read_bytes(), "cad"
        else:
            c = K.by_id(cid)
            dims = K.dims_mm(c)
            shape = "idealized_box"
            data = None
            if role == "packed" and with_geometry:
                data, shape = part_stl(cid, cad, in_frame=not custom)
        bq = r.get("brief_qty", qty)
        own = r["source"] in ("brief", "user")
        if own and bq < qty:     # the brief's units, then the proposer's extra ones
            choices.append(PartChoice(catalog_id=cid, qty=bq, role=role, subsystem=sub, shape=shape,
                                      source=r["source"], reason=r["why"]))
            choices.append(PartChoice(catalog_id=cid, qty=qty - bq, role=role, subsystem=sub, shape=shape,
                                      source="proposed", reason=f"The proposer added {qty - bq} more than the "
                                                                f"{bq} the brief asks for."))
        else:
            choices.append(PartChoice(catalog_id=cid, qty=qty, role=role, subsystem=sub, shape=shape,
                                      source=r["source"], reason=r["why"]))
        for n in range(1, qty + 1):
            pid = instance_id(cid, n, qty)
            src = "proposed" if own and n > bq else r["source"]
            if data is not None:
                bmin, bmax = _canonical_box(data, pid)
                stl[pid] = data
            else:
                d = dims or (1.0, 1.0, 1.0)
                bmin, bmax = [-v / 2 for v in d], [v / 2 for v in d]
            bmin, bmax = [round(v, 6) for v in bmin], [round(v, 6) for v in bmax]   # dims from the rounded box
            labels = list(IDEALIZED_LABELS) if shape == "idealized_box" else []
            if up is not None:
                labels += USER_LABELS
            if role != "packed" and dims is None:
                labels.append("size not published")
            if c.get("mass_kg", {}).get("value") is None:
                labels.append("mass not published")
            if r["source"] == "builder":
                labels.append("filled by V3's Builder")
            parts.append(RunPart(
                part_id=pid, catalog_id=cid, name=up.name if up is not None else f"{c['manufacturer']} {c['product']}",
                vendor=c["manufacturer"], category=c["category"], subsystem=sub, role=role,
                mass_kg=up.mass_g / 1000.0 if up is not None else K.mass_kg(c),
                mass_source="user" if up is not None else _mass_source(c),
                source_url=None if up is not None else _source_url(c),
                dimensions_mm=[round(b - a, 6) for a, b in zip(bmin, bmax)],
                bbox_min_mm=bmin, bbox_max_mm=bmax, shape=shape, labels=labels, source=src))
    check_unique_part_ids(parts)
    n_ext = sum(1 for p in parts if p.role == "external")
    reason = "The rules proposer takes the brief's catalog parts as given"
    if users:
        reason += (", takes " + ", ".join(f"{up.name} x{qty} ({up.stl_path}, {up.mass_g:g} g each)"
                                          for _, up, qty in users)
                   + " as the user's own " + ("part" if len(users) == 1 else "parts")
                   + " (the STL mesh, packed, with the mass the user gives)")
    if dropped:
        reason += (f", leaves out {', '.join(dropped)} because a CubeSat frame does not go in a custom container"
                   if custom else f", leaves out {', '.join(dropped)} because it is not a {form_factor} frame")
    filled = [f for f in (fill.added if fill else [])]
    if filled:
        subs = list(dict.fromkeys(f.subsystem for f in filled))
        reason += (", adds V3's Builder picks for " + ", ".join(subs) + " because the brief requires "
                   + ("it" if len(subs) == 1 else "them") + " and names no part for "
                   + ("it" if len(subs) == 1 else "them") + " ("
                   + ", ".join(f"{f.catalog_id} x{f.qty}" for f in filled) + ")")
    if added:
        how = "V3's Builder pick" if fill and fill.frame is not None else "the lightest catalog structure"
        reason += (f", adds {how} for the {form_factor} frame ({added}) because the brief names "
                   + ("no frame of that size" if dropped else "none"))
    if custom:
        reason += (". External hardware is not packed" if n_ext else "") + (
            ". The parts go in the brief's custom container, a plain box with no CubeSat frame, and V3's Builder "
            "fill is not used because the Builder designs CubeSats.")
    else:
        reason += (". External hardware is not packed" if n_ext else "") + ", and the frame is not packed."
    if fill and fill.left_out:
        reason += " " + " ".join(fill.left_out)
    if fill and fill.missing:
        reason += (" No usable Builder pick is left for " + ", ".join(fill.missing) + ", so "
                   + ("it stays" if len(fill.missing) == 1 else "they stay") + " without a part.")
    return PartsPlan(parts=parts, choices=choices, reason=reason, added_frame=added, stl=stl,
                     left_out=list(fill.left_out) if fill else [], missing=list(fill.missing) if fill else [])


def _subsystem(category: str, sub: str | None) -> str | None:
    """The brief subsystem a part counts for: the given one when some slot for it takes this category (a radio can
    be payload; a battery cannot), else the category's own."""
    if not subsystem_fits(category, sub):
        sub = None
    return sub or CATEGORY_SUBSYSTEM.get(category)


_BOX_CACHE: dict[str, tuple[list[float], list[float]]] = {}


def _canonical_box(data: bytes, pid: str) -> tuple[list[float], list[float]]:
    """The part's box in the canonical frame build_part puts it in (poses rotate about that frame's origin)."""
    key = hashlib.sha256(data).hexdigest()
    if key not in _BOX_CACHE:
        from t2s.parts.build import build_part
        r = build_part(data, pid, pid)
        _BOX_CACHE[key] = (r.v.min(0).tolist(), r.v.max(0).tolist())
    return _BOX_CACHE[key]


def build_records(plan_parts_: list[RunPart], stl: dict[str, bytes]) -> dict:
    """part_id -> PartRecord for the packed parts, built exactly as V3 builds a Builder send's parts: send() sets each
    project entry (mm units confirmed, catalog mass as a fixed mass, the send.SUBSYSTEM subsystem, tags = [] with
    tags_user, so no PC/104-stack tag), the project builds the record with build_part, and ProjectStore.apply_entry
    overlays the entry. Here the entry is an in-memory PartEntry; no ProjectStore is created."""
    from t2s.builder.send import SUBSYSTEM
    from t2s.parts.build import build_part, sha256_bytes
    from t2s.service.project import PartEntry, ProjectStore
    v6_rules()
    recs = {}
    for p in plan_parts_:
        if p.role != "packed":
            continue
        data = stl[p.part_id]
        e = PartEntry(id=p.part_id, name=p.name[:80], file=f"{p.part_id}.stl", sha256=sha256_bytes(data), units="mm",
                      units_confirmed=True, suggested_units="mm", source="builder")
        e.mass_override_kg = p.mass_kg                  # send.py: the catalog mass as a fixed mass (user: its own)
        if p.category == USER_CATEGORY:                 # a user part is an upload with the user's mass (USER_MASS)
            e.source = "upload"
            e.subsystem_override = V3_SUBSYSTEM.get(p.subsystem or "", "unknown")
        else:
            e.subsystem_override = SUBSYSTEM.get(p.category, "unknown")
        # send.py gives no PC/104-stack tag. V6 sets STACK_BOARD, and a board it names joins the frame model's stack.
        e.tags, e.tags_user = (["pcb"] if STACK_BOARD is not None and STACK_BOARD(p.catalog_id) else []), True
        r = build_part(data, e.name, e.id, units="mm", units_confirmed=True, file=e.file)
        recs[p.part_id] = ProjectStore.apply_entry(r, e)
    return recs
