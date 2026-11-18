"""Pack time with and without step recording, same jobs, same process, alternating (inline, one thread)."""
import json, os, statistics, sys, time
sys.path[:0] = ["../v4/server", "..", "src"]
os.environ["T2S_V4_WORKERS"] = "0"
from t2s_v4 import service as S
from t2s_v4.engine import pool, worker
brief = sys.argv[1]
reps = int(sys.argv[2]) if len(sys.argv) > 2 else 5
jobs = []
real = pool.submit
def keep(j):
    jobs.append(j); return real(j)
pool.submit = keep
out = S.call("start_run", {"brief": brief, "budget_evals": 2000})
pool.submit = real
res = {}
for j in jobs:
    if j["variant_id"] not in ("v4-s1", "v1-s1"):
        continue
    worker.run_job(dict(j))            # warm-up (setup cached, numba compiled)
    on, off, rec = [], [], []
    for _ in range(reps):
        a = worker.run_job(dict(j, record_steps=False)); off.append(a["pack_s"])
        b = worker.run_job(dict(j, record_steps=True)); on.append(b["pack_s"]); rec.append(b["steps"]["record_s"])
        assert a["geometry"]["poses"] == b["geometry"]["poses"]
    res[j["variant_id"]] = {"reps": reps, "pack_s_off": off, "pack_s_on": on, "median_off": statistics.median(off),
                            "median_on": statistics.median(on), "record_s_median": statistics.median(rec),
                            "overhead_pct": 100 * (statistics.median(on) / statistics.median(off) - 1),
                            "recorded": b["steps"]["recorded"], "evals": b["evals_used"]}
print(json.dumps({"brief": brief, "run_id": out["run_id"], "budget_evals": 2000, "results": res}, indent=1))
