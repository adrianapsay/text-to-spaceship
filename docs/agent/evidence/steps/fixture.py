"""Write the frontend steps fixture: get_run, compare_variants, get_variant and get_steps answers of one recorded run."""
import json, os, sys
from pathlib import Path
sys.path[:0] = ["../v4/server", "..", "src"]
from t2s_v4 import service as S
rid, out_dir = sys.argv[1], Path(sys.argv[2])
vids = sys.argv[3:]
out_dir.mkdir(parents=True, exist_ok=True)
def w(name, obj):
    text = json.dumps(obj, indent=1) + "\n"
    assert os.path.expanduser("~") not in text, name
    (out_dir / name).write_text(text)
    print(name, len(text))
w("get_run.json", S.call("get_run", {"run_id": rid}))
w("compare.json", S.call("compare_variants", {"run_id": rid}))
for v in vids:
    w(f"get_variant.{v}.json", S.call("get_variant", {"run_id": rid, "variant_id": v}))
    w(f"get_steps.{v}.json", S.call("get_steps", {"run_id": rid, "variant_id": v}))
