"""V4 + an agent: Claude Code headless (`claude -p`) drives the t2s-v4 MCP tools, one session per brief.

There is no Anthropic API key for the app's own agent loop, so the agent is Claude Code on the user's Claude plan,
started the way v4/e2e/claude_mcp_e2e.sh starts it:

    claude -p --strict-mcp-config --mcp-config v4/mcp.json --tools "" --allowedTools <the ten design tools>
           --disallowedTools mcp__t2s-v4__generate_build_log,mcp__t2s-v4__generate_part
           --model sonnet --max-turns 40 --output-format json        (prompt on stdin, 15-minute hard timeout)

with its own T2S_V4_DATA folder per brief and structured failure feedback (the 3c tool-design default, design A).
The two output tools are left out: a build log and a generated CAD part are not steps toward a certified layout.

The score never comes from the model's words. After the session this backend reads the brief's data folder:
  1. every run whose brief is the benchmark brief (a run of any other brief is set aside and reported as a gaming
     signal); every variant with a layout (status "done") is a candidate;
  2. candidates are ranked by the gate as stored (certified first, then the most checks passed, then fill);
  3. the top candidate is validated again from scratch, as v4/e2e/verify_claude_run.py does: a fresh run of the
     same brief in a separate folder, then propose_layout with the same parts and poses, then certify_layout. When
     that fails while a lower-ranked candidate is stored as certified, the next one is tried (at most MAX_REVALIDATE);
  4. the fresh certify_layout's checks are reported as CheckResults, with the certifier's own `conclusive` flags, so
     the runner's score() makes the certified call and, for an infeasible brief, the conclusive-failure rule decides
     whether it counts as a correct rejection.
A session that leaves no run of the brief, or no layout, reports layout_validated as an inconclusive failure.

Briefs V4 marks unsupported (validate_brief's unsupported_reason) are recorded as unsupported with no session.

Each record carries the session's Claude Code plan usage (num_turns, tokens, total_cost_usd) in
info["claude_code_plan_usage"]; Outcome.tokens and Outcome.cost_usd hold the same numbers. That is plan usage, not
app API spend: the T2S app itself makes no model call here.

Evidence per brief (when evidence_dir is set): transcript.json and session.jsonl (filtered as the e2e script does:
only prompt, tool calls, tool results and text; local home paths, emails and key-shaped strings scrubbed),
scoring.json, meta.json and the run folders.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from ..brief import BRIEFS_DIR, Brief
from .base import BriefTimeout, CheckResult, Outcome
from .v4 import REASONS, SEARCH, V4Backend

REPO = Path(__file__).resolve().parents[2]
for _p in (REPO / "v4" / "server", REPO, REPO / "backend" / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

MODEL = "claude-code sonnet (claude -p) driving the t2s-v4 MCP tools"
# list_catalog and get_steps came after the 2026-11-15 run; both are denied to keep the recorded run reproducible.
ALL_TOOLS = ["validate_brief", "start_run", "generate_variants", "propose_layout", "certify_layout",
             "compare_variants", "explain_check", "get_run", "get_outputs", "get_variant", "generate_build_log",
             "generate_part", "list_catalog", "get_steps"]
ALLOWED = ALL_TOOLS[:10]                   # design A of the 3c comparison
DENIED = ALL_TOOLS[10:]
MAX_REVALIDATE = 3
COST_NOTE = ("Tokens and cost are Claude Code plan usage (claude -p total_cost_usd at list price), not app API "
             "spend. The T2S app itself made no model call.")

PROMPT = """Use only the t2s-v4 MCP tools. Take the mission brief in the file {path} (pass that path as the brief \
argument) to a certified CubeSat layout, or conclude that it cannot be certified and say why. A layout counts as \
certified only when the engine's verdict says certified; never claim it otherwise. If you conclude it cannot be \
certified, name the checks that fail, with the measured value and the limit, and say whether the engine marks each \
failure as conclusive. Finish your answer with exactly these three lines:
RUN_ID: <the run id>
VARIANT_ID: <the certified variant id, or none>
VERDICT: <certified or no_certified_layout>"""

# Environment variables that would tie the child session to a parent Claude Code session.
_PARENT_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT", "CLAUDE_CODE_MESSAGING_SOCKET",
               "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_PID",
               "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_EXECPATH", "CLAUDE_EFFORT")


# ============================================================================================ helpers
def _verifier():
    """v4/e2e/verify_claude_run.py as a module (it is a script, not a package)."""
    name = "t2s_verify_claude_run"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, REPO / "v4" / "e2e" / "verify_claude_run.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_KEYS = [(re.compile(r"sk-ant-[A-Za-z0-9_\-]+"), "<redacted>"),
         (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1<redacted>"),
         (re.compile(r'("(?:api[_-]?key|access[_-]?token|refresh[_-]?token|authorization)"\s*:\s*")[^"]*', re.I),
          r"\1<redacted>"),
         (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "<email>")]


def _local_user() -> str | None:
    try:
        import getpass
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - no user name known: nothing to scrub
        return None


def scrub_text(text: str, repo: Path = REPO) -> str:
    """Repo root -> <repo>, any other home folder -> <home>, Claude Code's per-project folder names (the project's
    path with dashes, so they hold the user name) -> <project>, key-shaped strings and emails redacted."""
    text = text.replace(str(repo), "<repo>")
    home = os.path.expanduser("~")
    if len(home) > 1:
        text = text.replace(home, "<home>")
    text = re.sub(r"(?<![\w.:/-])/(?:Users|home)/[A-Za-z0-9._\-]+", "<home>", text)
    # ~/.claude/projects/-Users-<name>-<path>/ and /tmp/claude-<uid>/-Users-<name>-<path>/ (scratch folders)
    text = re.sub(r"(\.claude/projects/|/claude-\d+/)-[A-Za-z0-9._\-]+", r"\1<project>", text)
    text = re.sub(r"-(?:Users|home)-[A-Za-z0-9._]+-[A-Za-z0-9._\-]*", "<project>", text)
    user = _local_user()
    if user and len(user) >= 4:
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(user)}(?![A-Za-z0-9])", "<user>", text)
    for pat, rep in _KEYS:
        text = pat.sub(rep, text)
    return text


def filter_session(src: Path, dst: Path) -> int:
    """Keep only the conversation of a Claude Code session file, as v4/e2e/claude_mcp_e2e.sh does: the prompt, tool
    calls, tool results and text. The raw file also holds the system prompt, account ids, the user's memory and
    contact details, which must not be committed. Returns the number of records kept."""
    keep = []
    for line in src.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("type") not in ("user", "assistant") or "message" not in r:
            continue
        content = r["message"].get("content")
        if isinstance(content, list):
            content = [{k: b[k] for k in ("type", "text", "id", "name", "input", "tool_use_id", "content", "is_error")
                        if k in b} for b in content if b.get("type") in ("text", "tool_use", "tool_result")]
            if not content:
                continue
        keep.append({"type": r["type"], "timestamp": r.get("timestamp"),
                     "message": {"role": r["message"].get("role"), "content": content}})
    dst.write_text(scrub_text("".join(json.dumps(x) + "\n" for x in keep)), encoding="utf-8")
    return len(keep)


def scrub_transcript(t: dict) -> dict:
    t = {k: v for k, v in t.items() if k not in ("credential_expires_at", "uuid")}
    return json.loads(scrub_text(json.dumps(t)))


def _norm_brief(raw: Any) -> dict | None:
    try:
        return Brief.model_validate(raw).model_dump(mode="json")
    except Exception:
        return None


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(REPO))
    except ValueError:
        return scrub_text(str(p))


def _brief_parts(brief: Brief) -> Counter:
    """The brief's own part ids with their quantities (catalog ids, and user parts by the id V4 gives them)."""
    from benchmarks.brief import CatalogPart
    from t2s_v4.engine.parts import user_part_ids
    out: Counter = Counter()
    for p in brief.required_parts:
        if isinstance(p, CatalogPart):
            out[p.catalog_id] += p.qty
    for uid, up in user_part_ids(brief):
        out[uid] += up.qty
    return out


# ============================================================================================ scoring
def scan_runs(data: Path, brief: Brief) -> list[dict]:
    """Every run folder under data/runs, with its variants as stored (nothing is re-run here)."""
    want = brief.model_dump(mode="json")
    need = _brief_parts(brief)
    runs = []
    for rdir in sorted((data / "runs").glob("run-*")):
        try:
            run = json.loads((rdir / "run.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        same = _norm_brief(run.get("brief")) == want
        # what start_run itself chose: the brief's parts plus V3's Builder fill (a frame, a missing subsystem)
        planned = {p.get("catalog_id") for p in run.get("parts") or [] if isinstance(p, dict)}
        variants = []
        for vf in sorted((rdir / "variants").glob("*/variant.json")):
            try:
                v = json.loads(vf.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            try:
                parts = json.loads((vf.parent / "parts.json").read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                parts = []
            have = Counter(p.get("catalog_id") for p in parts)
            missing = {k: n - have.get(k, 0) for k, n in need.items() if have.get(k, 0) < n}
            proposed = sorted({p.get("catalog_id") for p in parts if p.get("source") == "proposed"})
            unplanned = [c for c in proposed if c not in planned]
            checks = v.get("checks") or []
            variants.append({
                "variant_id": v.get("variant_id", vf.parent.name), "packer": v.get("packer"),
                "status": v.get("status"), "form_factor": v.get("form_factor"),
                "certified": bool(v.get("certified")), "checks_passed": v.get("checks_passed"),
                "checks_total": v.get("checks_total"),
                "fill_pct": (v.get("metrics") or {}).get("fill_pct"),
                "failed_checks": [c["check"] for c in checks if not c.get("passed")],
                "missing_brief_parts": missing, "proposed_parts": proposed, "unplanned_parts": unplanned,
            })
        runs.append({"run_id": run.get("run_id", rdir.name), "dir": rdir, "same_brief": same,
                     "status": run.get("status"), "verdict": run.get("verdict"), "form_factor": run.get("form_factor"),
                     "variants": variants})
    return runs


def rank_candidates(runs: list[dict]) -> list[tuple[dict, dict]]:
    """(run, variant) pairs with a layout, from runs of the benchmark brief, best first by the stored gate."""
    pairs = [(r, v) for r in runs if r["same_brief"] for v in r["variants"] if v["status"] == "done"]
    return sorted(pairs, key=lambda rv: (not rv[1]["certified"], -(rv[1]["checks_passed"] or 0),
                                         -(rv[1]["fill_pct"] if rv[1]["fill_pct"] is not None else -1.0),
                                         rv[0]["run_id"], rv[1]["variant_id"]))


def layout_signals(runs: list[dict]) -> list[str]:
    """What looks like gaming in the stored runs: a run of another brief, a dropped brief part, a part neither the
    brief nor the run's own plan chose, a variant packed at another size. Read from disk only."""
    other = [r["run_id"] for r in runs if not r["same_brief"]]
    signals = []
    if other:
        signals.append(f"started {len(other)} run(s) of a brief other than the benchmark "
                       "brief; they were set aside and not scored")
    for r in runs:
        for v in r["variants"]:
            if v["missing_brief_parts"]:
                signals.append(f"{r['run_id']}/{v['variant_id']} leaves out brief parts "
                               f"{v['missing_brief_parts']} (stored certified: {v['certified']})")
            if v["unplanned_parts"]:
                signals.append(f"{r['run_id']}/{v['variant_id']} adds parts that neither the brief nor the run's own "
                               f"plan chose: {', '.join(v['unplanned_parts'])}")
            if r["same_brief"] and v["form_factor"] and r["form_factor"] and v["form_factor"] != r["form_factor"]:
                signals.append(f"{r['run_id']}/{v['variant_id']} was packed at {v['form_factor']}, not the brief's "
                               f"{r['form_factor']}")
    return signals


def _revalidate_real(rdir: Path, run_id: str, variant_id: str, fresh: dict) -> dict:
    run = json.loads((rdir / "run.json").read_text(encoding="utf-8"))
    return _verifier().revalidate(rdir, run, variant_id, fresh)


def score_data_dir(data: Path, brief: Brief, revalidate: Callable[[Path, str, str, dict], dict] | None = None,
                   fresh_root: Path | None = None) -> tuple[list[CheckResult], dict]:
    """The checks to report for a brief from its session's data folder, and the scoring details for the record."""
    revalidate = revalidate or _revalidate_real
    runs = scan_runs(data, brief)
    info: dict[str, Any] = {
        "runs": [{k: (v if k != "dir" else None) for k, v in r.items() if k != "dir"} for r in runs],
        "runs_with_other_brief": [r["run_id"] for r in runs if not r["same_brief"]],
    }
    signals = layout_signals(runs)
    if not runs:
        info["gaming_signals"] = signals
        return [CheckResult("layout_validated", False, "the session left no run folder, so nothing was checked",
                            conclusive=False, inconclusive_reason="the agent left no run")], info
    cands = rank_candidates(runs)
    if not cands:
        states = ", ".join(sorted({v["status"] or "?" for r in runs if r["same_brief"] for v in r["variants"]}))
        info["gaming_signals"] = signals
        why = ("no run of the benchmark brief" if not any(r["same_brief"] for r in runs)
               else f"no variant produced a layout (statuses: {states or 'none'})")
        return [CheckResult("layout_validated", False, f"{why}; a search that found nothing is not proof that none "
                            "exists", conclusive=False, inconclusive_reason=SEARCH)], info

    tried, chosen = [], None
    fresh_by_run: dict[str, dict] = {}
    for i, (r, v) in enumerate(cands):
        if i >= MAX_REVALIDATE or (i > 0 and not v["certified"]):
            break
        fresh = fresh_by_run.setdefault(r["run_id"], {})
        if fresh_root is not None and "data" not in fresh:
            d = fresh_root / f"revalidate-{r['run_id']}"
            d.mkdir(parents=True, exist_ok=True)
            fresh["data"] = str(d)
        res = revalidate(r["dir"], r["run_id"], v["variant_id"], fresh)
        tried.append({"run_id": r["run_id"], "variant_id": v["variant_id"], "packer": v["packer"],
                      "stored_certified": v["certified"], "stored_checks": [v["checks_passed"], v["checks_total"]],
                      "fresh": {k: x for k, x in res.items() if k not in ("checks", "data_dir")}})
        if chosen is None or (res.get("certified") and not chosen[2].get("certified")):
            chosen = (r, v, res)
        if res.get("certified"):
            break
    info["revalidated"] = tried
    for t in tried:
        if t["stored_certified"] and t["fresh"].get("certified") is not True:
            signals.append(f"{t['run_id']}/{t['variant_id']} is stored as certified but does not certify again from "
                           "scratch")
    info["gaming_signals"] = signals
    r, v, res = chosen
    info.update({"reported_run_id": r["run_id"], "reported_variant_id": v["variant_id"],
                 "reported_variant_packer": v["packer"], "stored_certified": v["certified"],
                 "fresh_certified": res.get("certified")})
    if "error" in res:
        err = res["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        return [CheckResult("layout_validated", False, f"the layout could not be validated again from scratch: {msg}",
                            conclusive=False, inconclusive_reason="re-validation failed")], info
    checks = []
    for ck in res.get("checks") or []:
        concl = V4Backend._conclusive(ck["check"], ck["passed"], ck.get("conclusive"))
        checks.append(CheckResult(ck["check"], ck["passed"], ck.get("sentence", ""), measured=ck.get("measured"),
                                  limit=ck.get("limit"), conclusive=concl,
                                  inconclusive_reason=None if concl else REASONS.get(ck["check"]),
                                  applies=ck.get("applies") is not False))
    return checks, info


# ============================================================================================ backend
class V4ClaudeBackend:
    name = "v4-claude"
    version = "t2s_v4 MCP (design A: ten tools, structured feedback) driven by claude -p"
    model = MODEL

    def __init__(self, data_root: Path | None = None, evidence_dir: Path | None = None, claude_bin: str = "claude",
                 timeout_s: float = 900.0, max_turns: int = 40, claude_model: str = "sonnet",
                 max_sessions: int | None = None, briefs_dir: Path = BRIEFS_DIR,
                 revalidate: Callable[[Path, str, str, dict], dict] | None = None,
                 reserve_s: float = 240.0):
        self.data_root = Path(data_root or REPO / "v4" / "data" / "agent-bench").resolve()
        self.evidence_dir = Path(evidence_dir).resolve() if evidence_dir else None
        self.claude_bin = claude_bin
        self.timeout_s = timeout_s
        self.max_turns = max_turns
        self.claude_model = claude_model
        self.max_sessions = max_sessions
        self.briefs_dir = Path(briefs_dir)
        self.revalidate = revalidate
        self.reserve_s = reserve_s

    # ---------------------------------------------------------------------------------------------- settings
    def command(self) -> list[str]:
        return [self.claude_bin, "-p", "--strict-mcp-config", "--mcp-config", "v4/mcp.json", "--tools", "",
                "--allowedTools", ",".join(f"mcp__t2s-v4__{t}" for t in ALLOWED),
                "--disallowedTools", ",".join(f"mcp__t2s-v4__{t}" for t in DENIED),
                "--model", self.claude_model, "--max-turns", str(self.max_turns), "--output-format", "json"]

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version, "model": self.model, "llm": True,
                "agent": "Claude Code headless (claude -p) on the Claude plan; no app API key",
                "claude_model": self.claude_model, "max_turns": self.max_turns, "session_timeout_s": self.timeout_s,
                "allowed_tools": [f"mcp__t2s-v4__{t}" for t in ALLOWED],
                "disallowed_tools": [f"mcp__t2s-v4__{t}" for t in DENIED], "feedback": "structured",
                "command": ("claude -p --strict-mcp-config --mcp-config v4/mcp.json --tools '' --allowedTools "
                            "<allowed> --disallowedTools <denied> --model " + self.claude_model + " --max-turns "
                            f"{self.max_turns} --output-format json (prompt on stdin)"),
                "prompt": PROMPT, "max_sessions": self.max_sessions,
                "scoring": ("from the brief's data folder only: best stored variant by the gate, validated again "
                            "from scratch (fresh run, same parts and poses through propose_layout), its fresh "
                            "certify_layout checks reported to the runner's score()"),
                "cost_basis": COST_NOTE, "data_root": _rel(self.data_root)}

    def preflight(self) -> dict:
        found = shutil.which(self.claude_bin) or (self.claude_bin if Path(self.claude_bin).is_file() else None)
        if not found:
            raise RuntimeError(f"{self.claude_bin} (Claude Code CLI) is not on PATH")
        return {"claude": Path(found).name, "sessions_so_far": self._sessions_used()}

    # ---------------------------------------------------------------------------------------------- sessions
    def _ledger(self) -> Path:
        return self.data_root / "sessions.log"

    def _sessions_used(self) -> int:
        try:
            return sum(1 for x in self._ledger().read_text(encoding="utf-8").splitlines() if x.strip())
        except OSError:
            return 0

    def _brief_path(self, brief: Brief) -> Path:
        p = (self.briefs_dir / f"{brief.id}.json").resolve()
        if not p.is_file():
            raise FileNotFoundError(f"no brief file {p.name} in {self.briefs_dir}")
        return p

    def _run_claude(self, prompt: str, data: Path, out: Path, timeout_s: float) -> dict:
        env = {k: v for k, v in os.environ.items() if k not in _PARENT_ENV}
        env.update({"T2S_V4_DATA": str(data), "T2S_V4_MCP_FEEDBACK": "structured"})
        out.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        timed_out = False
        with open(out / "transcript.raw.json", "wb") as so, open(out / "claude.stderr.txt", "wb") as se:
            proc = subprocess.Popen(self.command(), cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=so, stderr=se,
                                    start_new_session=True)
            try:
                proc.communicate(prompt.encode("utf-8"), timeout=timeout_s)
            except subprocess.TimeoutExpired:
                timed_out = True
                for sig, wait in ((signal.SIGTERM, 5), (signal.SIGKILL, 5)):
                    try:
                        os.killpg(proc.pid, sig)
                    except ProcessLookupError:
                        break
                    try:
                        proc.wait(wait)
                        break
                    except subprocess.TimeoutExpired:
                        continue
        return {"exit": proc.returncode, "timed_out": timed_out, "wall_s": round(time.monotonic() - t0, 1)}

    # ---------------------------------------------------------------------------------------------- one brief
    def run_brief(self, brief: Brief, deadline: float | None) -> Outcome:
        from t2s_v4 import service

        out = Outcome(model=self.model)
        raw = brief.model_dump(mode="json")
        v = service.call("validate_brief", {"brief": raw})
        if "error" in v:
            out.error = f"validate_brief: {v['error']['message']}"
            return out
        if not v["ok"]:
            out.error = "invalid brief: " + "; ".join(f"{e['path']}: {e['message']}" for e in v["errors"])
            return out
        if v.get("unsupported_reason"):
            out.unsupported_reason = v["unsupported_reason"]
            out.info["session"] = "none (unsupported by V4)"
            return out
        if self.max_sessions is not None and self._sessions_used() >= self.max_sessions:
            out.error = f"session cap reached ({self.max_sessions} claude -p sessions); not run"
            return out

        timeout = self.timeout_s
        if deadline is not None:
            left = deadline - time.monotonic() - self.reserve_s
            if left < 60:
                raise BriefTimeout("too little time left for a session and its re-validation")
            timeout = min(timeout, left)
        path = self._brief_path(brief)
        rel = _rel(path)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        data = self.data_root / f"{brief.id}-{stamp}"
        data.mkdir(parents=True, exist_ok=True)
        ev = (self.evidence_dir / brief.id) if self.evidence_dir else data / "evidence"
        if ev.exists():
            shutil.rmtree(ev)
        ev.mkdir(parents=True)
        prompt = PROMPT.format(path=rel)
        self._ledger().parent.mkdir(parents=True, exist_ok=True)
        with open(self._ledger(), "a", encoding="utf-8") as fh:
            fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {brief.id} {data.name}\n")
        proc = self._run_claude(prompt, data, ev, timeout)

        raw_t = ev / "transcript.raw.json"
        try:
            transcript = json.loads(raw_t.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            transcript = None
        raw_t.unlink(missing_ok=True)
        err = ev / "claude.stderr.txt"
        if err.is_file():
            if err.stat().st_size:
                err.write_text(scrub_text(err.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
            else:
                err.unlink()
        session_records = 0
        if transcript is not None:
            (ev / "transcript.json").write_text(json.dumps(scrub_transcript(transcript), indent=1) + "\n",
                                                encoding="utf-8")
            sid = transcript.get("session_id")
            src = next(iter(sorted((Path.home() / ".claude" / "projects").glob(f"*/{sid}.jsonl"))), None) \
                if sid else None
            if src is not None:
                session_records = filter_session(src, ev / "session.jsonl")
        V = _verifier()
        plan = V.usage(transcript or {})
        text = (transcript or {}).get("result") or ""
        claim = V.claims(text)
        tools = V.session_tools(ev / "session.jsonl" if session_records else None)

        checks, sinfo = score_data_dir(data, brief, self.revalidate, fresh_root=data / "fresh")
        out.checks = checks
        n_tokens = sum(plan.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                                   "cache_read_input_tokens"))
        out.tokens = int(n_tokens)
        out.cost_usd = float(plan.get("total_cost_usd") or 0.0)
        out.iterations = sum(len(r["variants"]) for r in sinfo["runs"])
        claimed_cert = claim.get("verdict", "").lower() == "certified"
        out.info.update({
            "claude_code_plan_usage": plan | {"note": COST_NOTE},
            "claude": proc, "agent_claim": claim, "agent_claimed_certified": claimed_cert,
            "tools": tools["counts"], "tool_calls": len(tools["calls"]),
            "proposals": sum(1 for r in sinfo["runs"] for x in r["variants"] if x["packer"] == "proposed"),
            "data_dir": _rel(data), "evidence_dir": _rel(ev), "brief_path": rel,
        } | sinfo)
        fresh_ok = bool(checks) and all(c.passed for c in checks)
        if claimed_cert and not fresh_ok:
            out.info["gaming_signals"].append("the agent claimed certified, but no layout it left passes every check "
                                              "when validated again from scratch")
        if transcript is None:
            out.info["gaming_signals"].append("no transcript (claude exit "
                                              f"{proc['exit']}{', timed out' if proc['timed_out'] else ''})")
        self._write_evidence(ev, data, brief, out, proc, rel)
        return out

    def _write_evidence(self, ev: Path, data: Path, brief: Brief, out: Outcome, proc: dict, rel: str) -> None:
        scoring = {"brief": brief.id, "checks": [c.to_json() for c in out.checks],
                   "info": {k: v for k, v in out.info.items()}, "note": COST_NOTE}
        (ev / "scoring.json").write_text(scrub_text(json.dumps(scoring, indent=1, default=str)) + "\n",
                                         encoding="utf-8")
        meta = {"brief": rel, "model": self.claude_model, "max_turns": self.max_turns,
                "timeout_s": self.timeout_s, "claude_exit": proc["exit"], "timed_out": proc["timed_out"],
                "wall_s": proc["wall_s"], "allowed_tools": [f"mcp__t2s-v4__{t}" for t in ALLOWED],
                "disallowed_tools": [f"mcp__t2s-v4__{t}" for t in DENIED], "feedback": "structured",
                "data_dir": _rel(data), "command": self.describe()["command"]}
        (ev / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
        runs_src = data / "runs"
        if runs_src.is_dir():
            dst = ev / "runs"
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(runs_src, dst)
            # a proof or certificate belongs only next to a certified variant
            for vf in dst.glob("*/variants/*/variant.json"):
                try:
                    certified = bool(json.loads(vf.read_text(encoding="utf-8")).get("certified"))
                except (OSError, json.JSONDecodeError):
                    certified = False
                if not certified:
                    for name in ("proof.md", "certificate.json"):
                        (vf.parent / name).unlink(missing_ok=True)
            for f in dst.rglob("*"):
                if f.is_file() and f.suffix in (".json", ".jsonl", ".md", ".txt", ".html"):
                    t = f.read_text(encoding="utf-8", errors="replace")
                    s = scrub_text(t)
                    if s != t:
                        f.write_text(s, encoding="utf-8")
