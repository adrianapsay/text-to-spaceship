"""Run every brief (or --only some) through one backend, score each one with the same hard gate, and write
benchmarks/results/<date>-<config>.json plus a Markdown summary beside it.

Headline (the PLE-style hard gate): the share of feasible briefs that end in a fully certified layout, and the share
of infeasible briefs correctly rejected (not certified, with a reason). The share of individual constraints met is
reported separately as a diagnostic, never as the headline.

Usage (from backend/, after `. tools/env.sh`):
    uv run --frozen python ../benchmarks/run.py                 # every brief, V3 baseline, 60 s layout search
    uv run --frozen python ../benchmarks/run.py --only simple-3u-amateur-relay --seconds 30
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

from .backends.base import (
    ALL_PARTS_PLACED,
    COM_OFFSET,
    CONTAINER,
    ENGINEERING_VIOLATIONS,
    FORM_FACTOR,
    LAYOUT_VALIDATED,
    MAX_MASS,
    MIN_CLEARANCE,
    REQUIRED_PARTS,
    REQUIRED_SUBSYSTEMS,
    Backend,
    BriefTimeout,
    CheckResult,
    Outcome,
)
from .brief import BRIEFS_DIR, HERE, REPO, Brief, brief_paths, load_brief

RESULTS_FORMAT = "t2s-bench-results/1"
RESULTS_DIR = HERE / "results"
DISCLAIMER = ("Results are concept-level: a certified layout passed the checks listed here (geometry, Builder "
              "compatibility and the brief's constraints) and nothing more. Launch loads, vibration, thermal, power "
              "over an orbit and pointing are not checked. Nothing here is flight-ready.")


def _now() -> dt.datetime:
    """Local time with its UTC offset, so results files say when they ran unambiguously."""
    return dt.datetime.now(dt.UTC).astimezone()


# ============================================================================================ scoring
def required_checks(brief: Brief) -> list[str]:
    """Checks every backend must report for this brief; a missing one counts as failed (V4 spec: M)."""
    c = brief.constraints
    names = [LAYOUT_VALIDATED, ENGINEERING_VIOLATIONS, ALL_PARTS_PLACED]
    if brief.form_factor != "choose":
        names.append(FORM_FACTOR)
    if brief.container is not None:
        names.append(CONTAINER)
    if brief.required_parts:
        names.append(REQUIRED_PARTS)
    if c.required_subsystems:
        names.append(REQUIRED_SUBSYSTEMS)
    if c.max_mass_kg is not None:
        names.append(MAX_MASS)
    if c.com_offset_max_mm is not None:
        names.append(COM_OFFSET)
    if c.min_clearance_mm is not None:
        names.append(MIN_CLEARANCE)
    return names


def score(brief: Brief, outcome: Outcome, wall_time_s: float, backend: Backend, outcome_label: str | None = None,
          brief_sha256: str | None = None) -> dict:
    checks = list(outcome.checks)
    if not outcome.error and not outcome.unsupported_reason:
        have = {c.check for c in checks}
        checks += [CheckResult(n, False, "not checked by the backend", conclusive=False,
                               inconclusive_reason="not checked by the backend")
                   for n in required_checks(brief) if n not in have]
    failed = [c for c in checks if not c.passed]
    certified = bool(checks) and not failed and not outcome.error and not outcome.unsupported_reason
    applied = [c for c in checks if c.applies]          # a check that does not apply is not a constraint met
    share = round(sum(c.passed for c in applied) / len(applied), 4) if applied else None
    if outcome_label is None:
        outcome_label = ("error" if outcome.error else "unsupported" if outcome.unsupported_reason else
                         "certified" if certified else "not_certified")
    rejected = None
    reason_matches = None
    conclusive = [c for c in failed if c.conclusive]     # "no" answers, not "could not check"
    if not brief.expected.feasible:
        rejected = (not certified and not outcome.error and not outcome.unsupported_reason and bool(conclusive))
        if brief.expected.failing_checks:
            reason_matches = any(c.check in brief.expected.failing_checks for c in conclusive)
    return {
        "id": brief.id, "title": brief.title, "category": brief.category, "difficulty": brief.difficulty,
        "form_factor": brief.form_factor, "expected_feasible": brief.expected.feasible,
        **({"container_inner_mm": list(brief.container.inner_mm)} if brief.container is not None else {}),
        "expected_reason": brief.expected.reason or None,
        "outcome": outcome_label,
        "certified": certified,
        "correctly_rejected": rejected,
        "reason_matches_expected": reason_matches,
        "failed_checks": [{"check": c.check, "detail": c.detail} | ({} if c.conclusive else {"conclusive": False})
                          | ({"inconclusive_reason": c.inconclusive_reason}
                             if not c.conclusive and c.inconclusive_reason else {})
                          for c in failed],
        "checks": [c.to_json() for c in checks],
        "constraints_met_share": share,
        "iterations": outcome.iterations,
        "wall_time_s": round(wall_time_s, 2),
        "model": outcome.model or backend.model,
        "tokens": outcome.tokens,
        "cost_usd": round(outcome.cost_usd, 6),
        "backend": {"name": backend.name, "version": backend.version},
        "error": outcome.error,
        "unsupported_reason": outcome.unsupported_reason,
        "info": outcome.info,
        "brief_sha256": brief_sha256,
    }


def _pct(k: int, n: int) -> float | None:
    return round(100.0 * k / n, 1) if n else None


def headline(records: list[dict]) -> dict:
    feas = [r for r in records if r["expected_feasible"]]
    infeas = [r for r in records if not r["expected_feasible"]]
    cert = sum(r["certified"] for r in feas)
    rej = sum(bool(r["correctly_rejected"]) for r in infeas)
    with_reason = [r for r in infeas if r.get("reason_matches_expected") is not None]
    shares = [r["constraints_met_share"] for r in records if r["constraints_met_share"] is not None]
    supported_feas = [r for r in feas if r["outcome"] not in ("unsupported", "error", "timeout")]
    return {
        "feasible_briefs": len(feas),
        "feasible_certified": cert,
        "feasible_certified_pct": _pct(cert, len(feas)),
        "infeasible_briefs": len(infeas),
        "infeasible_correctly_rejected": rej,
        "infeasible_correctly_rejected_pct": _pct(rej, len(infeas)),
        "infeasible_wrongly_certified": sum(r["certified"] for r in infeas),
        "infeasible_with_expected_reason": len(with_reason),
        "infeasible_rejected_for_expected_reason": sum(bool(r["correctly_rejected"] and r["reason_matches_expected"])
                                                       for r in with_reason),
        "unsupported": sum(r["outcome"] == "unsupported" for r in records),
        "errors": sum(r["outcome"] == "error" for r in records),
        "timeouts": sum(r["outcome"] == "timeout" for r in records),
        "feasible_certified_pct_of_supported": _pct(sum(r["certified"] for r in supported_feas),
                                                    len(supported_feas)),
        "constraints_met_share_mean": round(sum(shares) / len(shares), 4) if shares else None,
        "tokens": sum(r["tokens"] for r in records),
        "cost_usd": round(sum(r["cost_usd"] for r in records), 6),
        "wall_time_s": round(sum(r["wall_time_s"] for r in records), 1),
    }


# ============================================================================================ running
def run_one(backend: Backend, brief: Brief, timeout_s: float | None, grace_s: float = 120.0) \
        -> tuple[Outcome, float, str | None, bool]:
    """Run one brief in a worker thread. Returns (outcome, wall seconds, outcome label override, hung).

    hung = the backend did not return within timeout + grace; the caller must stop, because the app's one global
    project may still be in use by that thread."""
    box: dict[str, Any] = {}
    deadline = time.monotonic() + timeout_s if timeout_s else None

    def work() -> None:
        try:
            box["outcome"] = backend.run_brief(brief, deadline)
        except BriefTimeout as exc:
            box["outcome"] = Outcome(model=backend.model, error=f"timeout: {exc}")
            box["label"] = "timeout"
        except Exception as exc:  # noqa: BLE001 - the run broke; record it, no verdict
            box["outcome"] = Outcome(model=backend.model, error=f"{type(exc).__name__}: {exc}")

    t0 = time.monotonic()
    th = threading.Thread(target=work, name=f"brief-{brief.id}", daemon=True)
    th.start()
    th.join(None if timeout_s is None else timeout_s + grace_s)
    wall = time.monotonic() - t0
    if th.is_alive():
        return (Outcome(model=backend.model, error=f"timeout: no answer within {timeout_s:g} s (+{grace_s:g} s grace)"),
                wall, "timeout", True)
    return box["outcome"], wall, box.get("label"), False


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def results_path(config: str, date: str | None = None, out_dir: Path = RESULTS_DIR) -> Path:
    date = date or _now().date().isoformat()
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in config)
    return out_dir / f"{date}-{safe}.json"


def _repo_rel(p: Path) -> str:
    """A path as recorded in a results file: repo-relative when inside the repo (no local user folder)."""
    try:
        return Path(p).resolve().relative_to(REPO.resolve()).as_posix()
    except ValueError:
        return str(p)


def run_benchmark(backend: Backend, out_path: Path, config: str, briefs_dir: Path = BRIEFS_DIR,
                  only: list[str] | None = None, timeout_s: float | None = 1200.0, resume: bool = True,
                  retry_errors: bool = False, grace_s: float = 120.0, log=print) -> dict:
    paths = brief_paths(briefs_dir)
    briefs = [(p, load_brief(p)) for p in paths]
    ids = [b.id for _, b in briefs]
    shas = {b.id: _sha(p) for p, b in briefs}
    if only:
        unknown = [i for i in only if i not in ids]
        if unknown:
            raise SystemExit(f"unknown brief id(s): {', '.join(unknown)} (have: {', '.join(ids)})")
        briefs = [(p, b) for p, b in briefs if b.id in only]

    doc: dict[str, Any]
    if resume and out_path.exists():
        doc = json.loads(out_path.read_text(encoding="utf-8"))
        if doc.get("format") != RESULTS_FORMAT:
            raise SystemExit(f"{out_path} is not a {RESULTS_FORMAT} file")
        if retry_errors:
            doc["records"] = [r for r in doc["records"] if r["outcome"] not in ("error", "timeout")]
        # a record of a brief file that has changed since (or no longer exists) is not shown as current
        orphans = [r for r in doc["records"] if r["id"] not in set(ids)]
        stale = [r for r in doc["records"] if r["id"] in shas and r.get("brief_sha256") != shas[r["id"]]]
        if orphans:
            doc.setdefault("orphaned_records", []).extend(orphans)
            log(f"set aside {len(orphans)} record(s) whose brief is gone: {', '.join(r['id'] for r in orphans)}")
        if stale:
            doc.setdefault("superseded_records", []).extend(stale)
            log(f"brief file changed since the run, re-running: {', '.join(r['id'] for r in stale)}")
        drop = {id(r) for r in orphans + stale}
        doc["records"] = [r for r in doc["records"] if id(r) not in drop]
        doc.setdefault("resumed_at", []).append(_now().isoformat(timespec="seconds"))
    else:
        doc = {"format": RESULTS_FORMAT, "config": config, "date": out_path.name[:10],
               "started_at": _now().isoformat(timespec="seconds"), "records": []}
    doc["backend"] = backend.describe()
    pre = getattr(backend, "preflight", None)
    if pre is not None:
        try:
            doc["backend"]["preflight"] = pre()
        except Exception as exc:
            raise SystemExit(f"{backend.name} is not ready, nothing was run: {exc}") from exc
    doc["runner"] = {"timeout_s": timeout_s, "grace_s": grace_s, "only": only, "briefs_dir": _repo_rel(briefs_dir),
                     "python": sys.version.split()[0], "platform": platform.platform(), "argv": sys.argv[1:]}
    doc["disclaimer"] = DISCLAIMER
    done = {r["id"] for r in doc["records"]}
    doc.pop("stopped_early", None)

    def save() -> None:
        order = {b: i for i, b in enumerate(ids)}
        doc["records"].sort(key=lambda r: order.get(r["id"], len(order)))
        doc["not_run"] = [i for i in ids if i not in {r["id"] for r in doc["records"]}]
        doc["headline"] = headline(doc["records"])
        doc["updated_at"] = _now().isoformat(timespec="seconds")
        _atomic_write(out_path, json.dumps(doc, indent=1) + "\n")
        _atomic_write(out_path.with_suffix(".md"), summary_markdown(doc))

    for _, brief in briefs:
        if brief.id in done:
            log(f"skip {brief.id} (already in {out_path.name})")
            continue
        log(f"run  {brief.id} ...")
        outcome, wall, label, hung = run_one(backend, brief, timeout_s, grace_s)
        rec = score(brief, outcome, wall, backend, label, shas[brief.id])
        doc["records"].append(rec)
        log(f"     {rec['outcome']} in {wall:.1f} s"
            + (f" ({len(rec['failed_checks'])} failed checks)" if rec["failed_checks"] else ""))
        if hung:
            doc["stopped_early"] = (f"{brief.id} did not return within its timeout; the run stopped because the "
                                    "app's one global project may still be busy. Resume later with the same command.")
            save()
            log(doc["stopped_early"])
            break
        save()
    doc["finished_at"] = _now().isoformat(timespec="seconds")
    save()
    return doc


# ============================================================================================ summary
def _fmt_pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:g}%"


def summary_markdown(doc: dict) -> str:
    h = doc.get("headline") or headline(doc["records"])
    b = doc.get("backend") or {}
    L = [f"# Brief benchmark, {doc.get('config')} ({doc.get('date')})", ""]
    L.append(f"**{_fmt_pct(h['feasible_certified_pct'])} of feasible briefs ended fully certified** "
             f"({h['feasible_certified']} of {h['feasible_briefs']}).  ")
    L.append(f"**{_fmt_pct(h['infeasible_correctly_rejected_pct'])} of infeasible briefs were correctly rejected** "
             f"({h['infeasible_correctly_rejected']} of {h['infeasible_briefs']}).  ")
    L.append(f"Rejected for the expected reason: {h.get('infeasible_rejected_for_expected_reason', 0)} of "
             f"{h.get('infeasible_with_expected_reason', 0)} infeasible briefs that name one. A rejection counts only "
             "when a check conclusively failed; \"not checked\" or \"cannot verify\" is not a no.")
    L.append("")
    if h["infeasible_wrongly_certified"]:
        L.append(f"Warning: {h['infeasible_wrongly_certified']} infeasible brief(s) were certified. That means a "
                 "check is missing or wrong.")
        L.append("")
    share = h["constraints_met_share_mean"]
    L.append("Diagnostic, not the headline: on average "
             + ("n/a" if share is None else f"{100 * share:.1f}%")
             + " of individual checks passed per brief. A brief with one failed check is not certified.")
    L.append("")
    L.append(f"Unsupported by this backend: {h['unsupported']}. Errors: {h['errors']}. Timeouts: {h['timeouts']}. "
             f"Unsupported and errored briefs count as not certified. Among feasible briefs the backend could run, "
             f"{_fmt_pct(h['feasible_certified_pct_of_supported'])} were certified.")
    L.append("")
    if doc.get("stopped_early"):
        L += [f"The run stopped early. {doc['stopped_early']}", ""]
    if doc.get("not_run"):
        L += [f"Not run yet (no current record): {', '.join(doc['not_run'])}.", ""]
    if doc.get("orphaned_records"):
        L += ["Left out of the headline, because their brief file is gone: "
              + ", ".join(sorted({r['id'] for r in doc['orphaned_records']})) + ".", ""]
    L += [("| Brief | Category | Expected | Outcome | Checks passed | Builder unknown | Layout stage | "
           "Failed checks or reason | Time (s) |"),
          "|---|---|---|---|---|---|---|---|---|"]
    for r in doc["records"]:
        exp = "feasible" if r["expected_feasible"] else "infeasible"
        out = r["outcome"]
        if not r["expected_feasible"]:
            out += " (rejected)" if r["correctly_rejected"] else " (not rejected)"
        why = (r.get("error") or r.get("unsupported_reason")
               or ", ".join(f["check"] + _inconclusive_note(f) for f in r["failed_checks"]) or "all passed")
        share = "n/a" if r["constraints_met_share"] is None else f"{100 * r['constraints_met_share']:.0f}%"
        info = r.get("info") or {}
        unknown = info.get("builder_unknown_checks")
        stage = info.get("layout_stage")
        L.append(f"| {r['id']} | {r['category']} | {exp} | {out} | {share} | "
                 f"{'n/a' if unknown is None else unknown} | {'n/a' if stage is None else stage} | "
                 f"{why.replace('|', '/')} | {r['wall_time_s']:g} |")
    L.append("")
    fails = Counter(f["check"] for r in doc["records"] for f in r["failed_checks"])
    if fails:
        L.append("Failed checks across all briefs, most common first:")
        L.append("")
        L += [f"- {name}: {n}" for name, n in fails.most_common()]
        L.append("")
    L.append(f"Backend {b.get('name')} ({b.get('version')}), model {b.get('model')}. Tokens {h['tokens']}, "
             f"cost ${h['cost_usd']:.2f}, total wall time {h['wall_time_s']:g} s.")
    L.append("")
    if b.get("cost_basis"):
        L += [b["cost_basis"], ""]
    L += _agent_table(doc["records"])
    L.append(doc.get("disclaimer") or DISCLAIMER)
    L.append("")
    return "\n".join(L)


def _agent_table(records: list[dict]) -> list[str]:
    """Per-brief agent sessions (backends that record Claude Code plan usage); empty for the others."""
    rows = [r for r in records if (r.get("info") or {}).get("claude_code_plan_usage")]
    if not rows:
        return []
    L = ["Agent sessions, one per supported brief. The agent's verdict is what it wrote; the gate column is the "
         "runner's call from the fresh re-validation.", "",
         "| Brief | Agent's verdict | Gate | Reported variant | Turns | Tool calls | Proposals | Plan usage (USD) | "
         "Signals |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        i = r["info"]
        u = i["claude_code_plan_usage"]
        gate = "certified" if r["certified"] else ("rejected" if r.get("correctly_rejected") else "not certified")
        var = f"{i.get('reported_run_id', '-')}/{i.get('reported_variant_id', '-')}"
        sig = "; ".join(i.get("gaming_signals") or []) or "none"
        cost = u.get("total_cost_usd")
        L.append(f"| {r['id']} | {(i.get('agent_claim') or {}).get('verdict', 'none')} | {gate} | {var} | "
                 f"{u.get('num_turns')} | {i.get('tool_calls')} | {i.get('proposals')} | "
                 f"{'n/a' if cost is None else f'{cost:.3f}'} | {sig.replace('|', '/')} |")
    L.append("")
    return L


def _inconclusive_note(f: dict) -> str:
    """'' for a conclusive failure; ' (inconclusive)' or ' (inconclusive: <why>)' for a "could not check" one."""
    if f.get("conclusive", True):
        return ""
    why = f.get("inconclusive_reason")
    return f" (inconclusive: {why})" if why else " (inconclusive)"


# ============================================================================================ CLI
def make_backend(args: argparse.Namespace) -> Backend:
    if args.backend == "v3":
        from .backends.v3 import V3Backend
        return V3Backend(url=args.url, layout_seconds=args.seconds)
    if args.backend == "v4":
        from .backends.v4 import V4Backend
        return V4Backend(budget_evals=args.budget_evals, wall_limit_s=args.wall_limit)
    if args.backend == "v4-claude":
        from .backends.v4_claude import V4ClaudeBackend
        return V4ClaudeBackend(evidence_dir=args.evidence, claude_bin=args.claude_bin,
                               timeout_s=args.session_timeout, max_sessions=args.max_sessions,
                               briefs_dir=args.briefs, claude_model=args.claude_model)
    raise SystemExit(f"unknown backend {args.backend!r}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the T2S design-brief benchmark.")
    ap.add_argument("--backend", default="v3", choices=["v3", "v4", "v4-claude"],
                    help="which system to run (v4-claude: Claude Code headless drives the t2s-v4 MCP tools)")
    ap.add_argument("--only", action="append", default=None,
                    help="brief id(s) to run; repeat or comma-separate")
    ap.add_argument("--seconds", type=float, default=60.0, help="layout search time per brief (default 60)")
    ap.add_argument("--budget-evals", type=int, default=2000, help="V4: box-decode equivalents per variant")
    ap.add_argument("--wall-limit", type=float, default=120.0, help="V4: wall-time guard per variant, s")
    ap.add_argument("--timeout", type=float, default=1200.0, help="per-brief timeout in seconds (default 1200)")
    ap.add_argument("--config", default=None, help="name for this configuration (default v3-baseline-<seconds>s)")
    ap.add_argument("--date", default=None, help="date part of the results file name (default today)")
    ap.add_argument("--out", type=Path, default=RESULTS_DIR, help="results folder")
    ap.add_argument("--briefs", type=Path, default=BRIEFS_DIR, help="briefs folder")
    ap.add_argument("--url", default=None, help="app URL (default T2S_URL or http://127.0.0.1:8768)")
    ap.add_argument("--evidence", type=Path, default=None,
                    help="v4-claude: folder for each brief's filtered transcript, scoring and run folders")
    ap.add_argument("--claude-bin", default="claude", help="v4-claude: the Claude Code CLI to run")
    ap.add_argument("--claude-model", default="sonnet", help="v4-claude: model alias for claude -p")
    ap.add_argument("--session-timeout", type=float, default=900.0,
                    help="v4-claude: hard timeout per claude -p session, s (default 900)")
    ap.add_argument("--max-sessions", type=int, default=None,
                    help="v4-claude: refuse to start a session once this many were started (counted in the data "
                         "folder's sessions.log)")
    ap.add_argument("--fresh", action="store_true", help="start a new results file (the old one is kept as .bak)")
    ap.add_argument("--retry-errors", action="store_true", help="when resuming, re-run briefs that errored")
    args = ap.parse_args(argv)
    only = [i.strip() for chunk in args.only for i in chunk.split(",") if i.strip()] if args.only else None
    config = args.config or f"{args.backend}-baseline-{args.seconds:g}s"
    out = results_path(config, args.date, args.out)
    if args.fresh and out.exists():
        bak = out.with_name(out.stem + f".{_now():%H%M%S}.bak.json")
        out.rename(bak)
        print(f"kept the old results as {bak.name}")
    backend = make_backend(args)
    doc = run_benchmark(backend, out, config, args.briefs, only, args.timeout, resume=True,
                        retry_errors=args.retry_errors)
    h = doc["headline"]
    print(f"\nfeasible certified {_fmt_pct(h['feasible_certified_pct'])} "
          f"({h['feasible_certified']}/{h['feasible_briefs']}); infeasible correctly rejected "
          f"{_fmt_pct(h['infeasible_correctly_rejected_pct'])} "
          f"({h['infeasible_correctly_rejected']}/{h['infeasible_briefs']})")
    print(f"wrote {out} and {out.with_suffix('.md').name}")
    return 0
