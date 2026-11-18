"""Records how a V4 data folder changes over time, so a run can be replayed later exactly as it was written.

    python3 v4/e2e/capture_timeline.py <data-folder> <out-folder> [--every 0.2]

Polls the folder (stat only; a file is read only when its size or mtime changed) until <out-folder>/stop exists
or the process is stopped. Writes <out-folder>/timeline.jsonl, one line per change:
  {"t": <seconds since the first scan>, "wall": "<UTC ISO time>", "path": "<path inside the data folder>",
   "op": "write" | "append", "blob": "blobs/<n>"}
"append" means the file grew and the blob holds only the new bytes (activity.jsonl, events.jsonl,
steps.live.jsonl); "write" means the blob is the whole file. Temporary files (*.tmp) are skipped. Light by design:
it runs beside a real packing run without adding load (a few hundred stat calls a second at most).
The replay side is v4/frontend/e2e/demo-live-minute.mjs.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("out")
    ap.add_argument("--every", type=float, default=0.2)
    a = ap.parse_args()
    data, out = Path(a.data).resolve(), Path(a.out).resolve()
    (out / "blobs").mkdir(parents=True, exist_ok=True)
    index = open(out / "timeline.jsonl", "a", encoding="utf-8")
    seen: dict[str, tuple[int, int]] = {}
    held: dict[str, bytes] = {}
    n = 0
    t0 = time.monotonic()
    stop = {"now": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))

    def scan() -> None:
        nonlocal n
        for root, dirs, files in os.walk(data):
            dirs.sort()
            for name in sorted(files):
                if name.endswith(".tmp") or ".tmp" in name or name.startswith("."):
                    continue
                p = Path(root) / name
                rel = p.relative_to(data).as_posix()
                try:
                    st = p.stat()
                except FileNotFoundError:
                    continue
                key = (st.st_size, st.st_mtime_ns)
                if seen.get(rel) == key:
                    continue
                try:
                    body = p.read_bytes()
                except FileNotFoundError:
                    continue
                old = held.get(rel)
                if old is not None and len(body) >= len(old) and body.startswith(old):
                    op, part = "append", body[len(old):]
                    if not part:
                        seen[rel] = key
                        continue
                else:
                    op, part = "write", body
                n += 1
                blob = f"blobs/{n:06d}"
                (out / blob).write_bytes(part)
                index.write(json.dumps({"t": round(time.monotonic() - t0, 3),
                                        "wall": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                                        "path": rel, "op": op, "blob": blob}) + "\n")
                index.flush()
                seen[rel] = key
                held[rel] = body

    while not stop["now"] and not (out / "stop").exists():
        scan()
        time.sleep(a.every)
    scan()
    index.close()
    print(f"captured {n} changes", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
