"""CPU time (process_time) of the same pack with and without recording, alternating, plus the per-call cost of the
recording _observe on a fixed candidate."""
import json, os, statistics, sys, time
sys.path[:0] = ["../v4/server", "..", "src"]
os.environ["T2S_V4_WORKERS"] = "0"
from t2s_v4 import service as S
from t2s_v4.engine import pool, worker, steps
brief, reps = sys.argv[1], int(sys.argv[2])
jobs = []
real = pool.submit
pool.submit = lambda j: (jobs.append(j), real(j))[1]
out = S.call("start_run", {"brief": brief, "budget_evals": 2000})
pool.submit = real
res = {}
for j in jobs:
    if j["variant_id"] not in ("v4-s1", "v1-s1"):
        continue
    worker.run_job(dict(j))
    on, off = [], []
    for _ in range(reps):
        t = time.process_time(); worker.run_job(dict(j, record_steps=False)); off.append(time.process_time() - t)
        t = time.process_time(); b = worker.run_job(dict(j, record_steps=True)); on.append(time.process_time() - t)
    res[j["variant_id"]] = {"reps": reps, "cpu_s_off_median": round(statistics.median(off), 4),
                            "cpu_s_on_median": round(statistics.median(on), 4),
                            "cpu_s_off_min": round(min(off), 4), "cpu_s_on_min": round(min(on), 4),
                            "overhead_pct_median": round(100 * (statistics.median(on) / statistics.median(off) - 1), 2),
                            "overhead_pct_min": round(100 * (min(on) / min(off) - 1), 2),
                            "recorded": b["steps"]["recorded"], "record_s": b["steps"]["record_s"]}
# per-call cost of the wrapper (no improvement: best unchanged), on a real candidate
from t2s.bench import variants as V
from t2s.optimise.brkga import Candidate
import numpy as np
c = Candidate(np.zeros(3), [], {"L": 1.0}, 1.0, g=1.0)
best = Candidate(np.zeros(3), [], {"L": 0.5}, 0.0, g=0.5)
def per_call(cls, n=200000):
    k = cls.__new__(cls); k.best = best; k.used = 0.0; k.next_mark = 1e18; k.front = []; k.first_valid = None
    t = time.perf_counter()
    for _ in range(n):
        k._observe(c)
    return (time.perf_counter() - t) / n
with steps.recording():
    rec_cls = V.Counter
    pc_on = per_call(rec_cls)
pc_off = per_call(V.Counter)
res["observe_call_us"] = {"plain": round(pc_off * 1e6, 3), "recording": round(pc_on * 1e6, 3)}
print(json.dumps({"brief": brief, "budget_evals": 2000, "results": res}, indent=1))
