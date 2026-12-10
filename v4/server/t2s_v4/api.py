"""V4 over HTTP: FastAPI on port 8769, routes under /api/v4/.

Every route translates its path, query and body into one service operation (t2s_v4.service.call) and returns that
operation's output, so REST, the CLI and MCP give the same answers. Misuse returns the service's error payload
{error: {code, message, valid_values?}} with a status from its code. v4/frontend/dist is served at / when built.

    cd backend && PYTHONPATH=../v4/server uv run --frozen python -m t2s_v4.api      (T2S_V4_PORT, default 8769)

Routes
    POST /api/v4/briefs/validate                                    validate_brief      body ValidateBriefIn
    POST /api/v4/runs                                               start_run           body StartRunIn
    GET  /api/v4/runs/{run_id}?since_seq=&wait_s=                   get_run (long-poll up to 30 s)
    GET  /api/v4/runs/{run_id}/compare                              compare_variants
    POST /api/v4/runs/{run_id}/variants                             generate_variants   body without run_id
    POST /api/v4/runs/{run_id}/proposals                            propose_layout      body without run_id
    GET  /api/v4/runs/{run_id}/variants/{variant_id}                get_variant (record, parts, envelope)
    GET  /api/v4/runs/{run_id}/variants/{variant_id}/steps          get_steps (recorded placement order, search)
    POST /api/v4/runs/{run_id}/variants/{variant_id}/certify        certify_layout
    GET  /api/v4/runs/{run_id}/variants/{variant_id}/checks/{check} explain_check
    GET  /api/v4/runs/{run_id}/variants/{variant_id}/outputs/{kind} get_outputs (writes bom.json once)
    POST /api/v4/runs/{run_id}/buildlog                             generate_build_log  body {out_dir?}
    POST /api/v4/parts                                              generate_part       body GeneratePartIn
    GET  /api/v4/catalog?category=&query=                           list_catalog (read-only)
    GET  /api/v4/packers?run_id=                                    list_packers (read-only: packers and evidence)
    POST /api/v4/packers/recommend                                  recommend_packers (read-only: which packers, why,
                                                                    and at most one question for the user)
    GET  /api/v4/runs/{run_id}/pipeline?variant_id=&detail=         get_pipeline (read-only: the six stages, prompt to
                                                                    build package, each check with its source)
    POST /api/v4/runs/{run_id}/structure                            check_structure  body {variant_id?, environment?, wait_s?, rerun?}
    GET  /api/v4/runs/{run_id}/structure?variant_id=&environment=   check_structure (the result or its progress)
    POST /api/v4/runs/{run_id}/limits                               attribute_constraints  body {wait_s?, rerun?}
    GET  /api/v4/runs/{run_id}/limits                               attribute_constraints (the result or its progress)
    POST /api/v4/runs/{run_id}/export                               export_package  body {variant_id?}
    POST /api/v4/runs/{run_id}/harness                              route_harness   body {variant_id?}
    POST /api/v4/briefs/check                                       check_design (read-only: the same stages for a
                                                                    brief before packing)
    POST /api/v4/call/{operation}                                   any operation by name, body = its input
    GET  /api/v4/files/{buildlogs|runs}/{path}                      a written file, read-only (the run record page
                                                                    and the run files it links to, so its relative
                                                                    links work when the app opens it)
    GET  /api/v4/runs?limit=20                                      recent runs, newest first (not logged)
    GET  /api/v4/activity?since_seq=&wait_s=&limit=200              the activity feed (t2s-activity/1), long-poll
    GET  /api/v4/runs/{run_id}/variants/{variant_id}/live?since_k=&wait_s=
                                                                    live packing lines (t2s-live-steps/1), long-poll
    GET  /api/v4/health                                             operations and labels (no engine call)

Every operation called here is logged in the activity feed as "rest", or as "browser" when the request carries the
header X-T2S-Client: browser; the browser's read-only calls (t2s_v4.activity.BROWSER_QUIET) are then not logged at
all, so its own polling never floods the feed. A `reason` in the body of POST /api/v4/call/{operation} goes to the feed.
"""
from __future__ import annotations

import contextvars
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Body, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ConfigDict, create_model

from . import contract as C
from . import paths

paths.ensure_import_paths()

from . import service  # noqa: E402

PORT = 8769
# T2S_V4_DIST serves another build (a demo's own, so a rebuild never changes what another running app serves)
DIST = Path(os.environ["T2S_V4_DIST"]) if os.environ.get("T2S_V4_DIST") else paths.V4_DIR / "frontend" / "dist"

STATUS = {"invalid_brief": 400, "invalid_argument": 400, "unsupported_brief": 422, "unknown_run": 404,
          "unknown_variant": 404, "unknown_check": 404, "unknown_part": 400, "not_ready": 409, "busy": 503, "not_applicable": 422,
          "internal": 500}


def _body_model(op: str, drop: tuple[str, ...]) -> type:
    """The operation's input model without the fields the path carries (strict, as the contract)."""
    in_model, _ = C.OPERATIONS[op]
    fields = {n: (f.annotation, f) for n, f in in_model.model_fields.items() if n not in drop}
    return create_model(f"{in_model.__name__}Body", __config__=ConfigDict(extra="forbid"), **fields)


GenerateVariantsBody = _body_model("generate_variants", ("run_id",))
ProposeLayoutBody = _body_model("propose_layout", ("run_id",))
GenerateBuildLogBody = _body_model("generate_build_log", ("run_id",))
CheckStructureBody = _body_model("check_structure", ("run_id",))
AttributeBody = _body_model("attribute_constraints", ("run_id",))
ExportBody = _body_model("export_package", ("run_id",))
HarnessBody = _body_model("route_harness", ("run_id",))


# Who is asking, for the activity feed: "browser" when the request says X-T2S-Client: browser, else "rest". Set per
# request by _ClientMiddleware; sync routes run in a worker thread with a copy of the request's context.
_VIA: contextvars.ContextVar[str] = contextvars.ContextVar("t2s_v4_via", default="rest")


class _ClientMiddleware:
    """Pure ASGI: read X-T2S-Client and set _VIA for the request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            client = dict(scope.get("headers") or []).get(b"x-t2s-client", b"").decode("latin-1").strip().lower()
            token = _VIA.set("browser" if client == "browser" else "rest")
            try:
                await self.app(scope, receive, send)
            finally:
                _VIA.reset(token)
            return
        await self.app(scope, receive, send)


def _answer(name: str, args: dict[str, Any]) -> JSONResponse | dict:
    out = service.call(name, {k: v for k, v in args.items() if v is not None}, via=_VIA.get())
    if "error" in out:
        return JSONResponse(out, status_code=STATUS.get(out["error"]["code"], 400))
    return out


@asynccontextmanager
async def _lifespan(app: FastAPI):
    yield
    from .engine import pool
    pool.shutdown(kill=True)


app = FastAPI(title="T2S V4", version="3b", lifespan=_lifespan,
              description="Mission brief to certified CubeSat layout. Conceptual design only, not flight-qualified.")


app.add_middleware(_ClientMiddleware)


# Hosted (T2S_V4_HOSTED=1, deploy/start-hosted.sh) the REST API has no sign-in, so it answers reads only. The page's
# one write (its run record) and certify (the gate recomputed, nothing changed) stay open; runs start from Claude.
_HOSTED_POSTS = ("/buildlog", "/certify")


class _ReadOnlyWhenHosted:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope.get("type") == "http" and os.environ.get("T2S_V4_HOSTED") == "1"
                and scope.get("method") not in ("GET", "HEAD", "OPTIONS")
                and not str(scope.get("path", "")).endswith(_HOSTED_POSTS)):
            payload = C.ErrorPayload(error=C.ApiError(
                code="not_applicable", message="This server's REST API is read-only; start runs from your agent "
                                               "through the t2s-v4 connector."))
            await JSONResponse(payload.model_dump(mode="json", exclude_none=True), status_code=405)(scope, receive, send)
            return
        await self.app(scope, receive, send)


app.add_middleware(_ReadOnlyWhenHosted)


@app.exception_handler(RequestValidationError)
async def _invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
    e = exc.errors()[0] if exc.errors() else {"loc": (), "msg": "invalid request"}
    loc = ".".join(str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path")) or "request"
    payload = C.ErrorPayload(error=C.ApiError(code="invalid_argument", message=f"{loc} is not valid ({e['msg']})."))
    return JSONResponse(payload.model_dump(mode="json", exclude_none=True), status_code=400)


# ============================================================================================ routes
@app.get("/api/v4/health")
def health() -> dict:
    return {"ok": True, "operations": sorted(service.FUNCTIONS), "labels": list(C.HONESTY_LABELS),
            "contract": C.CONTRACT_VERSION}


@app.post("/api/v4/briefs/validate", response_model=C.ValidateBriefOut)
def validate_brief(body: C.ValidateBriefIn):
    return _answer("validate_brief", body.model_dump(mode="json"))


@app.post("/api/v4/runs", response_model=C.StartRunOut)
def start_run(body: C.StartRunIn):
    return _answer("start_run", body.model_dump(mode="json"))


@app.get("/api/v4/runs/{run_id}", response_model=C.GetRunOut)
def get_run(run_id: str, since_seq: int | None = None, wait_s: float = 0.0):
    return _answer("get_run", {"run_id": run_id, "since_seq": since_seq, "wait_s": wait_s})


@app.get("/api/v4/runs/{run_id}/compare", response_model=C.CompareVariantsOut)
def compare_variants(run_id: str):
    return _answer("compare_variants", {"run_id": run_id})


@app.post("/api/v4/runs/{run_id}/variants", response_model=C.GenerateVariantsOut)
def generate_variants(run_id: str, body: GenerateVariantsBody):  # type: ignore[valid-type]
    return _answer("generate_variants", {"run_id": run_id, **body.model_dump(mode="json")})


@app.post("/api/v4/runs/{run_id}/proposals", response_model=C.ProposeLayoutOut)
def propose_layout(run_id: str, body: ProposeLayoutBody):  # type: ignore[valid-type]
    return _answer("propose_layout", {"run_id": run_id, **body.model_dump(mode="json")})


@app.get("/api/v4/runs/{run_id}/variants/{variant_id}", response_model=C.GetVariantOut)
def get_variant(run_id: str, variant_id: str):
    return _answer("get_variant", {"run_id": run_id, "variant_id": variant_id})


@app.get("/api/v4/runs/{run_id}/variants/{variant_id}/steps", response_model=C.GetStepsOut)
def get_steps(run_id: str, variant_id: str):
    return _answer("get_steps", {"run_id": run_id, "variant_id": variant_id})


@app.post("/api/v4/runs/{run_id}/variants/{variant_id}/certify", response_model=C.CertifyLayoutOut)
def certify_layout(run_id: str, variant_id: str):
    return _answer("certify_layout", {"run_id": run_id, "variant_id": variant_id})


@app.get("/api/v4/runs/{run_id}/variants/{variant_id}/checks/{check}", response_model=C.ExplainCheckOut)
def explain_check(run_id: str, variant_id: str, check: str):
    return _answer("explain_check", {"run_id": run_id, "variant_id": variant_id, "check": check})


@app.get("/api/v4/runs/{run_id}/variants/{variant_id}/outputs/{kind}", response_model=C.GetOutputsOut)
def get_outputs(run_id: str, variant_id: str, kind: str):
    return _answer("get_outputs", {"run_id": run_id, "variant_id": variant_id, "kind": kind})


@app.post("/api/v4/runs/{run_id}/buildlog", response_model=C.GenerateBuildLogOut)
def generate_build_log(run_id: str, body: GenerateBuildLogBody | None = None):  # type: ignore[valid-type]
    return _answer("generate_build_log", {"run_id": run_id, **(body.model_dump(mode="json") if body else {})})


@app.post("/api/v4/parts", response_model=C.GeneratePartOut)
def generate_part(body: C.GeneratePartIn):
    return _answer("generate_part", body.model_dump(mode="json"))


@app.get("/api/v4/packers", response_model=C.ListPackersOut)
def list_packers(run_id: str | None = None):
    return _answer("list_packers", {"run_id": run_id})


@app.post("/api/v4/packers/recommend", response_model=C.RecommendPackersOut)
def recommend_packers(body: C.RecommendPackersIn):
    return _answer("recommend_packers", body.model_dump(mode="json", exclude_defaults=True))


@app.get("/api/v4/runs/{run_id}/pipeline", response_model=C.GetPipelineOut)
def get_pipeline(run_id: str, variant_id: str | None = None, detail: Literal["full", "summary"] = "full"):
    return _answer("get_pipeline", {"run_id": run_id, "variant_id": variant_id, "detail": detail})


@app.post("/api/v4/runs/{run_id}/structure", response_model=C.CheckStructureOut)
def check_structure(run_id: str, body: CheckStructureBody | None = None):  # type: ignore[valid-type]
    args = body.model_dump(mode="json", exclude_defaults=True) if body else {}
    return _answer("check_structure", {**args, "run_id": run_id})


@app.get("/api/v4/runs/{run_id}/structure", response_model=C.CheckStructureOut)
def get_structure(run_id: str, variant_id: str | None = None, environment: C.LaunchEnvironment = "gevs"):
    """The stored result or the progress; starts the check when this layout has none (as the POST does)."""
    return _answer("check_structure", {"run_id": run_id, "variant_id": variant_id, "environment": environment})


@app.post("/api/v4/runs/{run_id}/limits", response_model=C.AttributeConstraintsOut)
def attribute_constraints(run_id: str, body: AttributeBody | None = None):  # type: ignore[valid-type]
    args = body.model_dump(mode="json", exclude_defaults=True) if body else {}
    return _answer("attribute_constraints", {**args, "run_id": run_id})


@app.get("/api/v4/runs/{run_id}/limits", response_model=C.AttributeConstraintsOut)
def get_limits(run_id: str):
    """The stored result or its progress; starts the measurement when the run has none (as the POST does)."""
    return _answer("attribute_constraints", {"run_id": run_id})


@app.post("/api/v4/runs/{run_id}/export", response_model=C.ExportPackageOut)
def export_package(run_id: str, body: ExportBody | None = None):  # type: ignore[valid-type]
    args = body.model_dump(mode="json", exclude_defaults=True) if body else {}
    return _answer("export_package", {**args, "run_id": run_id})


@app.post("/api/v4/runs/{run_id}/harness", response_model=C.RouteHarnessOut)
def route_harness(run_id: str, body: HarnessBody | None = None):  # type: ignore[valid-type]
    args = body.model_dump(mode="json", exclude_defaults=True) if body else {}
    return _answer("route_harness", {**args, "run_id": run_id})


@app.post("/api/v4/briefs/check", response_model=C.GetPipelineOut)
def check_design(body: C.CheckDesignIn):
    return _answer("check_design", body.model_dump(mode="json", exclude_defaults=True))


@app.get("/api/v4/catalog", response_model=C.ListCatalogOut)
def list_catalog(category: str | None = None, query: str | None = None):
    return _answer("list_catalog", {"category": category, "query": query})


@app.api_route("/api/v4/files/{area}/{rel_path:path}", methods=["GET", "HEAD"])
def written_file(area: Literal["buildlogs", "runs"], rel_path: str):
    """A file V4 wrote under <V4 data>/buildlogs or <V4 data>/runs, read-only. The run record page sits at
    buildlogs/<run_id>/index.html and links to run files as ../../runs/<run_id>/..., so serving both folders side by
    side keeps those links working. Nothing outside the two folders is reachable."""
    root = (paths.data_dir() / area).resolve()
    try:
        target = (root / rel_path).resolve()
    except (OSError, ValueError):
        target = None
    if target is None or root not in target.parents or not target.is_file():
        return JSONResponse({"error": {"code": "not_found", "message": f"No written file {area}/{rel_path}."}},
                            status_code=404)
    return FileResponse(target)


@app.get("/api/v4/runs", response_model=C.RunsOut)
def list_runs(limit: int = Query(20, ge=1, le=200)):
    """Recent runs for the waiting screen: run_id, title, status, started_at, form_factor, newest first."""
    return JSONResponse(service.read_runs(limit))


@app.get("/api/v4/activity", response_model=C.ActivityOut)
def get_activity(since_seq: int | None = Query(None, ge=0), wait_s: float = Query(0.0, ge=0, le=30),
                 limit: int = Query(200, ge=1, le=1000)):
    """The activity feed: lines with seq > since_seq (long-poll up to wait_s while none), or the last `limit` lines.
    The lines are served as written (the model documents them; one odd line never fails the whole answer)."""
    return JSONResponse(service.read_activity(since_seq, wait_s, limit))


@app.get("/api/v4/runs/{run_id}/variants/{variant_id}/live", response_model=C.LiveOut)
def get_live(run_id: str, variant_id: str, since_k: int = Query(0, ge=0), wait_s: float = Query(0.0, ge=0, le=30)):
    """The best layout so far while a variant packs: lines with k > since_k, and done once the variant is final."""
    try:
        return JSONResponse(service.read_live(run_id, variant_id, since_k, wait_s))
    except service.ServiceError as exc:
        out = exc.payload().model_dump(mode="json", exclude_none=True)
        return JSONResponse(out, status_code=STATUS.get(out["error"]["code"], 400))


@app.post("/api/v4/call/{operation}")
def call(operation: str, body: dict[str, Any] = Body(default_factory=dict)):
    return _answer(operation, body)


if DIST.is_dir():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")


def main() -> None:
    import uvicorn
    uvicorn.run(app, host=os.environ.get("T2S_V4_HOST", "127.0.0.1"), port=int(os.environ.get("T2S_V4_PORT", PORT)),
                log_level="info")


if __name__ == "__main__":
    main()
