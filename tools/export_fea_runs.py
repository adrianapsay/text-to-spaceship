"""Export the FEA run log (backend/src/t2s/fea/runlog.py) to one flat table: Parquet when a Parquet engine (pyarrow or
fastparquet) is installed in the environment running this script, else CSV.

One row per solve. Columns are the record's dotted field paths (docs/fea-run-log.md): nested objects are flattened
("inputs.material.E_mpa"), 3-vectors in mm / N / N·mm / mm/s² become .x/.y/.z columns ("inputs.geometry.bbox_size_mm.x"), and any other list
(load cases, per-case results, frequencies, notes, settings) is kept as a JSON string. Malformed lines are skipped and
counted. Nothing is installed: run it with the backend environment, e.g.

    . tools/env.sh && cd backend && uv run --frozen python ../tools/export_fea_runs.py [--dir D] [--out F]

Options: --dir (default $T2S_FEA_LOG_DIR, else <repo>/fea_runs), --out (default <dir>/export/fea_runs.<ext>),
--format auto|parquet|csv, --ok-only (successful solves only).
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST = ["run_id", "started_at", "status", "solver.key", "solver.label", "wall_seconds",
         "inputs.geometry.mesh_sha256", "inputs.geometry.label"]
VECTOR_SUFFIXES = ("_mm", "_n", "_nmm", "_mm_s2")      # 3-vectors (x, y, z) by their unit suffix


def default_dir() -> Path:
    return Path(os.environ.get("T2S_FEA_LOG_DIR") or ROOT / "fea_runs").expanduser()


def read(directory: Path) -> tuple[list[dict], int]:
    records, bad = [], 0
    for path in sorted(directory.glob("fea_runs_*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if isinstance(rec, dict):
                records.append(rec)
            else:
                bad += 1
    return records, bad


def flatten(obj, prefix: str = "", out: dict | None = None) -> dict:
    out = {} if out is None else out
    if isinstance(obj, dict):
        if not obj and prefix:
            out[prefix] = "{}"
        for k, v in obj.items():
            flatten(v, f"{prefix}.{k}" if prefix else str(k), out)
    elif isinstance(obj, list):
        if (prefix.endswith(VECTOR_SUFFIXES) and len(obj) == 3
                and all(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)) for v in obj)):
            for axis, v in zip("xyz", obj):
                out[f"{prefix}.{axis}"] = v
        else:
            out[prefix] = json.dumps(obj, separators=(",", ":"))
    else:
        out[prefix] = obj
    return out


def columns(rows: list[dict]) -> list[str]:
    seen = {k for r in rows for k in r}
    return [c for c in FIRST if c in seen] + sorted(seen - set(FIRST))


def parquet_engine() -> str | None:
    if importlib.util.find_spec("pandas") is None:
        return None
    for engine in ("pyarrow", "fastparquet"):
        if importlib.util.find_spec(engine) is not None:
            return engine
    return None


def write(rows: list[dict], cols: list[str], out: Path, fmt: str) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "parquet":
        import pandas as pd
        pd.DataFrame(rows, columns=cols).to_parquet(out, engine=parquet_engine(), index=False)
        return out
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, default=None, help="log directory (default $T2S_FEA_LOG_DIR or <repo>/fea_runs)")
    ap.add_argument("--out", type=Path, default=None, help="output file (default <dir>/export/fea_runs.<ext>)")
    ap.add_argument("--format", choices=("auto", "parquet", "csv"), default="auto")
    ap.add_argument("--ok-only", action="store_true", help="only successful solves")
    a = ap.parse_args(argv)
    directory = a.dir or default_dir()
    if not directory.is_dir():
        print(f"no FEA run log at {directory}", file=sys.stderr)
        return 1
    fmt = a.format
    if fmt == "auto":
        fmt = "parquet" if parquet_engine() else "csv"
    elif fmt == "parquet" and not parquet_engine():
        print("Parquet needs pandas plus pyarrow or fastparquet, which are not installed; use --format csv",
              file=sys.stderr)
        return 2
    records, bad = read(directory)
    if a.ok_only:
        records = [r for r in records if r.get("status") == "ok"]
    rows = [flatten(r) for r in records]
    out = a.out or directory / "export" / f"fea_runs.{fmt}"
    write(rows, columns(rows), out, fmt)
    print(f"{len(rows)} run(s) -> {out} ({fmt}); {bad} malformed line(s) skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
