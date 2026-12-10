"""The V4 service layer: the 3b operations and the Phase 4 build log as plain functions (contract models in and out).

    validate_brief(ValidateBriefIn) -> ValidateBriefOut
    start_run(StartRunIn) -> StartRunOut
    generate_variants(GenerateVariantsIn) -> GenerateVariantsOut
    propose_layout(ProposeLayoutIn) -> ProposeLayoutOut
    certify_layout(CertifyLayoutIn) -> CertifyLayoutOut
    compare_variants(CompareVariantsIn) -> CompareVariantsOut
    explain_check(ExplainCheckIn) -> ExplainCheckOut
    get_run(GetRunIn) -> GetRunOut
    get_outputs(GetOutputsIn) -> GetOutputsOut
    get_variant(GetVariantIn) -> GetVariantOut          (read-only: record, parts and envelope for drawing)
    get_steps(GetStepsIn) -> GetStepsOut | GetStepsViewOut   (read-only: recorded placement order and search improvements;
                                                             the whole record, or a summary or page for an agent)
    generate_build_log(GenerateBuildLogIn) -> GenerateBuildLogOut   (Phase 4)
    generate_part(GeneratePartIn) -> GeneratePartOut    (Phase 5: sandboxed build123d script -> checked part)
    list_catalog(ListCatalogIn) -> ListCatalogOut       (read-only: Builder catalog parts a brief can name)
    list_packers(ListPackersIn) -> ListPackersOut | ListPackersSummaryOut   (read-only: the packers,
                                                        their benchmark evidence, the default)
    recommend_packers(RecommendPackersIn) -> RecommendPackersOut   (read-only: which packers to run for a brief or
                                                        after a run, the evidence, and at most one question)
    get_pipeline(GetPipelineIn) -> GetPipelineOut       (read-only: the team's six stages for a run, from the prompt
                                                        to the build package, each check with its source)
    check_design(CheckDesignIn) -> GetPipelineOut       (read-only: the same stages for a brief before packing:
                                                        requirements, subsystems, power, link, thermal, orbit)

Not operations (they watch the operations, for the browser's live screen): read_activity (the activity feed,
t2s-activity/1), read_live (a variant's live packing lines, t2s-live-steps/1) and read_runs (recent runs).

Misuse raises ServiceError. `call(name, args, via=..., reason=...)` is what REST, the CLI and MCP use: a JSON-ready
dict in, the output model's dict or {error: {code, message, valid_values?}} out. With `via` (mcp, cli, rest or
browser) the call is also logged in the activity feed (t2s_v4.activity, <V4 data>/activity.jsonl), with the caller's
optional `reason`; a `reason` key in args is taken out of them for the operations that accept one.
"""
from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from .. import activity
from ..contract import OPERATIONS, ApiError, ErrorPayload
from .core import (certify_layout, compare_variants, explain_check, generate_build_log, generate_variants,
                   get_outputs, get_run, get_steps, get_variant, job_status, propose_layout, start_run,
                   validate_brief, wait_job)
from .catalog import list_catalog
from .packers import list_packers, recommend_packers
from .errors import ServiceError
from .live import read_live, read_runs
from .partgen import generate_part
from .pipeline import check_design, get_pipeline
from .structure import check_structure
from .attribution import attribute_constraints
from .harness import route_harness
from .export import export_package
from .sentence import read_sentence
from .v6tools import (check_battery, check_orbit_life, check_power, check_radiation, check_thermal,
                      get_design, start_design, what_would_work)

read_activity = activity.read      # GET /api/v4/activity (t2s-activity/1)

FUNCTIONS = {
    "validate_brief": validate_brief, "start_run": start_run, "generate_variants": generate_variants,
    "propose_layout": propose_layout, "certify_layout": certify_layout, "compare_variants": compare_variants,
    "explain_check": explain_check, "get_run": get_run, "get_outputs": get_outputs, "get_variant": get_variant,
    "generate_build_log": generate_build_log, "list_catalog": list_catalog,
}
FUNCTIONS["generate_part"] = generate_part
FUNCTIONS["get_steps"] = get_steps
FUNCTIONS["list_packers"] = list_packers
FUNCTIONS["recommend_packers"] = recommend_packers
FUNCTIONS["get_pipeline"] = get_pipeline
FUNCTIONS["check_design"] = check_design
FUNCTIONS["check_structure"] = check_structure
FUNCTIONS["attribute_constraints"] = attribute_constraints
FUNCTIONS["route_harness"] = route_harness
FUNCTIONS["export_package"] = export_package
FUNCTIONS["read_sentence"] = read_sentence
from . import v6tools as _v6tools
_v6tools.ensure_library()
for _f in (check_power, check_battery, check_thermal, check_orbit_life, check_radiation, what_would_work,
           start_design, get_design):
    FUNCTIONS[_f.__name__] = _f
assert set(FUNCTIONS) == set(OPERATIONS)


def call(name: str, args: dict[str, Any] | None = None, *, via: str | None = None, reason: str | None = None) -> dict:
    """Run one operation by name. Never raises for misuse: returns the error payload instead. `via` names the caller
    for the activity feed (None: not logged); `reason` is the caller's sentence on why, shown there only."""
    args = dict(args or {})
    if name in activity.REASON_OPS and "reason" in args:
        given = args.pop("reason")
        if reason is None and isinstance(given, str):
            reason = given
    return activity.logged(name, args, via, reason, lambda: _call(name, args))


def _call(name: str, args: dict[str, Any]) -> dict:
    if name not in FUNCTIONS:
        return ErrorPayload(error=ApiError(code="invalid_argument", message=f"There is no operation {name!r}.",
                                           valid_values=sorted(FUNCTIONS))).model_dump(mode="json", exclude_none=True)
    in_model, _ = OPERATIONS[name]
    try:
        inp = in_model.model_validate(args or {})
    except ValidationError as exc:
        e = exc.errors()[0]
        loc = ".".join(str(x) for x in e["loc"]) or name
        return ErrorPayload(error=ApiError(code="invalid_argument", message=f"{loc} is not valid ({e['msg']}).")
                            ).model_dump(mode="json", exclude_none=True)
    try:
        return FUNCTIONS[name](inp).model_dump(mode="json")
    except ServiceError as exc:
        return exc.payload().model_dump(mode="json", exclude_none=True)
    except Exception as exc:  # noqa: BLE001 - a bug: say what broke
        return ErrorPayload(error=ApiError(code="internal", message=f"{type(exc).__name__}: {exc}")
                            ).model_dump(mode="json", exclude_none=True)


__all__ = ["FUNCTIONS", "ServiceError", "call", "job_status", "read_activity", "read_live", "read_runs", "wait_job",
           *FUNCTIONS]
