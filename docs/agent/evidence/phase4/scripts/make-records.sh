#!/usr/bin/env bash
# Regenerate the Phase 4 run records from the committed run folders, then shoot them and run the detector.
# Usage, from the repo root:  bash docs/agent/evidence/phase4/scripts/make-records.sh [port]
#   port (default 8783) is where this script serves the repo on 127.0.0.1 while it shoots; it stops that server.
# Needs tools/env.sh (uv), v4/frontend/node_modules (npm ci) and a Chromium for Playwright (PW_CHROMIUM if the
# bundled one is missing). A record may only be written under <V4 data>/buildlogs/ or v4/out/, so each is made in
# v4/out/evidence/phase4/<name>/, which sits at the same folder depth as docs/agent/evidence/phase4/<name>/: the
# page's relative file links therefore still work after the copy.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../../../../.." && pwd)"
cd "$repo"
port="${1:-8783}"
ev=docs/agent/evidence/phase4
fixed_run=docs/agent/evidence/phase3/tool-design/A-simple-3u-amateur-relay/runs/run-20261115-063309-ce61
export T2S_V4_DATA="${T2S_V4_DATA:-$repo/v4/data/phase4-records}"

make_one() {   # name, run folder
  local name="$1" run="$2" out="v4/out/evidence/phase4/$1"
  mkdir -p "$out" "$ev/$name"
  v4/t2s4 buildlog "$run" --out "$out" --json > "$out.json.tmp"
  cp "$out/index.html" "$ev/$name/index.html"
  sed "s#$repo#<worktree>#g" "$out.json.tmp" > "$ev/$name/buildlog.json"
  rm -f "$out.json.tmp"
}
mkdir -p v4/out/evidence/phase4
make_one smooth "$ev/smooth/run"
make_one fixed "$fixed_run"
make_one fixture v4/fixtures/run-sample

# serve the repo, shoot each page at 1440 x 900 and 390 x 844, run the detector, stop the server
python3 -m http.server "$port" --bind 127.0.0.1 >/dev/null 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
sleep 1
for name in smooth fixed fixture; do
  url="http://127.0.0.1:$port/$ev/$name/index.html"
  rm -rf "$ev/$name/screenshots"
  (cd v4/frontend && node e2e/shoot-record.mjs "$url" "$repo/$ev/$name/screenshots") > "$ev/$name/checks.json"
  for size in 1440x900 390x844; do
    DO_NOT_TRACK=1 npx --yes impeccable@4.9.1 detect "$url" --viewport "$size" > "$ev/detector/record-$name-$size.txt" 2>&1 || true
  done
done
