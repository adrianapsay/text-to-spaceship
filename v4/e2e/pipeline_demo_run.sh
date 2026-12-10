#!/usr/bin/env bash
# The real run behind the pipeline demos (docs/agent/live/V3-COMPUTE-BRIEF.md, step 6): Claude Code, headless, runs
# /t2s-design (one agent per stage) on one mission, while capture_timeline.py records how the data folder changes, so
# the videos can replay it exactly as it was written. Two parts, one conversation:
#
#   v4/e2e/pipeline_demo_run.sh start  --mission TEXT   [--data DIR] [--out DIR]
#       The lead hands the mission to the requirements agent and stops with its questions for the person.
#   v4/e2e/pipeline_demo_run.sh answer --answers TEXT   [--data DIR] [--out DIR]
#       The person's answers, word for word, resume the same session (claude -p --resume), and the lead runs the
#       other stages: subsystems, layout, verification (with the structure check), build package.
#
# Defaults: data v4/data/demo-pipeline (gitignored, its own folder, never the one the app on 8769 shows), out
# v4/data/demo-pipeline-capture. Nothing else heavy should run meanwhile. The MCP server gets T2S_V4_DATA through a
# generated --mcp-config (--strict-mcp-config), so it cannot fall back to v4/data. Writes in --out, per part:
#   stream-<part>.jsonl   claude's stream-json output (every message, tool call and subagent message)
#   meta-<part>.json      the prompt, start and end, exit code, session id
#   timeline/             the data folder's changes over both parts (capture_timeline.py; one capture per part)
#   session.jsonl         the conversation only (no system prompt, account ids or memory), after the answer part
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
cd "$repo"

part="${1:-}"; shift || true
data="v4/data/demo-pipeline"
out="v4/data/demo-pipeline-capture"
mission=""; answers=""
timeout_s="${T2S_V4_E2E_TIMEOUT_S:-2400}"
while [ $# -gt 0 ]; do
  case "$1" in
    --data) data="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --mission) mission="$2"; shift 2 ;;
    --answers) answers="$2"; shift 2 ;;
    *) echo "unknown argument $1" >&2; exit 64 ;;
  esac
done
case "$part" in
  start) [ -n "$mission" ] || { echo "start needs --mission" >&2; exit 64; } ;;
  answer) [ -n "$answers" ] || { echo "answer needs --answers" >&2; exit 64; } ;;
  *) echo "usage: $0 start --mission TEXT | answer --answers TEXT" >&2; exit 64 ;;
esac
command -v claude >/dev/null || { echo "claude (Claude Code CLI) is not on PATH" >&2; exit 64; }
if [ -z "${T2S_TOOLS:-}" ]; then
  main="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)"
  . "$main/tools/env.sh" >&2
fi
mkdir -p "$data" "$out"
data="$(cd "$data" && pwd)"; out="$(cd "$out" && pwd)"
if [ "$part" = start ]; then
  [ -z "$(ls -A "$data")" ] || { echo "data folder $data is not empty; give a fresh one" >&2; exit 64; }
  [ ! -e "$out/meta-start.json" ] || { echo "$out already holds a run; give a fresh --out" >&2; exit 64; }
  prompt="/t2s-design $mission"
else
  [ -f "$out/meta-start.json" ] || { echo "no start part in $out" >&2; exit 64; }
  prompt="$answers"
  # each later answer is its own part (answer, answer2, answer3, ...) of the same conversation
  n=1; part=answer
  while [ -e "$out/meta-$part.json" ]; do n=$((n + 1)); part="answer$n"; done
fi

ui="${T2S_V4_UI_URL:-http://127.0.0.1:8831}"
cfg="$out/mcp-config.json"
# T2S_V6_LIBRARY=1 (V6's parts library in the catalog from the start) is passed on when set
python3 - "$cfg" "$repo/v4/t2s4-mcp" "$data" "$ui" "${T2S_V4_WORKERS:-3}" "${T2S_V6_LIBRARY:-}" <<'PY'
import json, sys
cfg, server, data, ui, workers, lib = sys.argv[1:]
env = {"T2S_V4_DATA": data, "T2S_V4_UI_URL": ui, "T2S_V4_WORKERS": workers}
if lib:
    env["T2S_V6_LIBRARY"] = lib
json.dump({"mcpServers": {"t2s-v4": {"command": "bash", "args": [server], "env": env}}}, open(cfg, "w"), indent=1)
PY

T=mcp__t2s-v4__
ALLOW="Agent,Task"
for t in validate_brief check_design list_catalog recommend_packers list_packers start_run get_run compare_variants \
         get_steps get_variant generate_variants get_pipeline certify_layout explain_check get_outputs \
         generate_build_log check_structure attribute_constraints export_package route_harness \
         read_sentence check_power check_battery check_thermal check_orbit_life check_radiation what_would_work; do ALLOW="$ALLOW,$T$t"; done
cmd=(claude -p --strict-mcp-config --mcp-config "$cfg" --allowedTools "$ALLOW"
     --disallowedTools "Bash,Edit,Write,NotebookEdit,WebFetch,WebSearch,${T}generate_part,${T}propose_layout"
     --max-turns 120 --output-format stream-json --verbose)
if [ "$part" != start ]; then
  sid="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["session_id"])' "$out/meta-start.json")"
  cmd+=(--resume "$sid")
fi
clean=(env -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT -u CLAUDE_CODE_SSE_PORT -u CLAUDE_CODE_MESSAGING_SOCKET
       -u CLAUDE_CODE_MESSAGING_TOKEN -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_PID
       -u CLAUDE_CODE_SESSION_ATTENDED -u CLAUDE_CODE_EXECPATH -u CLAUDE_EFFORT
       T2S_V4_DATA="$data" T2S_V4_UI_URL="$ui" T2S_V4_WORKERS="${T2S_V4_WORKERS:-3}")

mkdir -p "$out/timeline"
rm -f "$out/timeline/stop"
python3 "$here/capture_timeline.py" "$data" "$out/timeline/$part" &
cap=$!
start="$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"
t0=$(date +%s)
echo "$part: $prompt" >&2
printf '%s' "$prompt" | perl -e '
  my $t = shift; my $pid = fork() // die "fork: $!";
  if (!$pid) { setpgrp(0, 0); exec @ARGV or die "exec: $!"; }
  local $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 5; kill "KILL", -$pid; print STDERR "timed out\n"; exit 124 };
  alarm $t; waitpid($pid, 0); exit($? >> 8);' "$timeout_s" "${clean[@]}" "${cmd[@]}" \
  > "$out/stream-$part.jsonl" 2> "$out/claude-$part.stderr.txt"
rc=$?
t1=$(date +%s)
end="$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"
sleep 2
touch "$out/timeline/$part/stop"; wait "$cap"
echo "claude exit $rc after $((t1 - t0)) s" >&2

session_id="$(python3 -c '
import json, sys
for l in open(sys.argv[1]):
    try: r = json.loads(l)
    except Exception: continue
    if r.get("session_id"): print(r["session_id"]); break' "$out/stream-$part.jsonl" 2>/dev/null || true)"
python3 - "$out/meta-$part.json" "$prompt" "$start" "$end" "$((t1 - t0))" "$rc" "$session_id" "$out/stream-$part.jsonl" <<'PY'
import json, sys
dst, prompt, start, end, wall, rc, sid, stream = sys.argv[1:]
cost = turns = None
for line in open(stream, encoding="utf-8"):
    try:
        r = json.loads(line)
    except json.JSONDecodeError:
        continue
    if r.get("type") == "result":
        cost, turns = r.get("total_cost_usd"), r.get("num_turns")
json.dump({"prompt": prompt, "started": start, "ended": end, "wall_s": int(wall), "exit_code": int(rc),
           "session_id": sid, "cost_usd": cost, "turns": turns}, open(dst, "w"), indent=1)
PY
if [ "$part" != start ] && [ -n "$session_id" ]; then
  f="$(find "$HOME/.claude/projects" -name "$session_id.jsonl" 2>/dev/null | head -1)"
  # Only the conversation: the raw file also holds the system prompt, account ids and the user's memory.
  [ -n "$f" ] && python3 - "$f" "$out/session.jsonl" <<'PY'
import json, sys
src, dst = sys.argv[1:]
with open(dst, "w", encoding="utf-8") as fh:
    for line in open(src, encoding="utf-8"):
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
        fh.write(json.dumps({"type": r["type"], "timestamp": r.get("timestamp"), "isSidechain": r.get("isSidechain"),
                             "message": {"role": r["message"].get("role"), "content": content}}) + "\n")
PY
fi
exit $rc
