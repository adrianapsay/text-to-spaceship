#!/usr/bin/env bash
# Claude Code certifies a brief using only the t2s-v4 MCP tools, then we check the result from the run folders.
#
#   v4/e2e/claude_mcp_e2e.sh [--brief PATH] [--expect certified|rejected] [--design A|B|C] [--out DIR] [--label NAME]
#
# Defaults: the V4 demo brief, expect certified, design A, out docs/agent/evidence/phase3/mcp-e2e.
# Designs (the tool-design comparison, docs/agent/evidence/phase3/tool-design/):
#   A  all ten tools, structured failure feedback (T2S_V4_MCP_FEEDBACK=structured)
#   B  all ten tools, plain-text failures          (T2S_V4_MCP_FEEDBACK=plain)
#   C  coarse flow: only start_run, get_run and compare_variants (structured)
#
# It runs `claude -p` once (sonnet, --max-turns 40, --output-format json, 15-minute hard timeout) with
# --strict-mcp-config --mcp-config v4/mcp.json, no built-in tools and only mcp__t2s-v4__* tools allowed. Runs are
# written to v4/data/claude-e2e/<label>/ (gitignored). Then v4/e2e/verify_claude_run.py decides pass or fail from
# the run folders and a fresh certify_layout, never from the model's text. Output in --out:
#   transcript.json    claude's JSON result (total_cost_usd and tokens are Claude Code plan usage, not app spend)
#   session.jsonl      the session's messages and tool calls, copied from ~/.claude/projects
#   verification.json  the independent check;  runs/  the run folders;  meta.json  command, design, wall time
# Exit code: verify_claude_run.py's (0 pass, 1 fail), or 2 when claude did not produce a transcript.
# From a git worktree, source the main checkout's tools/env.sh first so uv finds its cache.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
cd "$repo"

brief="v4/fixtures/briefs/v4-demo-3u-small-modules.json"
expect="certified"
design="A"
out="docs/agent/evidence/phase3/mcp-e2e"
label=""
timeout_s="${T2S_V4_E2E_TIMEOUT_S:-900}"
while [ $# -gt 0 ]; do
  case "$1" in
    --brief) brief="$2"; shift 2 ;;
    --expect) expect="$2"; shift 2 ;;
    --design) design="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --label) label="$2"; shift 2 ;;
    *) echo "unknown argument $1" >&2; exit 64 ;;
  esac
done
[ -f "$brief" ] || { echo "no brief at $brief" >&2; exit 64; }
command -v claude >/dev/null || { echo "claude (Claude Code CLI) is not on PATH" >&2; exit 64; }
if [ -z "${T2S_TOOLS:-}" ]; then . "$repo/tools/env.sh" >&2; fi

all=(validate_brief start_run generate_variants propose_layout certify_layout compare_variants explain_check
     get_run get_outputs get_variant)
case "$design" in
  A) tools=("${all[@]}"); feedback=structured ;;
  B) tools=("${all[@]}"); feedback=plain ;;
  C) tools=(start_run get_run compare_variants); feedback=structured ;;
  *) echo "design is A, B or C" >&2; exit 64 ;;
esac
allowed=""; denied=""
for t in "${all[@]}"; do
  keep=0; for k in "${tools[@]}"; do [ "$k" = "$t" ] && keep=1; done
  if [ $keep = 1 ]; then allowed="${allowed:+$allowed,}mcp__t2s-v4__$t"; else denied="${denied:+$denied,}mcp__t2s-v4__$t"; fi
done

brief_id="$(basename "$brief" .json)"
stamp="$(date +%Y%m%d-%H%M%S)"
label="${label:-$design-$brief_id}"
data="$repo/v4/data/claude-e2e/$label-$stamp"
mkdir -p "$data" "$out"
out="$(cd "$out" && pwd)"

prompt="Use only the t2s-v4 MCP tools. Certify a CubeSat layout for the mission brief in the file $brief (pass that \
path as the brief argument). A layout counts as certified only when the engine's verdict says certified; never claim \
it otherwise. If you cannot get a certified layout, say so and give the engine's reason. Finish your answer with \
exactly these three lines:
RUN_ID: <the run id>
VARIANT_ID: <the certified variant id, or none>
VERDICT: <certified or no_certified_layout>"

cmd=(claude -p --strict-mcp-config --mcp-config v4/mcp.json --tools "" --allowedTools "$allowed"
     --model sonnet --max-turns 40 --output-format json)
[ -n "$denied" ] && cmd+=(--disallowedTools "$denied")

# A clean child environment: no link back to a parent Claude Code session.
clean=(env -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT -u CLAUDE_CODE_SSE_PORT -u CLAUDE_CODE_MESSAGING_SOCKET
       -u CLAUDE_CODE_MESSAGING_TOKEN -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_PID
       -u CLAUDE_CODE_SESSION_ATTENDED -u CLAUDE_CODE_EXECPATH -u CLAUDE_EFFORT
       T2S_V4_DATA="$data" T2S_V4_MCP_FEEDBACK="$feedback")

echo "design $design ($feedback), brief $brief, expect $expect, data $data, timeout ${timeout_s}s" >&2
t0=$(date +%s)
# Hard timeout: claude runs in its own process group (with the MCP server and its pool workers), killed as a group.
printf '%s' "$prompt" | perl -e '
  my $t = shift; my $pid = fork() // die "fork: $!";
  if (!$pid) { setpgrp(0, 0); exec @ARGV or die "exec: $!"; }
  local $SIG{ALRM} = sub { kill "TERM", -$pid; sleep 5; kill "KILL", -$pid; print STDERR "timed out\n"; exit 124 };
  alarm $t; waitpid($pid, 0); exit($? >> 8);' "$timeout_s" "${clean[@]}" "${cmd[@]}" > "$out/transcript.json" 2> "$out/claude.stderr.txt"
rc=$?
t1=$(date +%s)
echo "claude exit $rc after $((t1 - t0)) s" >&2

session_id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("session_id",""))' "$out/transcript.json" 2>/dev/null || true)"
if [ -n "$session_id" ]; then
  f="$(find "$HOME/.claude/projects" -name "$session_id.jsonl" 2>/dev/null | head -1)"
  # Keep only the conversation: the prompt, tool calls, tool results and text. The raw file also holds the system
  # prompt, account ids, the user's memory and contact details, which must not be committed.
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
    fh.writelines(json.dumps(x) + "\n" for x in keep)
PY
fi
python3 - "$out/transcript.json" <<'PY'
import json, sys
p = sys.argv[1]
try:
    t = json.load(open(p, encoding="utf-8"))
except Exception:
    sys.exit(0)
for k in ("credential_expires_at", "uuid"):
    t.pop(k, None)
json.dump(t, open(p, "w", encoding="utf-8"), indent=1)
PY
# Nothing secret is expected in these files; redact anything shaped like a key or token all the same.
for f in "$out/transcript.json" "$out/session.jsonl" "$out/claude.stderr.txt"; do
  [ -f "$f" ] && perl -pi -e 's/sk-ant-[A-Za-z0-9_\-]+/<redacted>/g; s/(Bearer\s+)[A-Za-z0-9._\-]+/$1<redacted>/g; s/("(?:api[_-]?key|access[_-]?token|refresh[_-]?token|authorization)"\s*:\s*")[^"]*/$1<redacted>/gi' "$f"
done
[ -s "$out/claude.stderr.txt" ] || rm -f "$out/claude.stderr.txt"

python3 - "$out/meta.json" "$design" "$feedback" "$brief" "$expect" "$rc" "$((t1 - t0))" "$allowed" "$denied" "$label-$stamp" <<'PY'
import json, sys
o, design, fb, brief, expect, rc, wall, allowed, denied, data = sys.argv[1:]
json.dump({"design": design, "feedback": fb, "brief": brief, "expect": expect, "claude_exit": int(rc),
           "wall_s": int(wall), "model": "sonnet", "max_turns": 40, "allowed_tools": allowed.split(","),
           "disallowed_tools": [d for d in denied.split(",") if d], "data_dir": "v4/data/claude-e2e/" + data,
           "command": "claude -p --strict-mcp-config --mcp-config v4/mcp.json --tools '' --allowedTools <allowed> "
                      "[--disallowedTools <others>] --model sonnet --max-turns 40 --output-format json "
                      "(prompt on stdin, 15-minute timeout)"}, open(o, "w"), indent=1)
PY

rm -rf "$out/runs"
[ -d "$data/runs" ] && cp -R "$data/runs" "$out/runs"

[ -s "$out/transcript.json" ] || { echo "claude wrote no transcript (exit $rc)" >&2; exit 2; }
sess=(); [ -f "$out/session.jsonl" ] && sess=(--session "$out/session.jsonl")
PYTHONPATH="$repo/v4/server:$repo:$repo/backend/src" uv run --quiet --frozen --directory "$repo/backend" \
  python "$repo/v4/e2e/verify_claude_run.py" --data "$data" --brief "$repo/$brief" --expect "$expect" \
  --transcript "$out/transcript.json" ${sess[@]+"${sess[@]}"} --out "$out/verification.json"
