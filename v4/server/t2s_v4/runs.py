"""Run storage, files only (spec section 3): v4/data/runs/<run_id>/

    brief.json             the brief's bytes (brief_sha256 hashes these)
    run.json               the run record (t2s-run/1), rewritten atomically as the run advances
    events.jsonl           append-only; seq 1, 2, 3 ... with no gaps; a correction is a new event with supersedes
    parts/<part_id>.stl    the mesh each packed part was packed and certified with
    variants/<variant_id>/ variant.json, parts.json, geometry.json (the certifier's report), certificate.json and
                           proof.md (only when the one gate certified the variant) or failure_report.md, bom.json

One process writes a run; any process may read it. Appends hold a per-run lock.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import contract as C
from . import paths

_LOCKS: dict[str, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def new_run_id() -> str:
    return f"run-{now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class RunDir:
    def __init__(self, run_id: str, root: Path | None = None):
        if not run_id or "/" in run_id or "\\" in run_id or run_id.startswith("."):
            raise ValueError(f"bad run id {run_id!r}")
        self.run_id = run_id
        self.root = (root or paths.runs_dir()) / run_id
        with _LOCKS_GUARD:
            self.lock = _LOCKS.setdefault(str(self.root), threading.RLock())

    # ------------------------------------------------------------------------------------------- paths
    @property
    def run_json(self) -> Path:
        return self.root / "run.json"

    @property
    def events_path(self) -> Path:
        return self.root / "events.jsonl"

    def variant_dir(self, variant_id: str) -> Path:
        if not variant_id or "/" in variant_id or "\\" in variant_id or variant_id.startswith("."):
            raise ValueError(f"bad variant id {variant_id!r}")
        return self.root / "variants" / variant_id

    def exists(self) -> bool:
        return self.run_json.is_file()

    # ------------------------------------------------------------------------------------------- run record
    def write_run(self, run: C.RunRecord) -> None:
        with self.lock:
            atomic_write(self.run_json, run.model_dump_json(indent=1) + "\n")

    def read_run(self) -> C.RunRecord:
        return C.RunRecord.model_validate_json(self.run_json.read_text(encoding="utf-8"))

    def update_run(self, **changes: Any) -> C.RunRecord:
        with self.lock:
            run = self.read_run()
            run = C.RunRecord.model_validate({**run.model_dump(mode="json"), **changes})
            self.write_run(run)
            return run

    # ------------------------------------------------------------------------------------------- events
    def append(self, kind: str, actor: C.Actor, data: Any, variant_id: str | None = None, wall_s: float = 0.0,
               evidence: list[C.Evidence] | None = None, brief_rev: int = 1, stage: str | None = None,
               supersedes: int | None = None) -> C.Event:
        """Append one event. summary comes from contract.event_summary; seq is the next number."""
        data = data.model_dump(mode="json") if hasattr(data, "model_dump") else dict(data)
        stage = stage or C.KIND_STAGE[kind]
        with self.lock:
            seq = self.last_seq() + 1
            ev = C.Event(seq=seq, ts=now(), run_id=self.run_id, brief_rev=brief_rev, stage=stage, kind=kind,
                         actor=actor, variant_id=variant_id, summary=C.event_summary(kind, data, variant_id),
                         data=data, evidence=evidence or [], wall_s=round(max(wall_s, 0.0), 3),
                         supersedes=supersedes)
            self.events_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.events_path, "a", encoding="utf-8") as fh:
                fh.write(ev.model_dump_json() + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            return ev

    def last_seq(self) -> int:
        """Events on disk (counted each time: another RunDir or process may have appended)."""
        if not self.events_path.is_file():
            return 0
        with open(self.events_path, encoding="utf-8") as fh:
            return sum(1 for line in fh if line.strip())

    def events(self, since_seq: int | None = None) -> list[C.Event]:
        if not self.events_path.is_file():
            return []
        out = []
        with open(self.events_path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    ev = C.Event.model_validate_json(line)
                    if since_seq is None or ev.seq > since_seq:
                        out.append(ev)
        return out

    # ------------------------------------------------------------------------------------------- variants
    def write_variant(self, v: C.VariantRecord) -> None:
        atomic_write(self.variant_dir(v.variant_id) / "variant.json", v.model_dump_json(indent=1) + "\n")

    def read_variant(self, variant_id: str) -> C.VariantRecord:
        return C.VariantRecord.model_validate_json(
            (self.variant_dir(variant_id) / "variant.json").read_text(encoding="utf-8"))

    def variant_ids(self) -> list[str]:
        d = self.root / "variants"
        if not d.is_dir():
            return []
        return sorted(p.name for p in d.iterdir() if (p / "variant.json").is_file())

    def write_json(self, rel: str, obj: Any) -> Path:
        p = self.root / rel
        atomic_write(p, json.dumps(obj, indent=1) + "\n")
        return p

    def read_json(self, rel: str) -> Any:
        return json.loads((self.root / rel).read_text(encoding="utf-8"))
