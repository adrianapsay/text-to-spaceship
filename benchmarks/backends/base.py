"""The backend interface: anything that turns a brief into checked results (V3 over HTTP today, V4 later).

A backend reports checks; it never decides "certified" itself. The runner (benchmarks/runner.py) applies the same
hard gate to every backend: every check passes, the checks it requires are present, no error, nothing unsupported.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Protocol, runtime_checkable

from ..brief import Brief

# Check names the runner understands. A backend may add its own; these carry fixed meanings across backends.
LAYOUT_VALIDATED = "layout_validated"            # Stage 2 VALIDATED (ENGINEERING-CONSTRAINED), for the current inputs
ENGINEERING_VIOLATIONS = "engineering_violations"  # no engineering (Stage 2) violations on that layout
ALL_PARTS_PLACED = "all_parts_placed"            # the layout holds every part that was sent to it
BUILDER_CHECKS = "builder_checks"                # no Builder compatibility check is "incompatible"
BUILDER_HARD_CHECKS = "builder_hard_checks"      # the Builder lists no hard failure for the chosen size
FORM_FACTOR = "form_factor"                      # the design is the size the brief asks for
CONTAINER = "container"                          # packed in the brief's custom container (a plain box, not a CubeSat)
REQUIRED_PARTS = "required_parts"                # every required part is in the design, in the asked quantity
REQUIRED_PARTS_SENT = "required_parts_sent"      # every required part reached the layout (packed, external or frame)
SEND_TO_LAYOUT = "send_to_layout"                # the design could be handed to the packer
PART_GEOMETRY_KNOWN = "part_geometry_known"      # every packed part has a published size (no placeholder shapes)
MAX_MASS = "max_mass_kg"
COM_OFFSET = "com_offset_max_mm"
MIN_CLEARANCE = "min_clearance_mm"
REQUIRED_SUBSYSTEMS = "required_subsystems"


@dataclass
class CheckResult:
    """One check. conclusive=False marks a failure that says "could not be checked" rather than "no" (a step that
    did not run, a value the backend cannot compute, a search that found nothing in its time). An inconclusive
    failure still blocks certification, but it never counts as a correct rejection of an infeasible brief."""
    check: str
    passed: bool
    detail: str = ""
    measured: Any = None
    limit: Any = None
    conclusive: bool = True
    inconclusive_reason: str | None = None     # a few words on why it is not a "no", e.g. "search found none"
    applies: bool = True                       # False: the check measured nothing here (never blocks, never counted)

    def to_json(self) -> dict:
        out = {k: v for k, v in asdict(self).items()
               if v is not None and v != "" and k not in ("conclusive", "applies")}
        out |= {"check": self.check, "passed": self.passed}
        if not self.conclusive:
            out["conclusive"] = False
        if not self.applies:
            out["applies"] = False
        return out


@dataclass
class Outcome:
    """What one backend run of one brief produced. The runner derives certified / rejected from this."""
    checks: list[CheckResult] = field(default_factory=list)
    iterations: int = 0
    model: str = ""
    tokens: int = 0
    cost_usd: float = 0.0
    unsupported_reason: str | None = None     # the backend cannot express this brief (not a design failure)
    error: str | None = None                  # the run broke (app down, timeout, crash): no verdict
    info: dict = field(default_factory=dict)  # ids, measured values and notes for the record


class BriefTimeout(Exception):
    """Raised by a backend when the per-brief deadline passes between steps."""


@runtime_checkable
class Backend(Protocol):
    name: str
    version: str
    model: str

    def describe(self) -> dict:
        """Settings and versions to store with the results (for replicable runs)."""
        ...

    def run_brief(self, brief: Brief, deadline: float | None) -> Outcome:
        """Run one brief. deadline is a time.monotonic() value; raise BriefTimeout when it has passed."""
        ...
