"""read_sentence: V6's sentence reader and part picker as a V4 operation (see v6/README.md).

V6 lives in v6/server and is imported here, the same way V4 imports V3's engine. The work is V6's own code:
t2s_v6.prompt reads the sentence, t2s_v6.library adds the parts library to the catalog, t2s_v6.design picks and swaps.
"""
from __future__ import annotations

import sys

from .. import contract as C
from ..paths import REPO
from .errors import ServiceError

DISCLAIMER = ("A conceptual design from published part data and simplified physics, not flight-qualified. The sentence "
              "is read by fixed patterns, so a requirement said in words the reader does not know is not used.")


def read_sentence(inp: C.ReadSentenceIn) -> C.ReadSentenceOut:
    v6_server = str(REPO / "v6" / "server")
    if v6_server not in sys.path:
        sys.path.insert(0, v6_server)
    from t2s_v6 import design, library, prompt
    library.install()
    if design.prompt_has_box(inp.sentence):
        raise ServiceError("not_applicable", "The sentence gives a box to pack parts into, not a CubeSat. Run it with "
                                             "python -m t2s_v6.design, which packs the box as well.")
    size_u = inp.size_u
    if size_u is not None and size_u == int(size_u):
        size_u = int(size_u)
    design_record, found, analysis, fix_log = design.fix_loop_with_size(inp.sentence, size_u, {})
    rows = design.part_rows(analysis)
    parts = [C.SentencePart(slot=row["slot"], catalog_id=row["id"], name=row["name"].strip(), qty=row["qty"], why=row.get("why"))
             for row in rows if not row.get("missing")]
    missing = [row["slot_label"] for row in rows if row.get("missing")]
    failing = [check["title"] + ": " + check["detail"] for check in analysis.get("checks") or [] if check["status"] == "incompatible"]
    without_data = sum(1 for check in analysis.get("checks") or [] if check["status"] == "unknown")
    launch = prompt.launch_of(inp.sentence)
    brief = None
    if analysis["size_u"] in design.FORM_FACTOR:
        brief = design.brief_from_picks(design.slug_of(inp.sentence), inp.sentence, analysis, {})
    return C.ReadSentenceOut(sentence=inp.sentence, size="%gU" % analysis["size_u"], launch=launch["environment"], launch_why=launch["why"],
                             found=found["found"], not_used=found["not_used"], parts=parts, missing=missing, changes=fix_log,
                             failing_checks=failing, checks_without_data=without_data, brief=brief, disclaimer=DISCLAIMER)
