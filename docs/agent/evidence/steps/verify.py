"""For every variant of the given runs: get_steps against get_variant (last frame == placements, order, counts)."""
import json, sys
sys.path[:0] = ["../v4/server", "..", "src"]
from t2s_v4 import service as S
rows = []
for rid in sys.argv[1:]:
    run = S.call("get_run", {"run_id": rid})
    for r in S.call("compare_variants", {"run_id": rid})["rows"]:
        vid = r["variant_id"]
        st = S.call("get_steps", {"run_id": rid, "variant_id": vid})
        v = S.call("get_variant", {"run_id": rid, "variant_id": vid})["variant"]
        fin = {p["part_id"]: p for p in v["placements"]}
        se = st["search"]
        last = se["improvements"][-1] if se["improvements"] else None
        rows.append({"run_id": rid, "variant_id": vid, "certified": v["certified"],
                     "checks": f"{v['checks_passed']} of {v['checks_total']}", "available": st["available"],
                     "recorded": se["recorded"], "kept": se["kept"], "dropped": se["dropped"],
                     "evals_total": se["evals_total"], "evals_used": v["evals_used"], "pack_s": v["pack_s"],
                     "is_decoder_order": st["placement"]["is_decoder_order"],
                     "order_equals_placements": st["placement"]["order"] == [p["part_id"] for p in v["placements"]],
                     "last_frame_equals_final": bool(last) and last["poses"] == fin})
print(json.dumps(rows, indent=1))
assert all(r["last_frame_equals_final"] and r["order_equals_placements"] for r in rows)
