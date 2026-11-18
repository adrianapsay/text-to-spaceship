"""Write the frontend packers fixture (v4/frontend/src/test-data/packers/): get_run, compare_variants, list_packers
(the whole catalog, with the run), get_variant for every layout and get_steps for the layouts named, from one recorded
run. Run from backend/ with T2S_V4_DATA pointing at a copy of the data folder (the source is only read):

    T2S_V4_DATA=<copy> PYTHONPATH=../v4/server:..:src python ../docs/agent/evidence/packers/fixture.py \\
        <run_id> ../v4/frontend/src/test-data/packers v1-s1 v4-s1 v9-s1
"""
import json
import os
import sys
from pathlib import Path

sys.path[:0] = ["../v4/server", "..", "src"]
from t2s_v4 import service as S  # noqa: E402

rid, out_dir = sys.argv[1], Path(sys.argv[2])
steps_for = sys.argv[3:]
out_dir.mkdir(parents=True, exist_ok=True)


def w(name, obj, indent=1):
    text = json.dumps(obj, indent=indent) + "\n"
    assert os.path.expanduser("~") not in text, name
    assert '"error"' not in text[:40], (name, text[:200])
    (out_dir / name).write_text(text)
    print(name, len(text))


run = S.call("get_run", {"run_id": rid})
w("get_run.json", run)
cmp_ = S.call("compare_variants", {"run_id": rid})
w("compare.json", cmp_)
w("list_packers.json", S.call("list_packers", {"run_id": rid}))
w("variants.json", [S.call("get_variant", {"run_id": rid, "variant_id": r["variant_id"]}) for r in cmp_["rows"]], None)
w("steps.json", {v: S.call("get_steps", {"run_id": rid, "variant_id": v}) for v in steps_for}, None)
