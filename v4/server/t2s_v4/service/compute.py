"""The one background process for V3's long checks (check_structure, attribute_constraints): a single spawned
worker, so two heavy jobs never run side by side on the person's computer; a second request waits its turn."""
from __future__ import annotations

import multiprocessing as mp
import threading
from concurrent.futures import Future, ProcessPoolExecutor

_POOL: ProcessPoolExecutor | None = None
_RUNNING: dict[tuple, Future] = {}
_LOCK = threading.Lock()


def submit(key: tuple, fn, spec: dict) -> bool:
    """Queue fn(spec) unless the same key is already queued or running. True when queued now."""
    global _POOL
    with _LOCK:
        f = _RUNNING.get(key)
        if f is not None and not f.done():
            return False
        if _POOL is None:
            _POOL = ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn"))
        _RUNNING[key] = _POOL.submit(fn, spec)
        return True


def busy(key: tuple) -> bool:
    with _LOCK:
        f = _RUNNING.get(key)
    return f is not None and not f.done()


def shutdown() -> None:
    global _POOL
    with _LOCK:
        p, _POOL = _POOL, None
    if p is not None:
        p.shutdown(wait=False, cancel_futures=True)
