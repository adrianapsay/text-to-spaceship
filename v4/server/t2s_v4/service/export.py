"""export_package: the Fusion export package of a packed layout (t2s_v4/export.py), written under
<data>/exports/<run>/, never inside the run folder."""
from __future__ import annotations

from .. import contract as C
from .. import export, paths, verifiers
from . import core
from .errors import ServiceError
from .structure import _name, read as read_structure


def export_dir(run_id: str):
    return paths.data_dir() / "exports" / run_id


def package_path(run_id: str, vid: str):
    return export_dir(run_id) / f"{vid}-fusion.zip"


def export_package(inp: C.ExportPackageIn) -> C.ExportPackageOut:
    rd = core._rd(inp.run_id)
    run = rd.read_run()
    vid = inp.variant_id or run.best_variant_id
    if not vid:
        raise ServiceError("not_ready", f"Run {rd.run_id} has no packed layout yet; wait for it (get_run).")
    v = core._variant(rd, vid)
    if v.status != "done":
        raise ServiceError("not_ready", f"Layout {vid} is {v.status}; the package needs a packed layout.")
    structure = None
    for env in C.LaunchEnvironment.__args__:
        structure = read_structure(rd, vid, env)
        if structure is not None and structure.get("status") == "done":
            break
        structure = None
    name = _name(rd.run_id, vid)
    data, info = export.build(rd.root, vid, name, structure)
    out = package_path(rd.run_id, vid)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(out)
    return C.ExportPackageOut(run_id=rd.run_id, variant_id=vid, layout_name=name, path=str(out), bytes=len(data),
                              status=export.STATUS, checked_by=verifiers.verifier("fusion"), **info)
