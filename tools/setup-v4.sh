#!/usr/bin/env bash
# setup-v4.sh: set up T2S V4 (its CLI, MCP server and Run screen) in this folder, for another team's agent or a new
# teammate. docs/USE-FROM-YOUR-AGENT.md explains what to do next.
#
# Everything goes inside this repository; nothing is installed system-wide and nothing is written to your profile.
# tools/env.sh keeps uv's cache and Pythons, and npm's cache, under tools/. The Python packages come from the frozen
# lockfile backend/uv.lock, the UI's packages from v4/frontend/package-lock.json. Run it again at any time: what is in
# place is kept, so a second run takes seconds.
#
#   uv      tools/uv from github.com/astral-sh/uv, checked against its SHA-256 (macOS on Apple silicon), unless this
#           folder has it already; elsewhere the uv on your PATH (install it from https://docs.astral.sh/uv/)
#   Python  CPython 3.14.8 through uv into tools/python, and backend/.venv from backend/uv.lock (about 1 GB)
#   UI      v4/frontend/dist, only when npm is on your PATH (optional; the CLI and MCP server do not need it)
#   CAD     v4/cad/.venv for generate_part, only with --with-cad (build123d, about 1 GB more)
#
# Usage: bash tools/setup-v4.sh [--with-cad] [--no-ui]
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$PWD"
. tools/env.sh

WITH_CAD=0
UI=1
for a in "$@"; do
  case "$a" in
    --with-cad) WITH_CAD=1 ;;
    --no-ui) UI=0 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "Unknown option $a. Use --with-cad, --no-ui or --help."; exit 2 ;;
  esac
done

stop() {
  echo
  echo "Setup stopped at the step above. Fix what it says, then run bash tools/setup-v4.sh again: it keeps what is done."
  exit 1
}

say() { printf '\n== %s\n' "$1"; }

say "T2S V4 setup in $REPO"

# ---------------------------------------------------------------------------------------------------------- uv
UV_URL=https://github.com/astral-sh/uv/releases/download/0.12.23/uv-aarch64-apple-darwin.tar.gz
UV_SHA=50487ae565ccd96e499056b4674d438f4c53170202617b4c759defe0c6a1b544   # tools/toolchain.lock.json, uv-osx-arm64
if [ ! -x tools/uv/uv ] && [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ]; then
  say "uv 0.12.23 into tools/uv (17 MB, checked against its SHA-256)"
  mkdir -p tools/downloads tools/uv
  f=tools/downloads/uv-aarch64-apple-darwin.tar.gz
  if [ ! -f "$f" ] || [ "$(shasum -a 256 "$f" | cut -d' ' -f1)" != "$UV_SHA" ]; then
    curl -fL --retry 2 --proto =https --proto-redir =https -o "$f.part" "$UV_URL" || { rm -f "$f.part"; stop; }
    if [ "$(shasum -a 256 "$f.part" | cut -d' ' -f1)" != "$UV_SHA" ]; then
      rm -f "$f.part"
      echo "The download is not the recorded file (its SHA-256 differs), so it was not used."
      stop
    fi
    mv -f "$f.part" "$f"
  fi
  tar -xzf "$f" -C tools/uv --strip-components=1 || stop
fi
if ! command -v uv >/dev/null; then
  echo "uv was not found. On this system, install it from https://docs.astral.sh/uv/ and run this again."
  stop
fi
echo "Using $(uv --version) from $(command -v uv)"

# ------------------------------------------------------------------------------------------------------ Python
say "Python 3.14.8 and the packages of backend/uv.lock (the first run downloads about 1 GB)"
(
  cd backend
  uv python install 3.14.8
  uv sync --frozen
) || stop

say "Checking that V4 loads and reads a brief"
(
  cd backend
  PYTHONPATH="$REPO/v4/server:$REPO:$REPO/backend/src" uv run --quiet --frozen python - <<'PY'
from t2s_v4 import service
out = service.call("validate_brief", {"brief": "benchmarks/briefs/custom-container-uav-avionics-bay.json"})
assert out.get("ok"), out
print("V4 loads.", out.get("packs_in", ""))
PY
) || stop

mkdir -p v4/data/user-parts      # where other teams copy their STL parts (git-ignored, inside the clone)

# ---------------------------------------------------------------------------------------------------------- CAD
if [ $WITH_CAD -eq 1 ]; then
  say "The CAD sandbox for generate_part (v4/cad, Python 3.13 and build123d)"
  (cd v4/cad && uv python install 3.13 && uv sync --frozen) || stop
else
  echo
  echo "Skipped the CAD sandbox (only generate_part needs it). Add --with-cad to set it up."
fi

# ----------------------------------------------------------------------------------------------------------- UI
if [ $UI -eq 1 ] && command -v npm >/dev/null; then
  say "The Run screen (v4/frontend) with $(command -v npm), Node.js $(node --version)"
  (
    cd v4/frontend
    lock_sha="$(shasum -a 256 package-lock.json | cut -d' ' -f1)"
    if [ -f node_modules/.t2s-lock-sha256 ] && [ "$(cat node_modules/.t2s-lock-sha256)" = "$lock_sha" ]; then
      echo "node_modules matches package-lock.json, kept."
    else
      npm ci --no-audit --no-fund
      echo "$lock_sha" > node_modules/.t2s-lock-sha256
    fi
    npm run build
  ) || stop
elif [ $UI -eq 1 ]; then
  echo
  echo "Skipped the Run screen because npm is not on your PATH. The CLI and the MCP server work without it."
fi

# ---------------------------------------------------------------------------------------------------------- done
cat <<EOF

Setup done. Next, give your Claude Code the T2S tools (docs/USE-FROM-YOUR-AGENT.md has the details):

  claude mcp add --scope user t2s-v4 -- bash "$REPO/v4/t2s4-mcp"
  claude mcp list                       # t2s-v4 should show as connected

Or try it from the terminal first:

  bash v4/t2s4 run benchmarks/briefs/custom-container-uav-avionics-bay.json

Every result is a concept-level design from published data, never flight-qualified.
EOF
