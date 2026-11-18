"""Process pools, one per form factor, each worker pinned to its size in the initializer (spec section 4).

T2S_V4_WORKERS sets the pool size (default: up to 6, one fewer than the CPUs). T2S_V4_WORKERS=0 runs jobs inline in
the calling thread (tests); the wall-time guard then relies on SIGALRM only in the main thread.
"""
from __future__ import annotations

import atexit
import multiprocessing as mp
import os
import threading
from concurrent.futures import Future, ProcessPoolExecutor

from . import worker

_POOLS: dict[str, ProcessPoolExecutor] = {}
_LOCK = threading.Lock()


def workers() -> int:
    env = os.environ.get("T2S_V4_WORKERS")
    if env is not None and env.strip() != "":
        return max(0, int(env))
    return max(1, min(6, (os.cpu_count() or 2) - 1))


def _pool(form_factor: str) -> ProcessPoolExecutor:
    with _LOCK:
        p = _POOLS.get(form_factor)
        if p is None:
            p = ProcessPoolExecutor(max_workers=workers(), mp_context=mp.get_context("spawn"),
                                    initializer=worker.init, initargs=(form_factor,))
            _POOLS[form_factor] = p
        return p


def submit(job: dict) -> Future:
    if workers() == 0:
        f: Future = Future()
        try:
            f.set_result(worker.run_job(job))
        except BaseException as exc:  # noqa: BLE001
            f.set_exception(exc)
        return f
    return _pool(job["form_factor"]).submit(worker.run_job, job)


def shutdown(kill: bool = False) -> None:
    with _LOCK:
        pools = list(_POOLS.values())
        _POOLS.clear()
    for p in pools:
        if kill:
            for proc in list(getattr(p, "_processes", {}).values()):
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        p.shutdown(wait=not kill, cancel_futures=True)


atexit.register(shutdown, True)
