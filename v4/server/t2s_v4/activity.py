"""The activity feed (contract t2s-activity/1): one line per service call in <V4 data>/activity.jsonl.

The browser is the window onto a design session that happens elsewhere (Claude Code over MCP, or the t2s4 CLI), so
every `service.call` made by the MCP server, the CLI or the API server appends one line here, written by whichever
process made the call. Appends hold an exclusive fcntl.flock on the file around "read the last seq, append the next
line", so seq is 1, 2, 3, ... with no gaps across processes.

    {"seq", "ts", "via": mcp|cli|browser|rest, "op", "phase": begin|end, "run_id", "variant_id", "reason", "args",
     "ok", "summary", "error", "ms"}

A call still running after BEGIN_AFTER_S writes a "begin" line first (same op, args and reason, no result), so a
watcher can say what the agent is waiting for. The browser's own read-only polling (X-T2S-Client: browser) is not
logged. `reason` is the caller's own sentence on why it made the call; it goes into the line, never into a run.

No line holds a secret, an absolute home path or the user name: paths become relative to the repo root (or
<data>/... for a data folder outside it), any other home folder <home>, and the user name <user>.
"""
from __future__ import annotations

import contextlib
import functools
import getpass
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

try:                                # POSIX
    import fcntl
except ImportError:                 # Windows (Fusion's MCP server is local, so the app runs beside it)
    fcntl = None
    import msvcrt


def _lock(fd: int) -> None:
    """Exclusive lock on the open log file, held until _unlock."""
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return
    os.lseek(fd, 0, os.SEEK_SET)    # Windows locks a byte range: byte 0 stands for the whole file
    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)


def _unlock(fd: int) -> None:
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return
    os.lseek(fd, 0, os.SEEK_SET)
    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


def _pread(fd: int, n: int, pos: int) -> bytes:
    if hasattr(os, "pread"):
        return os.pread(fd, n, pos)
    os.lseek(fd, pos, os.SEEK_SET)  # Windows has no pread; appends use O_APPEND, so moving the offset is safe
    return os.read(fd, n)

from . import paths

SCHEMA = "t2s-activity/1"
VIAS = ("mcp", "cli", "browser", "rest")
# Read-only operations the browser polls for its own screens: never logged when the browser asks.
BROWSER_QUIET = frozenset({"get_run", "get_variant", "get_steps", "compare_variants", "list_catalog", "explain_check",
                           "get_outputs", "list_packers", "recommend_packers", "get_pipeline", "check_design", "check_structure",
                           "attribute_constraints", "read_sentence", "route_harness",
                           "check_power", "check_battery", "check_thermal", "check_orbit_life", "check_radiation",
                           "what_would_work", "get_design"})
# Operations whose MCP tool (and CLI command) take the optional `reason`.
# Every operation takes the optional reason (2026-11-16: an agent gave one on list_catalog and the call was refused;
# agents give a reason on every call, and the live view shows each one).
REASON_OPS = ("validate_brief", "start_run", "generate_variants", "propose_layout", "certify_layout",
              "generate_build_log", "generate_part", "compare_variants", "explain_check", "get_run", "get_variant",
              "get_steps", "get_outputs", "list_catalog", "list_packers", "recommend_packers", "get_pipeline", "check_design", "check_structure",
              "attribute_constraints", "export_package", "read_sentence", "route_harness",
              "check_power", "check_battery", "check_thermal", "check_orbit_life", "check_radiation",
              "what_would_work", "start_design", "get_design")
REASON_DESC = ("Optional. One short sentence, in your own words, on why you are making this call; it is shown to the "
               "person watching the session in the browser. It does not change the result.")
BEGIN_AFTER_S = 1.0
MAX_STR = 600
MAX_LIST = 60
SMALL_BRIEF_CHARS = 2400
MAX_WAIT_S = 30.0

_THREAD_LOCK = threading.Lock()


def path() -> Path:
    return paths.data_dir() / "activity.jsonl"


# ============================================================================================ scrubbing
@functools.lru_cache(maxsize=1)
def _user() -> str | None:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - no user name known: nothing to scrub
        return None


_KEYS = [(re.compile(r"sk-ant-[A-Za-z0-9_\-]+"), "<redacted>"),
         (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1<redacted>"),
         (re.compile(r'((?:api[_-]?key|access[_-]?token|refresh[_-]?token|authorization|password)"?\s*[:=]\s*"?)'
                     r'[^"\\\s,}]+', re.I), r"\1<redacted>"),
         (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "<email>")]


def scrub(text: str) -> str:
    """Paths relative to the repo root, a data folder outside it as <data>, other home folders <home>, Claude Code
    project folder names <project>, the user name <user>, key-shaped strings and emails redacted."""
    repo = str(paths.REPO)
    data = str(paths.data_dir())
    text = text.replace(repo + os.sep, "").replace(repo, ".")
    if not data.startswith(repo):
        text = text.replace(data + os.sep, "<data>/").replace(data, "<data>")
    home = os.path.expanduser("~")
    if len(home) > 1:
        text = text.replace(home, "<home>")
    text = re.sub(r"(?<![\w.:/-])/(?:Users|home)/[A-Za-z0-9._\-]+", "<home>", text)
    text = re.sub(r"(\.claude/projects/|/claude-\d+/)-[A-Za-z0-9._\-]+", r"\1<project>", text)
    text = re.sub(r"-(?:Users|home)-[A-Za-z0-9._]+-[A-Za-z0-9._\-]*", "<project>", text)
    user = _user()
    if user and len(user) >= 4:
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(user)}(?![A-Za-z0-9])", "<user>", text)
    for pat, rep in _KEYS:
        text = pat.sub(rep, text)
    return text


def scrub_obj(x: Any) -> Any:
    """scrub() on every string (keys too) of a JSON-ready value."""
    if isinstance(x, str):
        return scrub(x)
    if isinstance(x, dict):
        return {scrub(str(k)): scrub_obj(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [scrub_obj(v) for v in x]
    return x


# ============================================================================================ args
def _cut(s: str, n: int = MAX_STR) -> str:
    return s if len(s) <= n else s[: n - 1] + "…"


def _small(x: Any, depth: int = 0) -> Any:
    """A readable copy: strings cut to MAX_STR characters, lists to MAX_LIST items, nesting to 6 levels."""
    if isinstance(x, str):
        return _cut(x)
    if isinstance(x, dict):
        if depth >= 6:
            return "{…}"
        return {str(k): _small(v, depth + 1) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        if depth >= 6:
            return "[…]"
        out = [_small(v, depth + 1) for v in list(x)[:MAX_LIST]]
        if len(x) > MAX_LIST:
            out.append(f"… {len(x) - MAX_LIST} more")
        return out
    if isinstance(x, float) and x != x:      # NaN is not JSON
        return None
    return x


def _brief_arg(brief: Any) -> Any:
    """The brief as the caller gave it when small (an object, or a file path), else its id, title and mission."""
    obj = brief
    if isinstance(brief, str):
        s = brief.strip()
        if not s.startswith("{"):
            return _cut(brief)                 # a file path
        try:
            obj = json.loads(s)
        except ValueError:
            return _cut(brief)
    if not isinstance(obj, dict):
        return _small(obj)
    try:
        text = json.dumps(obj)
    except (TypeError, ValueError):
        text = ""
    if text and len(text) <= SMALL_BRIEF_CHARS:
        return _small(obj)
    return {k: _small(obj[k]) for k in ("id", "title", "mission_summary", "form_factor") if k in obj}


def brief_path(brief: Any) -> str | None:
    """The brief's file path relative to the repo root, when it was given as a path (not JSON)."""
    if not isinstance(brief, str) or not brief.strip() or brief.strip().startswith("{"):
        return None
    p = Path(brief.strip()).expanduser()
    if p.is_absolute():
        try:
            return p.resolve().relative_to(paths.REPO.resolve()).as_posix()
        except (ValueError, OSError):
            return scrub(str(p))
    return p.as_posix()


def small_args(name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    out = {}
    for k, v in (args or {}).items():
        if v is None:
            continue
        out[k] = _brief_arg(v) if k == "brief" else _small(v)
    if "brief" in out and brief_path((args or {}).get("brief")):
        out["brief_path"] = _cut(brief_path(args["brief"]))
    return out


# ============================================================================================ summaries
def _n(k: int, one: str, many: str | None = None) -> str:
    return f"{k} {one if k == 1 else (many or one + 's')}"


def _where(run_id: str) -> str:
    """'a 3U frame' or 'the brief's custom container (300 x 200 x 120 mm inside)' for a run, from its record."""
    from .runs import RunDir
    run = RunDir(run_id).read_run()
    if run.form_factor == "custom":
        box = (run.envelope.container or {}) if run.envelope is not None else {}
        inner = box.get("inner_mm") if isinstance(box, dict) else getattr(box, "inner_mm", None)
        size = f" ({' x '.join(f'{v:g}' for v in inner)} mm inside)" if inner else ""
        return f"the brief's custom container{size}"
    return f"a {run.form_factor} frame"


def no_colon(text: str) -> str:
    """UI copy rule: plain sentences, never 'Label: explanation'. A colon followed by a space (as in a passed-through
    certifier sentence or error message) becomes a comma; times and URLs (no space after the colon) stay."""
    return re.sub(r"\s*:\s+", ", ", text)


def summary(name: str, args: dict, out: dict) -> str:
    """One plain sentence on what came back."""
    if "error" in out:
        return no_colon(str(out["error"].get("message") or "The call failed."))
    try:
        return no_colon(_summary(name, args, out))
    except Exception:  # noqa: BLE001 - a summary must never break the call
        return f"{name} answered."


def _summary(name: str, a: dict, o: dict) -> str:
    from .names import kind, kinds_said, layout_name, name_in_run, the
    rid = a.get("run_id")

    def lay(vid):     # 'the Search layout, try 1 of 3', as the browser names it
        return name_in_run(rid or o.get("run_id"), vid)
    if name == "validate_brief":
        if not o["ok"]:
            e = o["errors"][0]
            return f"The brief has {_n(len(o['errors']), 'error')}; the first is at {e['path']} ({e['message']})."
        if o.get("unsupported_reason"):
            return f"The brief is valid, but V4 cannot run it yet. {o['unsupported_reason']}"
        return f"The brief is valid; a run packs it into {o.get('packs_in') or 'its size'}."
    if name == "start_run":
        from .runs import RunDir
        n = len(RunDir(o["run_id"]).variant_ids()) or 6
        pk = a.get("packers")       # said only when the agent chose them; the default pair is the usual run
        return (f"Started run {o['run_id']} with {_n(n, 'layout')} packing in {_where(o['run_id'])}"
                + (f", by {kinds_said(pk)}." if pk else "."))
    if name == "generate_variants":
        pk = a.get("packers") or ["V1", "V4"]
        n = len(pk) * int(a.get("seeds") or 3)
        return f"Added {_n(n, 'layout')} to run {rid} ({kinds_said(pk)}, {a.get('form_factor')})."
    if name == "propose_layout":
        how = "checked as given" if a.get("poses") else f"packed by the {kind('V4')} packer"
        return f"{the(layout_name('proposed', None, o['variant_id']), True)} is proposed for run {rid}, to be {how}."
    if name == "certify_layout":
        vid = a.get("variant_id")
        if o["certified"]:
            return f"{lay(vid)[0].upper()}{lay(vid)[1:]} is certified; all {o['checks_total']} checks pass."
        failed = [c for c in o["checks"] if not c["passed"]]
        tail = f" {failed[0]['sentence']}" if failed and failed[0].get("sentence") else ""
        return f"{lay(vid)[0].upper()}{lay(vid)[1:]} passed {o['checks_passed']} of {o['checks_total']} checks.{tail}"
    if name == "compare_variants":
        rows = o["rows"]
        if not rows:
            return f"Run {rid} has no layouts to rank yet."
        r = rows[0]
        n_cert = sum(1 for x in rows if x["certified"])
        lead = (f"{lay(r['variant_id'])} ranks first, certified" if r["certified"] else
                f"{lay(r['variant_id'])} ranks first with {r['checks_passed']} of {r['checks_total']} checks passing")
        return f"Ranked {_n(len(rows), 'layout')} of run {rid} ({n_cert} certified); {lead}."
    if name == "explain_check":
        word = "does not apply" if o.get("applies") is False else "passes" if o["passed"] else "fails"
        return f"{o['check']} {word} on {lay(a.get('variant_id'))}. {o['sentence']}"
    if name == "get_run":
        news = _n(len(o["events"]), "new event")
        if o["status"] == "done":
            verdict = {"certified": f"certified, best {lay(o.get('best_variant_id'))}",
                       "no_certified_layout": "no certified layout"}.get(o["verdict"], o["verdict"].replace("_", " "))
            return f"Run {o['run_id']} is done ({verdict}); {news}."
        return f"Run {o['run_id']} is {o['status']}; {news}."
    if name == "get_variant":
        v = o["variant"]
        packed = sum(1 for p in o["parts"] if p.get("role") == "packed")
        return (f"{lay(v['variant_id'])[0].upper()}{lay(v['variant_id'])[1:]} places {len(v['placements'])} of {packed} packed parts "
                f"({v['verdict'].replace('_', ' ')}).")
    if name == "get_steps":
        if not o["available"]:
            return f"No recorded steps for {lay(o['variant_id'])}. {o.get('reason') or ''}".strip()
        if o.get("detail") in ("frames", "improvements"):          # a page (GetStepsViewOut)
            pg = o["page"]
            what = "placement frames" if o["detail"] == "frames" else "kept search improvements"
            return f"Recorded steps of {lay(o['variant_id'])}, {what} {pg['start']} to {pg['end']} of {pg['total']}."
        placed = len(o["steps"]) if o.get("detail") == "summary" else len(o["placement"]["frames"])
        return (f"Recorded steps of {lay(o['variant_id'])}, {_n(placed, 'placement')} and "
                f"{_n(int(o['search']['recorded']), 'search improvement')}"
                + (", in brief." if o.get("detail") == "summary" else "."))
    if name == "get_outputs":
        total = sum((r.get("line_mass_kg") or 0.0) for r in o["rows"])
        return (f"Bill of materials for {lay(o['variant_id'])}, {_n(len(o['rows']), 'line')}, {total:.3f} kg at "
                "catalog masses.")
    if name == "generate_build_log":
        return (f"Wrote the build log of run {o['run_id']} ({_n(o['variants'], 'variant')}, "
                f"{_n(o['events'], 'event')}).")
    if name == "generate_part":
        word = "is valid" if o["valid"] else "is not valid"
        return f"Generated part {o['part_id']} {word}; {o['checks_passed']} of {o['checks_total']} checks pass."
    if name == "list_packers":
        if o.get("detail") == "one" and o.get("full"):         # one packer in full
            return f"Read the {o['full']['name']} packer's benchmark evidence in full."
        runs = [p for p in o["packers"] if p["runs_in_v4"]]
        tail = f", and how each did in run {rid}" if rid else ""
        return (f"Listed {_n(len(o['packers']), 'packer')} and their benchmark evidence; {len(runs)} of them can run "
                f"here{tail}.")
    if name == "recommend_packers":
        pl = o.get("plan")
        ask = o.get("ask")
        if ask:
            return f"Suggested asking the user one question before packing. {ask['question']}"
        if not pl:
            return f"Recommended no more packing. {o.get('reason') or ''}".strip()
        return (f"Recommended {kinds_said(pl['packers'])}, {pl['seeds']} tries each at {pl['budget_evals']:,} "
                "evaluations.")
    if name == "list_catalog":
        q = a.get("query") or a.get("category")
        return f"Found {_n(o['count'], 'catalog part')}" + (f" for '{q}'." if q else ".")
    if name == "check_structure":
        lay_ = name_in_run(o.get("run_id"), o.get("variant_id"))
        if o.get("status") == "running":
            return f"The structure check of {lay_} is running ({o.get('phase', '').rstrip('.').lower()})."
        if o.get("status") != "done" or not o.get("whole_satellite"):
            return f"The structure check of {lay_} did not finish. {o.get('problem') or ''}".strip()
        w = o["whole_satellite"]
        bits = [f"First natural frequency {w['f1_hz']:.0f} Hz against at least {w['f1_guidance_hz']:g} Hz"]
        if w.get("frame"):
            bits.append(f"frame margin {w['frame']['ms_yield']:.2f}")
        if o.get("bolts"):
            bits.append(f"screws {min(b['ms'] for b in o['bolts']):.2f}")
        nb = len(o.get("brackets") or [])
        tail = f"; {_n(nb, 'bracket')} designed" if nb else ""
        return f"Checked the structure of {lay_}. " + ", ".join(bits) + tail + "."
    if name == "attribute_constraints":
        if o.get("status") == "running":
            return f"Measuring what limits run {rid}'s layouts ({round(100 * float(o.get('progress') or 0))} %)."
        if o.get("status") != "done":
            return f"The measurement of what limits run {rid} did not finish. {o.get('problem') or ''}".strip()
        return o.get("largest") or f"Measured what limits run {rid}'s layouts."
    if name == "route_harness":
        return (f"Routed {o.get('routed')} of {len(o.get('routes') or [])} cables through "
                f"{name_in_run(o.get('run_id'), o.get('variant_id'))}, {float(o.get('total_length_m') or 0):.2f} m in "
                "all.")
    if name == "export_package":
        return (f"Wrote the Fusion package of {name_in_run(o.get('run_id'), o.get('variant_id'))}, "
                f"{o.get('parts')} parts and {o.get('mounts')} mounts; nothing has been run in Fusion.")
    return f"{name} answered."


def begin_sentence(name: str, a: dict) -> str:
    from .names import name_in_run
    rid = a.get("run_id")
    return no_colon({
        "validate_brief": "Checking a brief.",
        "start_run": "Starting a run.",
        "generate_variants": f"Adding layouts to run {rid}.",
        "propose_layout": f"Proposing a layout for run {rid}.",
        "certify_layout": f"Checking {name_in_run(rid, a.get('variant_id'))} of run {rid}.",
        "get_run": f"Waiting up to {float(a.get('wait_s') or 0):g} s for news from run {rid}.",
        "generate_build_log": f"Writing the build log of run {rid}.",
        "generate_part": "Building and checking a generated part.",
        "recommend_packers": "Choosing which packers to run.",
        "check_structure": f"Checking the structure of {name_in_run(rid, a.get('variant_id'))} of run {rid}.",
        "attribute_constraints": f"Measuring what limits run {rid}'s layouts.",
        "export_package": f"Writing the Fusion package of run {rid}.",
        "route_harness": f"Routing the cables of run {rid}.",
    }.get(name, f"Running {name}."))


# ============================================================================================ the file
def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _read_tail(fd: int, size: int, need_lines: int) -> list[bytes]:
    """The last `need_lines` complete lines of the open file (fewer when it has fewer)."""
    if size <= 0 or need_lines <= 0:
        return []
    chunk, pos, buf = 16384, size, b""
    while pos > 0:
        step = min(chunk, pos)
        pos -= step
        buf = _pread(fd, step, pos) + buf
        if buf.count(b"\n") > need_lines:
            break
        chunk *= 2
    pieces = buf.split(b"\n")
    if pos > 0:                 # the first piece may be the end of a longer line
        pieces = pieces[1:]
    return [ln for ln in pieces if ln.strip()][-need_lines:]


def _parse(line: bytes) -> dict | None:
    try:
        d = json.loads(line)
    except ValueError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("seq"), int) else None


def _last_seq_fd(fd: int) -> int:
    size = os.fstat(fd).st_size
    n = 1
    while True:
        lines = _read_tail(fd, size, n)
        for ln in reversed(lines):
            d = _parse(ln)
            if d is not None:
                return d["seq"]
        if len(lines) < n:
            return 0
        n *= 4


def append(entry: dict[str, Any]) -> dict:
    """Append one line with the next seq (exclusive flock across processes) and return it."""
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with _THREAD_LOCK:
        fd = os.open(p, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            _lock(fd)
            size = os.fstat(fd).st_size
            lead = b""
            if size and _pread(fd, 1, size - 1) != b"\n":
                lead = b"\n"            # a writer died mid-line: start a fresh one
            line = scrub_obj({"seq": _last_seq_fd(fd) + 1, "ts": _ts(), **entry})
            data = json.dumps(line, ensure_ascii=False, default=str)
            os.write(fd, lead + data.encode("utf-8") + b"\n")
            return line
        finally:
            with contextlib.suppress(OSError):
                _unlock(fd)
            os.close(fd)


def last_seq() -> int:
    p = path()
    if not p.is_file():
        return 0
    fd = os.open(p, os.O_RDONLY)
    try:
        return _last_seq_fd(fd)
    finally:
        os.close(fd)


def read(since_seq: int | None = None, wait_s: float = 0.0, limit: int = 200) -> dict:
    """{items, last_seq}. With since_seq: the lines with seq > since_seq (the first `limit` of them), long-polling up
    to wait_s (at most 30 s) while there are none; last_seq is the seq of the last item returned, or the file's last
    seq when nothing is new. Without since_seq: the last `limit` lines at once."""
    limit = max(1, int(limit))
    wait_s = max(0.0, min(float(wait_s or 0.0), MAX_WAIT_S))
    deadline = time.monotonic() + wait_s
    while True:
        last = last_seq()
        if since_seq is None or last > since_seq or time.monotonic() >= deadline:
            break
        time.sleep(0.2)
    if last == 0:
        return {"items": [], "last_seq": 0}
    need = limit if since_seq is None else max(0, last - since_seq)
    if need <= 0:
        return {"items": [], "last_seq": last}
    fd = os.open(path(), os.O_RDONLY)
    try:
        lines = _read_tail(fd, os.fstat(fd).st_size, need)
    finally:
        os.close(fd)
    items = [d for d in (_parse(ln) for ln in lines) if d is not None]
    if since_seq is not None:
        items = [d for d in items if d["seq"] > since_seq][:limit]
    else:
        items = items[-limit:]
    return {"items": items, "last_seq": items[-1]["seq"] if items else last}


# ============================================================================================ logging a call
def _ids(name: str, args: dict, out: dict | None) -> tuple[str | None, str | None]:
    rid = args.get("run_id") if isinstance(args.get("run_id"), str) else None
    vid = args.get("variant_id") if isinstance(args.get("variant_id"), str) else None
    if out and "error" not in out:
        if name in ("start_run", "generate_build_log") and isinstance(out.get("run_id"), str):
            rid = out["run_id"]
        if name == "propose_layout" and isinstance(out.get("variant_id"), str):
            vid = out["variant_id"]
    if rid and ("/" in rid or os.sep in rid):     # a run folder path given to generate_build_log
        rid = Path(rid).name or rid
    return rid, vid


def _safe_append(entry: dict) -> None:
    try:
        append(entry)
    except Exception:  # noqa: BLE001 - the feed is for watching; it never breaks a call
        pass


def logged(name: str, args: dict | None, via: str | None, reason: str | None, run: Callable[[], dict]) -> dict:
    """Run `run()` (one service operation) and log it: an "end" line, and a "begin" line first when it is still
    running after BEGIN_AFTER_S. via None (an in-process caller such as a test) and the browser's read-only polling
    are not logged."""
    if via is None or (via == "browser" and name in BROWSER_QUIET):
        return run()
    args = dict(args or {})
    rid, vid = _ids(name, args, None)
    base = {"via": via if via in VIAS else "rest", "op": name, "run_id": rid, "variant_id": vid,
            "reason": _cut(reason.strip()) if isinstance(reason, str) and reason.strip() else None,
            "args": small_args(name, args)}
    gate = threading.Lock()
    state = {"done": False}

    def begin() -> None:
        with gate:
            if state["done"]:
                return
            _safe_append({**base, "phase": "begin", "ok": None, "summary": begin_sentence(name, args), "error": None,
                          "ms": None})

    timer = threading.Timer(BEGIN_AFTER_S, begin)
    timer.daemon = True
    timer.start()
    t0 = time.perf_counter()
    try:
        out = run()
    finally:
        with gate:                  # a begin line being written lands before the end line
            state["done"] = True
            timer.cancel()
    ms = int(round((time.perf_counter() - t0) * 1000))
    rid, vid = _ids(name, args, out)
    err = out.get("error") if isinstance(out, dict) else None
    _safe_append({**base, "run_id": rid, "variant_id": vid, "phase": "end", "ok": err is None,
                  "summary": summary(name, args, out),
                  "error": {"code": err.get("code"), "message": _cut(str(err.get("message")))} if err else None,
                  "ms": ms})
    return out
