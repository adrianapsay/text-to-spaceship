"""Phase 6 sample: real bracket checks through the app's evaluate() path, logged by t2s.fea.runlog."""
import time
from t2s.fea import runlog
from t2s.gd.domain import box_part_domain
from t2s.gd.entrants import baseline_shell as bs
from t2s.gd.evaluate import evaluate

dom = box_part_domain(h=2.0)
for name, gen in (("baseline_shell", bs.generate), ("machined_block", bs.machined_block)):
    t = time.time()
    with runlog.context(source="phase6 sample: gd.evaluate on box_part_domain(h=2.0)", design=dom.name,
                        generator=name, voxel_h_mm=dom.h):
        ev = evaluate(dom, gen(dom))
    print(name, "ok" if ev.ok else ev.reason, f"mass {ev.mass_g:.1f} g, ms_yield {ev.ms_yield}, {time.time()-t:.1f} s")
print("log dir", runlog.log_dir())
