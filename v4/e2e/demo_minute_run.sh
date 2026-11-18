#!/usr/bin/env bash
# The real run behind the one-minute demo (docs/agent/live/DEMO-MINUTE-BRIEF.md): Claude Code, headless, designs a
# CubeSat from one plain prompt with only the t2s-v4 MCP tools, while capture_timeline.py records how the data folder
# changes, so the video can replay the run later exactly as it was written (v4/frontend/e2e/demo-live-minute.mjs).
#
#   v4/e2e/demo_minute_run.sh [--data DIR] [--out DIR] [--prompt TEXT]
#
# Defaults: data v4/data/demo-run (gitignored, its own folder: never the folder a running app on another port shows),
# out v4/data/demo-run-capture. Nothing else should run meanwhile (no browser, no recording): the run is done alone.
# The MCP server gets T2S_V4_DATA through a generated --mcp-config (with --strict-mcp-config), so it cannot fall back
# to v4/data. T2S_V4_WORKERS (default 3 here) caps the packing processes. Writes in --out:
#   stream.jsonl     claude's stream-json output (every message and tool call as it happened)
#   session.jsonl    the conversation only (prompt, tool calls, results, text), copied from ~/.claude/projects
#   timeline/        the data folder's changes over time (capture_timeline.py)
#   meta.json        prompt, command, start and end times, exit code
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
cd "$repo"

data="v4/data/demo-run"
out="v4/data/demo-run-capture"
prompt="Design a 3U CubeSat that images California wildfires. Pack every part, and show me how the parts were packed."
timeout_s="${T2S_V4_E2E_TIMEOUT_S:-1200}"
while [ $# -gt 0 ]; do
  case "$1" in
    --data) data="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --prompt) prompt="$2"; shift 2 ;;
    *) echo "unknown argument $1" >&2; exit 64 ;;
  esac
done
command -v claude >/dev/null || { echo "claude (Claude Code CLI) is not on PATH" >&2; exit 64; }
# From a git worktree, the main checkout's tools/env.sh (uv's cache and Python live there).
if [ -z "${T2S_TOOLS:-}" ]; then
  main="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)"
  . "$main/tools/env.sh" >&2
fi
mkdir -p "$data" "$out"
data="$(cd "$data" && pwd)"; out="$(cd "$out" && pwd)"
[ -z "$(ls -A "$data")" ] || { echo "data folder $data is not empty; give a fresh one" >&2; exit 64; }

ui="${T2S_V4_UI_URL:-http://127.0.0.1:8831}"
cfg="$out/mcp-config.json"
python3 - "$cfg" "$repo/v4/t2s4-mcp" "$data" "$ui" "${T2S_V4_WORKERS:-3}" <<'PY'
import json, sys
cfg, server, data, ui, workers = sys.argv[1:]
json.dump({"mcpServers": {"t2s-v4": {"command": "bash", "args": [server],
          "env": {"T2S_V4_DATA": data, "T2S_V4_UI_URL": ui, "T2S_V4_WORKERS": workers}}}}, open(cfg, "w"), indent=1)
PY

cmd=(claude -p --strict-mcp-config --mcp-config "$cfg" --tools "" --allowedTools "mcp__t2s-v4"
     --max-turns 40 --output-format stream-json --verbose)
clean=(env -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT -u CLAUDE_CODE_SSE_PORT -u CLAUDE_CODE_MESSAGING_SOCKET
       -u CLAUDE_CODE_MESSAGING_TOKEN -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_PID
       -u CLAUDE_CODE_SESSION_ATTENDED -u CLAUDE_CODE_EXECPATH -u CLAUDE_EFFORT
       T2S_V4_DATA="$data" T2S_V4_UI_URL="$ui" T2S_V4_WORKERS="${T2S_V4_WORKERS:-3}")

python3 "$here/capture_timeline.py" "$data" "$out/timeline" &
cap=$!
start="$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"
t0=$(date +%s)
echo "prompt: $prompt" >&2
echo "data $data, out $out, timeout ${timeout_s}s" >&2
printf '%s' "$prompt" | perl -e '
  my $t = shift; my $pid = fork() // die "fork: $!";
  if (!$pid) { setpgrp(0, 0); exec @ARGV or die "exec: $!"; }
  local $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 5; kill "KILL", -$pid; print STDERR "timed out\n"; exit 124 };
  alarm $t; waitpid($pid, 0); exit($? >> 8);' "$timeout_s" "${clean[@]}" "${cmd[@]}" > "$out/stream.jsonl" 2> "$out/claude.stderr.txt"
rc=$?
t1=$(date +%s)
end="$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"
sleep 2
touch "$out/timeline/stop"; wait "$cap"
echo "claude exit $rc after $((t1 - t0)) s" >&2

session_id="$(python3 -c '
import json, sys
for l in open(sys.argv[1]):
    try: r = json.loads(l)
    except Exception: continue
    if r.get("session_id"): print(r["session_id"]); break' "$out/stream.jsonl" 2>/dev/null || true)"
if [ -n "$session_id" ]; then
  f="$(find "$HOME/.claude/projects" -name "$session_id.jsonl" 2>/dev/null | head -1)"
  # Only the conversation: the raw file also holds the system prompt, account ids and the user's memory.
  [ -n "$f" ] && python3 - "$f" "$out/session.jsonl" <<'PY'
import json, sys
src, dst = sys.argv[1:]
keep = []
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
    keep.append({"type": r["type"], "timestamp": r.get("timestamp"),
                 "message": {"role": r["message"].get("role"), "content": content}})
with open(dst, "w", encoding="utf-8") as fh:
    for r in keep:
        fh.write(json.dumps(r) + "\n")
PY
fi
python3 - "$out/meta.json" "$prompt" "$start" "$end" "$((t1 - t0))" "$rc" "$session_id" <<'PY'
import json, sys
dst, prompt, start, end, wall, rc, sid = sys.argv[1:]
json.dump({"prompt": prompt, "started": start, "ended": end, "wall_s": int(wall), "exit_code": int(rc),
           "session_id": sid,
           "command": "claude -p --strict-mcp-config --mcp-config <generated> --tools '' --allowedTools mcp__t2s-v4 "
                      "--max-turns 40 --output-format stream-json --verbose"}, open(dst, "w"), indent=1)
PY
exit $rc
