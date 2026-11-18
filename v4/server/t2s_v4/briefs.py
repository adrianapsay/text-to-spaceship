"""Reading and checking a brief (t2s-brief/1) for V4.

`load(brief)` takes a dict, JSON text or a file path and returns (Brief or None, the brief's bytes, errors). The
bytes are what `brief_sha256` hashes: a file's own bytes, or for a dict or text the JSON V4 writes to the run folder.
`check(brief)` adds what V4 can and cannot run (`unsupported_reason`, never a failure) and catalog lookups: each
catalog id once, a slot that takes the part's category, a subsystem whose slots take it, and a frame made for the
brief's size. A user part's STL must be a file inside the repo, under the size caps, that V3's part loader reads as a
closed mesh (and not a part generate_part rejected), and its slot, when given, a Builder slot.

A brief given as a path must be a .json file inside the repository or T2S4_CWD (the folder `t2s4` runs from), so
REST and MCP callers cannot read other files through it.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import paths
from .contract import BriefError, ValidateBriefOut

paths.ensure_import_paths()

from benchmarks.brief import Brief, CatalogPart, LibraryPart, UserPart  # noqa: E402

PACKED = ("3U", "6U", "12U")


def brief_bytes(obj: dict[str, Any]) -> bytes:
    return (json.dumps(obj, indent=2) + "\n").encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def allowed_roots() -> list[Path]:
    roots = [paths.REPO.resolve()]
    if os.environ.get("T2S4_CWD"):
        roots.append(Path(os.environ["T2S4_CWD"]).resolve())
    return roots


def _inside(p: Path, roots: list[Path]) -> bool:
    return any(p == r or r in p.parents for r in roots)


def _resolve_path(text: str) -> Path | None:
    """The brief file for a path: a .json file inside the repo or T2S4_CWD (after resolving links), else None."""
    roots = allowed_roots()
    bases = [Path(os.environ["T2S4_CWD"])] if os.environ.get("T2S4_CWD") else []
    for base in bases + [Path.cwd(), paths.REPO]:
        p = (base / text)
        try:
            r = p.resolve()
        except (OSError, RuntimeError):
            continue
        if r.is_file() and r.suffix.lower() == ".json" and _inside(r, roots):
            return r
    return None


def load(brief: dict[str, Any] | str) -> tuple[Brief | None, bytes | None, dict | None, list[BriefError]]:
    """(validated Brief, bytes to hash and keep, raw dict, errors)."""
    raw: dict | None = None
    data: bytes | None = None
    if isinstance(brief, dict):
        raw, data = brief, brief_bytes(brief)
    elif isinstance(brief, str):
        text = brief.strip()
        if text.startswith("{"):
            data = brief.encode("utf-8")
        else:
            p = _resolve_path(text)
            if p is None:
                return None, None, None, [BriefError(
                    path="brief", message=f"No brief file at {text}. A brief path must name a .json file inside the "
                                          "repository or the folder t2s4 runs from.")]
            data = p.read_bytes()
        try:
            raw = json.loads(data)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            return None, data, None, [BriefError(path="brief", message=f"The brief is not valid JSON ({exc}).")]
        if not isinstance(raw, dict):
            return None, data, None, [BriefError(path="brief", message="The brief must be a JSON object.")]
    else:
        return None, None, None, [BriefError(path="brief", message="Pass the brief as JSON or a file path.")]
    try:
        b = Brief.model_validate(raw)
    except ValidationError as exc:
        return None, data, raw, _schema_errors(exc, raw)
    return b, data, raw, []


# A required part is one of three shapes; the key it carries says which one was meant.
_PART_KIND = (("stl_path", "UserPart"), ("library_id", "LibraryPart"), ("catalog_id", "CatalogPart"))
OUTSIDE_HINT = ("Copy the file inside the T2S folder, for example under v4/data/user-parts/<your team>/, and give "
                "that path (docs/USE-FROM-YOUR-AGENT.md).")


def _schema_errors(exc: ValidationError, raw: dict) -> list[BriefError]:
    """The brief's schema errors as paths and messages. A required part that fails is reported only against the part
    shape its keys name (a part with stl_path is a user part), without the branch name in the path, so an agent sees
    "required_parts.0.stl_path: ..." instead of a dozen errors about the two shapes it did not mean."""
    parts = raw.get("required_parts") if isinstance(raw.get("required_parts"), list) else []
    errs = []
    for e in exc.errors():
        loc = list(e["loc"])
        msg = e["msg"]
        if len(loc) >= 3 and loc[0] == "required_parts" and isinstance(loc[1], int) and loc[1] < len(parts) \
                and isinstance(parts[loc[1]], dict):
            meant = next((kind for key, kind in _PART_KIND if key in parts[loc[1]]), None)
            if meant is not None and isinstance(loc[2], str) and loc[2] in {k for _, k in _PART_KIND}:
                if loc[2] != meant:
                    continue
                del loc[2]
                if loc[2:] == ["stl_path"] and "repo-relative" in msg:
                    msg = f"{msg}. {OUTSIDE_HINT}"
        errs.append(BriefError(path=".".join(str(x) for x in loc) or "brief", message=msg))
    return errs


def catalog_errors(b: Brief) -> list[BriefError]:
    from t2s.builder import catalog as K
    from t2s.builder.recommend import SLOTS

    from .engine.parts import frame_fits, frame_size, slot_fits, subsystem_fits
    errs = []
    seen: dict[str, int] = {}
    for i, p in enumerate(b.required_parts):
        if not isinstance(p, CatalogPart):
            continue
        c = K.by_id(p.catalog_id)
        if c is None:
            errs.append(BriefError(path=f"required_parts.{i}.catalog_id",
                                   message=f"{p.catalog_id} is not in the Builder catalog."))
            continue
        if p.catalog_id in seen:
            errs.append(BriefError(path=f"required_parts.{i}.catalog_id",
                                   message=f"{p.catalog_id} is already listed at required_parts.{seen[p.catalog_id]}; "
                                           "list each catalog part once and set its qty."))
        else:
            seen[p.catalog_id] = i
        cat = c["category"]
        if p.slot is not None and not slot_fits(cat, p.slot):
            ok = sorted(s.id for s in SLOTS if cat in s.categories)
            errs.append(BriefError(path=f"required_parts.{i}.slot",
                                   message=f"Slot {p.slot!r} does not take a {cat} part like {p.catalog_id}; use "
                                           + (" or ".join(ok) if ok else "no slot") + "."))
        if p.subsystem is not None and not subsystem_fits(cat, p.subsystem):
            errs.append(BriefError(path=f"required_parts.{i}.subsystem",
                                   message=f"A {cat} part like {p.catalog_id} cannot do the {p.subsystem} job."))
        if cat == "structure" and b.container is not None:
            errs.append(BriefError(path=f"required_parts.{i}.catalog_id",
                                   message=f"{p.catalog_id} is a CubeSat frame, and this brief packs into a custom "
                                           "container instead; leave the frame out."))
        elif cat == "structure":
            made = frame_size(c)
            if b.form_factor in PACKED and not frame_fits(c, b.form_factor):
                made = made or c.get("fits") or "another size"
                errs.append(BriefError(path=f"required_parts.{i}.catalog_id",
                                       message=f"{p.catalog_id} is a frame for {made}, not for the {b.form_factor} the "
                                               "brief asks for."))
            elif b.form_factor == "choose" and made is None:
                errs.append(BriefError(path=f"required_parts.{i}.catalog_id",
                                       message=f"{p.catalog_id} is a frame for {c.get('fits') or 'another size'}, and "
                                               "V4 packs only 3U, 6U and 12U."))
    return errs + user_errors(b)


MAX_USER_STL_BYTES = 20_000_000         # 20 MB; the largest committed STL is 2.5 MB
MAX_USER_STL_TRIANGLES = 500_000        # the largest committed STL has about 51,000

# sha256 of the STL bytes -> (error class name or None, error text, loader status, status detail). The mesh check
# depends only on the bytes, so validate_brief (called on every brief edit) builds each distinct STL once.
_MESH_CHECKS: dict[str, tuple[str | None, str, str | None, str | None]] = {}


def _mesh_check(data: bytes) -> tuple[str | None, str, str | None, str | None]:
    key = sha256(data)
    if key not in _MESH_CHECKS:
        from t2s.parts.build import build_part
        try:
            rec = build_part(data, "user part", "user-part", units="mm", units_confirmed=True)
            res: tuple[str | None, str, str | None, str | None] = (None, "", rec.status, rec.status_detail)
        except Exception as exc:  # noqa: BLE001 - any loader failure is the brief's problem, said plainly
            res = (type(exc).__name__, str(exc)[:160], None, None)
        if len(_MESH_CHECKS) > 64:
            _MESH_CHECKS.clear()
        _MESH_CHECKS[key] = res
    return _MESH_CHECKS[key]


def _triangle_count(data: bytes) -> int | None:
    """Triangles in an STL without building it: a binary file's header count, else the ASCII facet count."""
    if len(data) >= 84:
        n = int.from_bytes(data[80:84], "little")
        if 84 + 50 * n == len(data):
            return n
    if data[:5].lower() == b"solid":
        return data.count(b"facet normal")
    return None


def generated_part_error(path: Path) -> str | None:
    """Why an STL inside V4's generated-parts folder may not be used (None when it may): its part.json must say the
    part passed every check, and the file must be the part.stl that record lists, byte for byte."""
    from .service.partgen import parts_dir
    root = parts_dir().resolve()
    if root not in path.parents:
        return None
    rec_path = path.parent / "part.json"
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "it is in the generated-parts folder without a readable part.json, so its checks are unknown"
    if rec.get("valid") is not True:
        failed = sorted({f.get("check", "?") for f in rec.get("failures") or []})
        return ("generate_part rejected this part" + (f" (failed {', '.join(failed)})" if failed else "")
                + "; fix the script and generate it again")
    listed = (rec.get("files") or {}).get("stl") or {}
    if path.name != "part.stl" or listed.get("sha256") != sha256(path.read_bytes()):
        return "it is not the part.stl its part.json records, so its checks do not apply to it"
    return None


def user_errors(b: Brief) -> list[BriefError]:
    """A user part's STL must exist inside the repo, be at most MAX_USER_STL_BYTES and MAX_USER_STL_TRIANGLES, load
    in V3's part loader (t2s.parts.build) with its mass properties, and, when it is in V4's generated-parts folder,
    be a part that passed generate_part's checks; its slot, when given, must be a Builder slot."""
    from t2s.builder import catalog as K
    from t2s.builder.recommend import SLOT

    from .engine.parts import user_part_ids, user_stl_path
    errs = []
    index = {id(p): i for i, p in enumerate(b.required_parts)}
    for uid, up in user_part_ids(b):
        i = index[id(up)]
        at = f"required_parts.{i}.stl_path"
        try:
            path = user_stl_path(up)
        except ValueError as exc:
            errs.append(BriefError(path=at, message=f"{exc}; stl_path names an .stl file inside the repository. "
                                                    f"{OUTSIDE_HINT}"))
            continue
        size = path.stat().st_size
        if size > MAX_USER_STL_BYTES:
            errs.append(BriefError(path=at, message=f"{up.stl_path} is {size / 1e6:.1f} MB; V4 takes user STL files "
                                                    f"up to {MAX_USER_STL_BYTES / 1e6:.0f} MB. Simplify the mesh."))
            continue
        why = generated_part_error(path)
        if why:
            errs.append(BriefError(path=at, message=f"{up.stl_path} cannot be used: {why}."))
            continue
        data = path.read_bytes()
        n = _triangle_count(data)
        if n is not None and n > MAX_USER_STL_TRIANGLES:
            errs.append(BriefError(path=at, message=f"{up.stl_path} has {n:,} triangles; V4 takes user STL meshes up "
                                                    f"to {MAX_USER_STL_TRIANGLES:,}. Simplify the mesh."))
            continue
        exc_name, exc_text, status, detail = _mesh_check(data)
        if exc_name:
            errs.append(BriefError(path=at, message=f"V3's part loader cannot read {up.stl_path} as an STL mesh "
                                                    f"({exc_name}: {exc_text})."))
            continue
        if status == "WITHHELD":
            errs.append(BriefError(path=at, message=f"{up.stl_path} is not a closed solid V3 can measure, so its "
                                                    "centre of mass cannot be checked "
                                                    f"({detail or 'mass properties withheld'})."))
        if up.slot is not None and up.slot not in SLOT:
            errs.append(BriefError(path=f"required_parts.{i}.slot",
                                   message=f"{up.slot!r} is not a Builder slot; leave it out or use one of "
                                           + ", ".join(sorted(SLOT)) + "."))
        if K.by_id(uid) is not None:
            errs.append(BriefError(path=f"required_parts.{i}.name",
                                   message=f"The name gives the id {uid}, which is a catalog id; rename the part."))
    return errs


def unsupported_reason(b: Brief) -> str | None:
    """Why V4 cannot run a valid brief yet (None when it can)."""
    from t2s.builder import catalog as K
    reasons = []
    lib = [p.library_id for p in b.required_parts if isinstance(p, LibraryPart)]
    if lib:
        reasons.append(f"Library parts ({', '.join(lib)}) are not supported in V4 yet")
    if b.form_factor not in PACKED and b.form_factor != "choose":
        reasons.append(f"V4 packs only 3U, 6U and 12U, and the brief asks for {b.form_factor}")
    from .engine.parts import role_for
    # Only packed parts need a size: external hardware (antennas, sun sensors) and the frame are never packed.
    nodims = [p.catalog_id for p in b.required_parts if isinstance(p, CatalogPart) and K.by_id(p.catalog_id)
              and K.dims_mm(K.by_id(p.catalog_id)) is None
              and role_for(K.by_id(p.catalog_id)["category"], p.slot) == "packed"]
    if nodims:
        reasons.append(f"The catalog publishes no full size for {', '.join(nodims)}, so V4 cannot draw its shape")
    return ". ".join(reasons) + "." if reasons else None


def packs_in(b: Brief) -> str:
    """Where a run packs the brief, in words (ValidateBriefOut.packs_in)."""
    if b.container is not None:
        from .engine.container import describe, job_container
        return f"the brief's custom container, {describe(job_container(b))}, not a CubeSat frame"
    if b.form_factor == "choose":
        return ("the size of the brief's frame, or else the smallest of 3U, 6U and 12U that every packed part fits "
                "(form_factor 'choose')")
    return f"a {b.form_factor} CubeSat"


def check(brief: dict[str, Any] | str) -> tuple[ValidateBriefOut, Brief | None, bytes | None, dict | None]:
    b, data, raw, errs = load(brief)
    if b is not None:
        errs = catalog_errors(b)
    sha = sha256(data) if data is not None and not errs else None
    ok = b is not None and not errs
    out = ValidateBriefOut(ok=not errs, errors=errs, brief_sha256=sha,
                           unsupported_reason=unsupported_reason(b) if ok else None,
                           packs_in=packs_in(b) if ok and b.form_factor in PACKED + ("choose",) else None)
    return out, (b if not errs else None), data, raw
