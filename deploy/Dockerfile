# The T2S engine for the web: the t2s-v4 MCP server over HTTP (for the claude.ai connector) and the REST API (for the
# page on Vercel), one container with a disk for runs. Build from the repo root:
#     docker build -f deploy/Dockerfile -t t2s-engine .
# Not built or run yet (2026-12-07): see deploy/README.md for what is untested.
FROM python:3.14-slim-bookworm

# CalculiX for the bracket check (V3 looks for tools/ccx/bin/ccx); OpenGL libraries for the mesh tools
RUN apt-get update \
 && apt-get install -y --no-install-recommends calculix-ccx libgl1 libglu1-mesa libgomp1 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_PYTHON_PREFERENCE=only-system UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY backend/pyproject.toml backend/uv.lock backend/
RUN cd backend && uv sync --frozen --no-install-project --no-dev

COPY backend backend
COPY v4 v4
COPY v6 v6
COPY benchmarks benchmarks
COPY data data
COPY deploy deploy
RUN mkdir -p tools/ccx/bin && ln -s /usr/bin/ccx tools/ccx/bin/ccx \
 && rm -rf v4/data v6/data

ENV PYTHONPATH=/app/v6/server:/app/v4/server:/app:/app/backend/src \
    T2S_V4_DATA=/data/v4 \
    T2S_V4_HOSTED=1 \
    T2S_V4_WORKERS=2 \
    PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8770 8769
CMD ["/app/deploy/start-hosted.sh"]
