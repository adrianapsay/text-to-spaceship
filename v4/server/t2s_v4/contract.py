"""The V4 contract: pydantic models for every service operation, the run record, events, variants and the BOM.

Every V4 piece codes against this file: the service layer (`t2s_v4.service`), REST (`/api/v4/...`), the CLI
(`t2s4 <command> --json`), the MCP server (`t2s-v4`), the Run screen and `benchmarks/backends/v4.py`. The decisions
behind it are in docs/agent/03-v4-spec.md (sections 2 to 4); where this file and the spec disagree, the spec wins and
this file is the bug.

Conventions
- Units sit in field names (`_mm`, `_kg`, `_s`, `_pct`, `_evals`). The failure payload is the one exception the spec
  fixes: `measured` and `limit` with a separate `unit`.
- Coordinates are millimetres in the envelope frame V3 uses: the origin is the envelope centre, so a 3U layout lives
  in x, y in [-50, 50] and z in [-170.25, 170.25] (`Envelope.lo_mm`, `Envelope.hi_mm`). A custom container (form
  factor "custom", from the brief's `container`) uses the same frame: origin at its centre, the inside spanning
  -inner_mm/2 to +inner_mm/2.
- A pose is V3's `(part_id, orient, t)`: `orient` indexes the 24-entry `t2s.core.rotations.ROTATIONS` (0 is the
  identity) and `position_mm` is the translation applied after rotating the part about its file origin.
- Part ids. `catalog_id` is the Builder catalog id. `part_id` names one physical unit in a layout: the catalog id
  itself when the brief asks for one, `<catalog_id>.<n>` (n from 1) when it asks for several (`instance_id`).
  The exception is `PartQty` in `propose_layout`, whose `part_id` is a catalog id with a quantity.
- Certified means every hard check passed, decided only by `benchmarks.runner.score()` (spec section 4, "One gate").
  The validators below only refuse records that contradict themselves; they never decide a verdict.
- Everything here is concept-level. Nothing in a record may call a layout flight-ready or flight-qualified.
"""
from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

CONTRACT_VERSION = "t2s-v4-contract/1"
RUN_FORMAT = "t2s-run/1"

# ============================================================================================ vocabulary
# The V3 packers V4 can run (bench/variants.run_variant with the box decoder; t2s_v4.packers says why the others, V5m,
# V7 and CP-SAT, cannot). V1 and V4 are the default pair (service.core.DEFAULT_PACKERS).
Packer = Literal["V1", "V2", "V3", "V4", "V5", "V6", "V9"]
PACKERS: tuple[str, ...] = ("V1", "V2", "V3", "V4", "V5", "V6", "V9")
VariantSource = Literal["V1", "V2", "V3", "V4", "V5", "V6", "V9", "proposed"]   # a packer, or propose_layout
# Sizes V3's packer has an envelope for (1U to 2U: unsupported), or "custom": the brief's own container, a plain
# rectangular box that is not a CubeSat (engine/container.py).
FormFactor = Literal["3U", "6U", "12U", "custom"]
CUSTOM = "custom"
Feedback = Literal["structured", "plain"]
Level = Literal["G0", "G1", "G2", "G3", "G4", "OVERLAP", "INDETERMINATE"]   # collision/validate.py ladder
Axis = Literal["+x", "-x", "+y", "-y", "+z", "-z"]
Verdict = Literal["certified", "not_certified", "no_certified_layout", "not_checked_yet"]
RunStatus = Literal["queued", "running", "done", "failed"]
VariantStatus = Literal["queued", "packing", "certifying", "done", "timed_out", "failed"]
PartRole = Literal["packed", "external", "frame"]
PartShape = Literal["cad", "idealized_box"]       # idealized_box: IDEALIZED, "simplified shape" (catalog dims_mm)
OutputKind = Literal["bom"]                       # later "hardware", "drawings"
Subsystem = Literal["payload", "adcs", "power", "comms", "obc", "gnss", "propulsion", "structure"]
# Where a part in a run came from: the brief itself; V3's Builder engine, which the rules proposer calls in process to
# fill a subsystem the brief requires but names no part for (or the frame); V4's default frame for the size; a
# proposer's own addition through propose_layout (a part, or units beyond the brief's quantity, the brief never asked
# for); or the brief's own user part (an STL mesh with a mass the user gives).
PartSource = Literal["brief", "builder", "default", "proposed", "user"]
BRIEF_OWN_SOURCES = ("brief", "user")   # parts every design for the brief must carry

# Check names. The first block mirrors benchmarks/backends/base.py (tests assert they match); M for a brief is
# benchmarks.runner.required_checks(brief) + ENGINEERING_VIOLATIONS + ALL_PARTS_PLACED.
LAYOUT_VALIDATED = "layout_validated"
FORM_FACTOR = "form_factor"
CONTAINER = "container"
REQUIRED_PARTS = "required_parts"
REQUIRED_SUBSYSTEMS = "required_subsystems"
MAX_MASS = "max_mass_kg"
COM_OFFSET = "com_offset_max_mm"
MIN_CLEARANCE = "min_clearance_mm"
ENGINEERING_VIOLATIONS = "engineering_violations"
ALL_PARTS_PLACED = "all_parts_placed"
CHECK_NAMES = (LAYOUT_VALIDATED, FORM_FACTOR, CONTAINER, REQUIRED_PARTS, REQUIRED_SUBSYSTEMS, MAX_MASS, COM_OFFSET,
               MIN_CLEARANCE, ENGINEERING_VIOLATIONS, ALL_PARTS_PLACED)
# What people read for each check: the story, the run record and the run's verdict reason use these names, never
# the ids (frontend model.ts CHECK_LABEL says the same).
CHECK_LABEL = {
    LAYOUT_VALIDATED: "Layout check", FORM_FACTOR: "Size", CONTAINER: "Custom container",
    REQUIRED_PARTS: "Required parts", REQUIRED_SUBSYSTEMS: "Required subsystems", MAX_MASS: "Total mass",
    COM_OFFSET: "Centre of mass distance (brief)", MIN_CLEARANCE: "Smallest gap",
    ENGINEERING_VIOLATIONS: "Engineering rules", ALL_PARTS_PLACED: "All parts placed",
}


def check_label(check: str) -> str:
    return CHECK_LABEL.get(check, check.replace("_", " "))


def check_ids_to_labels(text: str) -> str:
    """Check ids inside a sentence ("failed most often were layout_validated (6 of 6)") read as their labels, for
    records written before the verdict reason used labels."""
    names = sorted((n for n in CHECK_LABEL if "_" in n), key=len, reverse=True)   # "container" is also a word

    def label(m: re.Match) -> str:
        w = CHECK_LABEL[m.group(1)]
        return w[:1].lower() + w[1:]       # inside a sentence: "were layout check (6 of 6)"
    return re.sub(r"(?<![\w./])(" + "|".join(names) + r")(?!\w|\.\w)", label, text)


# Labels the UI, CLI and records show by their exact names (spec section 6).
HONESTY_LABELS = ("Conceptual design only", "not flight-qualified")
NOT_CHECKED_YET_BASE = ("Launch loads and vibration", "Thermal", "Power over an orbit", "Pointing",
                        "Harness routing", "Fields of view", "Insertion order")
# The same for a custom container, which need not fly in orbit (a UAV bay, a lab box).
CUSTOM_NOT_CHECKED_YET_BASE = ("Loads and vibration", "Thermal", "Power", "Harness routing", "Fields of view",
                               "Insertion order")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


Finite = Annotated[float, Field(allow_inf_nan=False)]
Vec3 = Annotated[list[Finite], Field(min_length=3, max_length=3, description="x, y, z")]
# Largest |coordinate| a proposed pose may use, mm: half the largest custom container side (20 m, t2s-brief/1
# CONTAINER_MAX_MM), so a layout beyond it is a typo, not a layout. The certifier still checks containment itself.
POSITION_LIMIT_MM = 10_000.0
# strict: a number only (true, "12" and the like are refused, never read as 1 or 12)
PositionMm = Annotated[float, Field(ge=-POSITION_LIMIT_MM, le=POSITION_LIMIT_MM, allow_inf_nan=False, strict=True)]
PosVec3 = Annotated[list[PositionMm], Field(min_length=3, max_length=3,
                                            description="x, y, z in mm from the envelope centre (|v| <= 10000).")]
# Upper bounds on run limits, so one call cannot hold the worker pool for hours (hard limit 2).
MAX_BUDGET_EVALS = 50_000
MAX_WALL_LIMIT_S = 600.0
Orient = Annotated[int, Field(ge=0, le=23, strict=True,
                              description="Index into t2s.core.rotations.ROTATIONS (0 = identity).")]
Number = float | int
Measured = Number | str | bool | None


def duplicate_ids(ids: list[str]) -> list[str]:
    """The ids that occur more than once, in first-seen order."""
    seen: set[str] = set()
    dup: dict[str, None] = {}
    for i in ids:
        if i in seen:
            dup[i] = None
        seen.add(i)
    return list(dup)


def check_unique_part_ids(parts: list[RunPart]) -> list[RunPart]:
    """Refuse a part list that names one physical unit twice (a duplicate would let a missing part pass the
    name-based checks). Used by RunRecord, by every variant's parts.json and by get_variant."""
    dup = duplicate_ids([p.part_id for p in parts])
    if dup:
        raise ValueError(f"part_id must be unique; {', '.join(dup)} occurs more than once")
    return parts


def instance_id(catalog_id: str, n: int, qty: int) -> str:
    """The `part_id` of unit n (1-based) of a catalog part the brief asks for `qty` times."""
    if not 1 <= n <= qty:
        raise ValueError(f"unit {n} of {qty}")
    return catalog_id if qty == 1 else f"{catalog_id}.{n}"


# ============================================================================================ errors
ErrorCode = Literal[
    "invalid_brief",       # the brief does not parse or validate (details in validate_brief.errors)
    "unsupported_brief",   # a valid brief V4 cannot run yet (library or user-STL parts, 1U to 2U)
    "invalid_argument",    # an argument is out of range or the wrong type (valid_values lists the allowed ones)
    "unknown_run",
    "unknown_variant",
    "unknown_check",
    "unknown_part",
    "not_ready",           # the variant has no certificate yet (still queued, packing or certifying)
    "busy",                # the worker pool is full; try again
    "not_applicable",      # the operation does not apply to this run (a custom box has no orbit or frame)
    "internal",            # a bug: the message says what broke
]


class ApiError(_Model):
    code: ErrorCode
    message: str = Field(..., min_length=1, description="One plain sentence a person can act on.")
    valid_values: list[str] | None = Field(None, description="Allowed values, for invalid_argument and unknown_*.")


class ErrorPayload(_Model):
    """What every operation returns on misuse instead of its output: {error: {code, message, valid_values?}}."""
    error: ApiError


# ============================================================================================ checks and failures
class Hint(_Model):
    """Which way to move to fix a failure. Clearance, containment and CoM: axis plus mm (for clearance,
    required_mm - gap_lb_mm). Overlap (level OVERLAP): a direction only, from collision/validate.separating_direction.
    Who moves: the last part in Failure.parts moves along the hint (or the first one the opposite way); for CoM the
    packed mass as a whole shifts along it."""
    axis: Axis | None = None
    mm: float | None = Field(None, ge=0, description="How far to move along axis, mm.")
    direction: Vec3 | None = Field(None, description="Unit vector to separate an overlapping pair (no distance).")

    @model_validator(mode="after")
    def _one_kind(self) -> Hint:
        axis_mm = self.axis is not None and self.mm is not None and self.direction is None
        direction = self.direction is not None and self.axis is None and self.mm is None
        if not (axis_mm or direction):
            raise ValueError("a hint is either {axis, mm} or {direction}")
        return self


class Failure(_Model):
    """Structured failure payload (spec section 2), built in code from ValidationReport and the mass properties.
    Example: {"check":"layout_validated","parts":["battery","rw_x"],"measured":0.8,"limit":1.2,"unit":"mm",
    "level":"G2","hint":{"axis":"+z","mm":0.4}}."""
    check: str
    parts: list[str] = Field(default_factory=list, description="part_ids involved (frame and static names allowed).")
    measured: Measured
    limit: Measured
    unit: str = Field(..., description="Unit of measured and limit: mm, kg, parts, size, count ...")
    level: Level | None = Field(None, description="Collision level that settled it, for pair failures.")
    hint: Hint | None = None


class PlainFailure(_Model):
    """The failure under `feedback: plain`: the check and one sentence, nothing to parse (Phase 2 ablation)."""
    check: str
    sentence: str = Field(..., min_length=1)


AnyFailure = Failure | PlainFailure


class CheckResult(_Model):
    """One of the M checks for a variant. Under `feedback: plain` only check, passed and sentence are filled.
    engineering_violations counts violations (unit "violations", limit 0); each violation is its own Failure with
    its own measured, limit and unit (overflow in mm, CoM in mm, unmounted parts in parts)."""
    check: str
    passed: bool
    sentence: str = Field(..., min_length=1, description="The result in one plain sentence, with its numbers.")
    measured: Measured = None
    limit: Measured = None
    unit: str | None = None
    parts: list[str] = Field(default_factory=list)
    level: Level | None = None
    source: str | None = Field(None, description="Where the limit comes from (brief field, CDS Rev 14.1, ...).")
    conclusive: bool | None = Field(
        None, description="For a failed check: True when it fails for every layout of the brief's own parts (a proof, "
                          "so a 'no'), False when it depends on the layout the search found or on the parts the "
                          "proposer chose (a 'not found'). None for a passed check or when not stated.")
    # Written only when false, so a check that measured something serialises exactly as before the field existed.
    applies: bool | None = Field(
        None, exclude_if=lambda v: v is not False,
        description="False when the check does not apply to this layout and measured nothing (for example "
                    "engineering_violations in a custom container whose brief gives no centre-of-mass box). Such a "
                    "check is shown as not applicable, never as a pass: `passed` is true only so it cannot block "
                    "the gate, and it is left out of checks_passed and checks_total. Absent for every check that "
                    "applies.")

    @model_validator(mode="after")
    def _na_never_fails(self) -> CheckResult:
        if self.applies is False and not self.passed:
            raise ValueError(f"{self.check}: a check that does not apply cannot fail")
        return self


def counted(c: CheckResult) -> bool:
    """True for a check that counts in checks_passed / checks_total (every check except one that does not apply)."""
    return c.applies is not False


def count_checks(checks: list[CheckResult]) -> tuple[int, int]:
    """(checks_passed, checks_total) over the checks that apply."""
    cs = [c for c in checks if counted(c)]
    return sum(c.passed for c in cs), len(cs)


def _check_counts(certified: bool, passed: int, total: int, checks: list[CheckResult],
                  failures: list[AnyFailure]) -> None:
    if checks and (passed, total) != count_checks(checks):
        raise ValueError("checks_passed / checks_total disagree with checks[]")
    if not 0 <= passed <= total:
        raise ValueError("checks_passed must be between 0 and checks_total")
    if certified and (total == 0 or passed != total or failures):
        raise ValueError("certified needs every check passed and no failures (spec section 4, one gate)")
    if checks:
        failed = {c.check for c in checks if not c.passed}
        if {f.check for f in failures} - failed:
            raise ValueError("a failure names a check that passed or is missing")


# ============================================================================================ parts and layout
class Container(_Model):
    """The brief's custom container as V4 packs it: a plain rectangular box, not a CubeSat frame."""
    name: str | None = None
    inner_mm: Vec3 = Field(..., description="Inside size, mm (the brief's container.inner_mm).")
    wall_mm: float | None = Field(None, description="Wall thickness, mm, when the brief gives it (drawing only).")
    outer_mm: Vec3 = Field(..., description="inner_mm plus two walls (inner_mm when wall_mm is not given).")
    cubesat: Literal[False] = Field(False, description="Always false: no CubeSat frame rules apply.")


class Envelope(_Model):
    """The packing volume for a form factor, in the envelope frame (origin at its centre). For a CubeSat it is the
    CDS rail envelope, and the parts stay inside V3's Stage 2 frame room within it. For a custom container
    (form_factor "custom") it is the container's inside, and `container` says so; there is no frame room."""
    form_factor: FormFactor
    envelope_mm: Vec3 = Field(..., description="Outer size, e.g. 100 x 100 x 340.5 for 3U (CDS Rev 14.1); for a "
                                               "custom container its inside size.")
    lo_mm: Vec3
    hi_mm: Vec3
    com_box_mm: Vec3 | None = Field(..., description="Centre-of-mass box half-widths: the CDS box, e.g. 20, 20, 70 "
                                                     "for 3U, or a custom container's brief box (null when the brief "
                                                     "gives none).")
    wall_clearance_mm: float = Field(1.2, description="Stage 2 part-to-wall clearance (constraints/stage2.C_WALL).")
    part_clearance_mm: float = Field(2.2, description="Stage 2 part-to-part clearance (constraints/stage2.C_PP); for "
                                                      "a custom container the larger of 2.2 and the brief's "
                                                      "min_clearance_mm.")
    source: str = "CDS Rev 14.1 (CP-CDS-R14.1), as t2s.core.formfactor"
    container: Container | None = Field(None, description="Set exactly when form_factor is 'custom'.")

    @model_validator(mode="after")
    def _custom_has_container(self) -> Envelope:
        if (self.form_factor == CUSTOM) != (self.container is not None):
            raise ValueError("a custom envelope carries its container, and only a custom one does")
        if self.form_factor != CUSTOM and self.com_box_mm is None:
            raise ValueError("a CubeSat envelope carries the CDS centre-of-mass box")
        return self


class RunPart(_Model):
    """One physical unit in the run: packed parts, external hardware (not packed) and the frame (not packed).
    The box fields let a UI draw every part without meshes."""
    part_id: str = Field(..., description="Unique in the run; see instance_id().")
    catalog_id: str
    name: str = Field(..., description="Manufacturer and product, as the catalog writes them.")
    vendor: str
    category: str = Field(..., description="Catalog category: radio, battery, reaction_wheel ...")
    subsystem: Subsystem | None = None
    role: PartRole
    mass_kg: float | None = Field(None, ge=0, description="Published mass of one unit; None when unpublished.")
    mass_source: str = Field(..., description="Where mass_kg comes from, e.g. 'catalog S1' or 'ASSUMED density'.")
    source_url: str | None = None
    dimensions_mm: Vec3 = Field(..., description="Box size in the part's own frame, before rotation.")
    bbox_min_mm: Vec3 = Field(..., description="Box corner in the part's file frame (rotation is about the origin).")
    bbox_max_mm: Vec3
    shape: PartShape
    labels: list[str] = Field(default_factory=list, description="Shown verbatim: IDEALIZED, ASSUMED, ...")
    source: PartSource = Field("brief", description="brief, builder (filled by V3's Builder engine), default, proposed "
                                                    "(added by propose_layout, not in the brief) or user (the brief's "
                                                    "own STL part).")

    @model_validator(mode="after")
    def _box(self) -> RunPart:
        for lo, hi, d in zip(self.bbox_min_mm, self.bbox_max_mm, self.dimensions_mm):
            if abs((hi - lo) - d) > 1e-6 or d <= 0:
                raise ValueError(f"{self.part_id}: bbox_max_mm - bbox_min_mm must equal dimensions_mm")
        if self.shape == "idealized_box" and "IDEALIZED" not in self.labels:
            raise ValueError(f"{self.part_id}: a simplified box must carry the IDEALIZED label")
        return self


class Pose(_Model):
    """A pose as propose_layout takes it. Coordinates are finite and within POSITION_LIMIT_MM."""
    part_id: str
    orient: Orient
    position_mm: PosVec3


class Placement(Pose):
    """A placed part in a variant: the pose plus its world-frame box (envelope frame), for drawing and highlight.
    `orient` is the orientation the packer decoded, which also says which side faces the part's bracket (V3's
    Stage2Model reports a bare-part representative and keeps this one in meta["pad_orients"]); both give the same
    part geometry, so the world box is the same, and passing placements back to propose_layout as poses reproduces
    the layout and its mounting."""
    world_min_mm: Vec3
    world_max_mm: Vec3


class PairCheck(_Model):
    """V3's PairResult without proof planes. b may be a static (wall, rail) name for part-static pairs.
    gap_lb_mm is a certified lower bound at G0-G3 and the exact distance at G4; -1 at OVERLAP."""
    a: str
    b: str
    level: Level
    gap_lb_mm: float
    required_mm: float
    ok: bool


class VariantMetrics(_Model):
    """Spec strip numbers. Mass scope: mass_kg = packed + external + frame (each shown). CoM scope: packed parts
    only, labelled "centre of mass of the packed parts (frame and external hardware excluded)"."""
    fill_pct: float = Field(..., ge=0, le=100, description="Placed part volume as a share of the usable envelope "
                                                          "volume (the Stage 2 room inside the walls and their "
                                                          "1.2 mm clearance).")
    mass_kg: float = Field(..., ge=0)
    mass_packed_kg: float = Field(..., ge=0)
    mass_external_kg: float = Field(..., ge=0)
    mass_frame_kg: float = Field(..., ge=0)
    mass_limit_kg: float | None = None
    com_mm: Vec3 | None = Field(None, description="CoM of the packed parts; None when a mass is withheld.")
    com_offset_mm: float | None = Field(None, ge=0, description="|com_mm|, distance from the envelope centre.")
    min_clearance_mm: float | None = Field(None, description="Smallest part-part gap (lower bound unless exact).")
    min_clearance_exact: bool = Field(False, description="True only when that pair was settled at G4.")
    min_clearance_pair: list[str] | None = None
    overflow_mm: float = Field(0.0, ge=0, description="How far placed parts reach outside the envelope.")

    @model_validator(mode="after")
    def _mass(self) -> VariantMetrics:
        if abs(self.mass_packed_kg + self.mass_external_kg + self.mass_frame_kg - self.mass_kg) > 1e-6:
            raise ValueError("mass_kg must be packed + external + frame")
        return self


class BomRow(_Model):
    """One BOM line. `part_id` is the catalog id (one row per catalog part, qty units)."""
    part_id: str = Field(..., description="Catalog id, or the id of one of the brief's user parts (user-<name slug>, as "
                                          "get_variant lists it).")
    name: str
    qty: int = Field(..., ge=1)
    mass_kg: float | None = Field(None, ge=0, description="Mass of one unit.")
    line_mass_kg: float | None = Field(None, ge=0, description="qty x mass_kg.")
    vendor: str
    source_url: str | None = None
    role: PartRole
    mass_source: str

    @model_validator(mode="after")
    def _line(self) -> BomRow:
        if (self.mass_kg is None) != (self.line_mass_kg is None):
            raise ValueError("mass_kg and line_mass_kg are both set or both empty")
        if self.mass_kg is not None and abs(self.mass_kg * self.qty - self.line_mass_kg) > 1e-6:
            raise ValueError("line_mass_kg must be qty x mass_kg")
        return self


def variant_verdict(status: VariantStatus, certified: bool) -> Verdict:
    """The mark for one variant: certified, not certified (a finished check found failures), or not checked yet.
    A timed-out or failed variant has no layout to certify: no_certified_layout."""
    if certified:
        return "certified"
    if status == "done":
        return "not_certified"
    if status in ("timed_out", "failed"):
        return "no_certified_layout"
    return "not_checked_yet"


class VariantRecord(_Model):
    """Everything about one variant: v4/data/runs/<run_id>/variants/<variant_id>/variant.json."""
    variant_id: str
    run_id: str
    brief_rev: int = Field(..., ge=1)
    packer: VariantSource
    seed: int | None = Field(None, description="None for proposed layouts.")
    form_factor: FormFactor
    status: VariantStatus
    verdict: Verdict
    certified: bool
    checks_passed: int = Field(0, ge=0)
    checks_total: int = Field(0, ge=0)
    checks: list[CheckResult] = Field(default_factory=list)
    failures: list[AnyFailure] = Field(default_factory=list)
    metrics: VariantMetrics | None = None
    placements: list[Placement] = Field(default_factory=list)
    unplaced: list[str] = Field(default_factory=list, description="part_ids the packer could not place.")
    pairs: list[PairCheck] = Field(default_factory=list, description="Pair results from the certifier.")
    levels: dict[Level, int] = Field(default_factory=dict, description="How many pairs each level settled.")
    violations: list[str] = Field(default_factory=list, description="V3 free text: shown, never parsed.")
    budget_evals: int = Field(..., ge=1)
    evals_used: int | None = Field(None, ge=0)
    setup_s: float | None = Field(None, ge=0, description="make_setup time, logged separately from packing.")
    pack_s: float | None = Field(None, ge=0)
    certify_s: float | None = Field(None, ge=0)
    bom: list[BomRow] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> VariantRecord:
        _check_counts(self.certified, self.checks_passed, self.checks_total, self.checks, self.failures)
        if self.verdict != variant_verdict(self.status, self.certified):
            raise ValueError(f"{self.variant_id}: verdict {self.verdict!r} does not match status and certified")
        if self.certified and (self.status != "done" or self.unplaced):
            raise ValueError(f"{self.variant_id}: only a finished variant with every part placed can be certified")
        if (self.packer == "proposed") != (self.seed is None):
            raise ValueError(f"{self.variant_id}: packer variants have a seed, proposed ones do not")
        ids = [p.part_id for p in self.placements]
        if len(ids) != len(set(ids)) or set(ids) & set(self.unplaced) or duplicate_ids(self.unplaced):
            raise ValueError(f"{self.variant_id}: a part is placed twice or both placed and unplaced")
        if duplicate_ids([r.part_id for r in self.bom]):
            raise ValueError(f"{self.variant_id}: a catalog part has two BOM rows")
        return self


# ============================================================================================ operations
class BriefError(_Model):
    path: str = Field(..., description="Dotted path into the brief, e.g. 'constraints.max_mass_kg'.")
    message: str


class ValidateBriefIn(_Model):
    brief: dict[str, Any] | str = Field(..., description="The brief as JSON (object or text) or a file path.")


class ValidateBriefOut(_Model):
    ok: bool
    errors: list[BriefError] = Field(default_factory=list)
    brief_sha256: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")
    unsupported_reason: str | None = Field(None, description="Valid but not runnable yet; not a failure.")
    packs_in: str | None = Field(None, description="Where a run packs a valid brief, in words: a CubeSat size, or "
                                                   "the brief's custom container (a plain box, not a CubeSat).")

    @model_validator(mode="after")
    def _ok(self) -> ValidateBriefOut:
        if self.ok == bool(self.errors):
            raise ValueError("ok is true exactly when there are no errors")
        return self


class StartRunIn(_Model):
    brief: dict[str, Any] | str
    budget_evals: int = Field(2000, ge=1, le=MAX_BUDGET_EVALS, strict=True,
                              description="Box-decode equivalents per variant (V3 runner default).")
    wall_limit_s: float = Field(120.0, gt=0, le=MAX_WALL_LIMIT_S, strict=True,
                                description="Hard guard per variant; hitting it records timed_out.")
    feedback: Feedback = "structured"
    packers: list[Packer] | None = Field(None, min_length=1, description=(
        "Packers to run, seeds 1 to 3 each (default V1 and V4). list_packers says what each does and how it did in "
        "the benchmarks; say why you chose them in `reason`."))


VIEW_URL_DESC = ("Where to watch this run in the browser: the V4 app's story screen for it, "
                 "${T2S_V4_UI_URL:-http://127.0.0.1:8769}/?run=<run_id>. It works only while the V4 app (its API and "
                 "screen) is running on the same data folder (T2S_V4_DATA) as this server; otherwise the page cannot "
                 "find the run.")


class StartRunOut(_Model):
    run_id: str
    brief_rev: int = Field(..., ge=1)
    job_id: str = Field(..., description="The variant job (the packers asked for, V1 and V4 by default, x 3 seeds at "
                                         "the brief's size).")
    view_url: str | None = Field(None, description=VIEW_URL_DESC)


class GenerateVariantsIn(_Model):
    run_id: str
    form_factor: FormFactor = Field(..., description="3U, 6U or 12U for a CubeSat run; 'custom' (and only 'custom') "
                                                     "for a run whose brief gives a custom container.")
    seeds: int = Field(3, ge=1, le=5, strict=True, description="How many seeds per packer.")
    packers: list[Packer] = Field(default_factory=lambda: ["V1", "V4"], min_length=1, description=(
        "V3 packers to run: V1, V2, V3, V4, V5, V6 or V9 (list_packers: how each works and its benchmark evidence)."))
    budget_evals: int = Field(2000, ge=1, le=MAX_BUDGET_EVALS, strict=True)


class GenerateVariantsOut(_Model):
    job_id: str
    variant_ids: list[str] = Field(default_factory=list, description="Those that have landed so far.")


class PartQty(_Model):
    part_id: str = Field(..., description="Catalog id, or the id of one of the brief's user parts (user-<name slug>, as "
                                          "get_variant lists it).")
    qty: int = Field(1, ge=1, le=12, strict=True)


class ProposeLayoutIn(_Model):
    run_id: str
    parts: list[PartQty] = Field(..., min_length=1)
    poses: list[Pose] | None = Field(None, description="One per unit (part_id per instance_id()); omitted: the "
                                                       "engine packs.")


class ProposeLayoutOut(_Model):
    variant_id: str


class CertifyLayoutIn(_Model):
    run_id: str
    variant_id: str


class CertifyLayoutOut(_Model):
    certified: bool = Field(..., description="Read from benchmarks.runner.score(); never a rule of its own.")
    checks_passed: int = Field(..., ge=0)
    checks_total: int = Field(..., ge=0)
    checks: list[CheckResult]
    failures: list[AnyFailure]
    idealized_parts: list[str] = Field(default_factory=list,
                                       description="part_ids of packed parts checked as IDEALIZED boxes (simplified "
                                                   "shape, catalog dims_mm) rather than their real shape.")

    @model_validator(mode="after")
    def _consistent(self) -> CertifyLayoutOut:
        _check_counts(self.certified, self.checks_passed, self.checks_total, self.checks, self.failures)
        return self


class CompareVariantsIn(_Model):
    run_id: str


class CompareRow(_Model):
    variant_id: str
    certified: bool
    checks_passed: int = Field(..., ge=0)
    checks_total: int = Field(..., ge=0)
    fill_pct: float | None = None
    mass_kg: float | None = None
    com_offset_mm: float | None = None
    min_clearance_mm: float | None = None
    min_clearance_exact: bool = False
    packer: VariantSource
    seed: int | None = None
    status: VariantStatus
    verdict: Verdict
    idealized_parts: list[str] = Field(default_factory=list,
                                       description="part_ids checked as IDEALIZED boxes (simplified shape).")


RANK_TIE = 3        # the first RANK_TIE entries of rank_key are the verdict, the checks passed and the fill


def rank_key(row: CompareRow) -> tuple:
    """Ranking (spec section 3): certified first, then more checks passed, then fill (higher first); then, among
    layouts equal on all three, the one whose centre of mass is nearest the envelope's centre; then variant id for a
    stable order. Checks before fill, so a variant that placed one part of three (and so packs densely) never ranks
    above one that placed them all. Balance before id, because every layout that places all the parts has the same
    fill: by id alone the first packer's layout always ranked first, however far off centre it sat."""
    return (not row.certified, -(row.checks_passed or 0), -(row.fill_pct if row.fill_pct is not None else -1.0),
            row.com_offset_mm if row.com_offset_mm is not None else float("inf"), row.variant_id)


class CompareVariantsOut(_Model):
    run_id: str
    brief_rev: int = Field(..., ge=1)
    rows: list[CompareRow] = Field(..., description="Ranked: an uncertified variant never ranks above a certified one.")

    @model_validator(mode="after")
    def _ranked(self) -> CompareVariantsOut:
        seen_uncertified = False
        for r in self.rows:
            if r.certified and seen_uncertified:
                raise ValueError("an uncertified variant ranks above a certified one")
            seen_uncertified |= not r.certified
        return self


class ExplainCheckIn(_Model):
    run_id: str
    variant_id: str
    check: str


class ExplainCheckOut(_Model):
    check: str
    passed: bool
    applies: bool | None = Field(None, exclude_if=lambda v: v is not False,
                                 description="False when the check does not apply to this layout (see CheckResult).")
    rule: str = Field(..., description="What the check requires, in one sentence.")
    sentence: str = Field(..., description="What was measured against it, in one sentence.")
    measured: Measured
    limit: Measured
    unit: str | None
    parts: list[str]
    source: str
    hint: Hint | None = None


class GetRunIn(_Model):
    run_id: str
    since_seq: int | None = Field(None, ge=0, strict=True, description="Return events with seq greater than this.")
    wait_s: float = Field(0.0, ge=0, le=30, strict=True, description="Long-poll up to this long for new events.")


class GetRunOut(_Model):
    run_id: str
    status: RunStatus
    verdict: Verdict
    brief_rev: int = Field(..., ge=1)
    best_variant_id: str | None
    events: list[Event]
    last_seq: int = Field(..., ge=0)
    view_url: str | None = Field(None, description=VIEW_URL_DESC)


class GetVariantIn(_Model):
    run_id: str
    variant_id: str


class Hardware(_Model):
    """Something drawn with a layout besides its parts, from the layout's certified geometry: a part's mount (the
    space between the part and its wall, with its screws) or the harness channel the layout keeps free for cables."""
    id: str
    kind: Literal["mount", "harness", "cable"]
    part_id: str | None = Field(None, description="The part a mount holds; a cable's first end.")
    min_mm: Vec3
    max_mm: Vec3
    how: str = Field("", description="How the part is held, in V3's words, e.g. 'direct (M3 fasteners + spacer "
                                      "washers) to the +y wall (3.0 mm)'.")
    screws_mm: list[Vec3] = Field(default_factory=list, description="Screw centres on the wall face (V3's ASSUMED "
                                                                    "bolt pattern, gd.bolts.pattern_2d).")
    normal_axis: int | None = Field(None, ge=0, le=2, description="The axis the screws run along (the wall normal).")
    path_mm: list[Vec3] = Field(default_factory=list, description="A cable's route: its corner points, from the "
                                                                  "first part's surface to the second's (route_harness).")
    to_part_id: str | None = Field(None, description="A cable's second end.")


class GetVariantOut(_Model):
    """One variant with the geometry to draw it (read-only): the VariantRecord (placements with world boxes, pairs,
    levels, checks, failures, metrics), the variant's parts (its parts.json, else the run's parts) with sizes and
    roles, and the envelope of the variant's form factor. A pose rotates a part's box (bbox_min_mm..bbox_max_mm)
    about its file origin by ROTATIONS[orient], then translates it by position_mm; world_min_mm/world_max_mm are
    the result. `stale` is true when the run's brief has been revised since this variant was made."""
    run_id: str
    brief_rev: int = Field(..., ge=1, description="The run's current brief revision.")
    stale: bool = Field(False, description="variant.brief_rev is older than brief_rev.")
    variant: VariantRecord
    parts: list[RunPart]
    envelope: Envelope
    labels: list[str] = Field(default_factory=lambda: list(HONESTY_LABELS))
    hardware: list[Hardware] = Field(default_factory=list, description="Mounts and the harness channel, to draw with "
                                                                       "the layout (empty before it is certified).")

    @model_validator(mode="after")
    def _consistent(self) -> GetVariantOut:
        check_unique_part_ids(self.parts)
        if self.variant.run_id != self.run_id:
            raise ValueError("the variant belongs to another run")
        if self.envelope.form_factor != self.variant.form_factor:
            raise ValueError("the envelope must be the variant's form factor")
        if self.stale != (self.variant.brief_rev < self.brief_rev):
            raise ValueError("stale must say whether the variant predates the current brief")
        packed = {p.part_id for p in self.parts if p.role == "packed"}
        extra = {p.part_id for p in self.variant.placements} - packed
        if extra:
            raise ValueError(f"placements name parts that are not packed parts: {', '.join(sorted(extra))}")
        return self


class GetOutputsIn(_Model):
    run_id: str
    variant_id: str
    kind: OutputKind = "bom"


class GetOutputsOut(_Model):
    """The spec's list output, wrapped in an object so REST and MCP return a JSON object."""
    run_id: str
    variant_id: str
    kind: OutputKind
    rows: list[BomRow]


class GenerateBuildLogIn(_Model):
    """Phase 4: tell a saved run as a story in one static index.html (t2s_v4.buildlog)."""
    run_id: str = Field(..., min_length=1, description="Run id from start_run, or the path of a t2s-run/1 run folder "
                                                       "(relative to the repo root), e.g. v4/fixtures/run-sample.")
    out_dir: str | None = Field(None, description="Folder to write index.html into, under <V4 data>/buildlogs/ or "
                                                  "the repo's v4/out/ (never inside a run folder); default "
                                                  "<V4 data>/buildlogs/<run_id>/.")


class GenerateBuildLogOut(_Model):
    run_id: str
    path: str = Field(..., description="Absolute path of the index.html written.")
    size_bytes: int = Field(..., ge=0)
    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$", description="sha256 of the page; the same run files give "
                                                                   "the same page.")
    events: int = Field(..., ge=0, description="Events the log tells.")
    variants: int = Field(..., ge=0)
    verdict: Verdict
    steps: list[str] = Field(..., description="The story's steps, in order.")
    gaps: list[str] = Field(default_factory=list, description="What the log cannot show because the run does not "
                                                              "record it (sizing equations, for one).")


class ListCatalogIn(_Model):
    """Read-only: the Builder catalog parts a brief can name in required_parts (the Brief screen's picker)."""
    category: str | None = Field(None, max_length=40, description="Only this catalog category, e.g. camera, radio, "
                                                                 "battery, structure.")
    query: str | None = Field(None, max_length=100, description="Words that must all appear (any case) in the "
                                                                "catalog id, name, vendor or category.")


class CatalogRow(_Model):
    """One Builder catalog part, published values only (None means not published)."""
    catalog_id: str
    name: str = Field(..., description="Manufacturer and product, as the catalog writes them.")
    vendor: str
    category: str
    category_label: str = Field(..., description="The catalog's own words for the category, e.g. 'Reaction wheel'.")
    subsystems: list[Subsystem] = Field(..., description="Jobs a brief may give this part (required_parts.subsystem).")
    role: PartRole = Field(..., description="packed, external or frame, by the part's default Builder slot.")
    mass_kg: float | None = None
    dims_mm: list[float] | None = Field(None, description="Published outer size, mm; None when not published.")
    frame_for: FormFactor | None = Field(None, description="For a structure: the packed size it is made for.")
    v4_can_pack: bool = Field(..., description="False when V4 cannot run a brief with it yet (a packed part with no "
                                               "published size).")
    source_url: str | None = None


class ListCatalogOut(_Model):
    source: str = Field(..., description="Where the catalog comes from.")
    catalog_version: str = Field(..., pattern=r"^[0-9a-f]{64}$", description="sha256 of the catalog files.")
    count: int = Field(..., ge=0)
    parts: list[CatalogRow]


# ============================================================================================ packers (read-only)
# list_packers: the packers as data (t2s_v4.packers). Each number names its source; only the certifier certifies.
EvidenceSource = Literal["v3-benchmark", "v4-briefs", "nesting-benchmark", "this-run"]


CatalogPacker = Literal["V1", "V2", "V3", "V4", "V5", "V6", "V9", "V5m", "V7", "CPSAT"]


class ListPackersIn(_Model):
    """`detail` picks the answer, as get_steps does: "full" (the default, what REST and the browser read) is every
    packer with all its evidence, ListPackersOut. "summary" (what the MCP tool answers) is one line per packer,
    ListPackersSummaryOut, small enough for an agent to read at once; with `packer` it also carries that packer in
    full (detail "one")."""
    run_id: str | None = Field(None, description="Also say how each packer did in this run.")
    detail: Literal["full", "summary"] = Field("full", description="full: every packer with all its evidence. "
                                                                   "summary: one line per packer.")
    packer: CatalogPacker | None = Field(None, description="One packer in full (its id, e.g. V9).")


class PackerEvidence(_Model):
    source: EvidenceSource = Field(..., description="v3-benchmark (docs/benchmarks/full-b5000-benchmarks.json), "
                                                    "v4-briefs (benchmarks/results/2026-11-15-v4-rules.json), "
                                                    "nesting-benchmark (Dadmehr's, context only) or this-run.")
    sentence: str = Field(..., description="The evidence in one plain paragraph, numbers with their spread.")
    numbers: dict[str, Any] = Field(default_factory=dict, description="The same numbers, structured.")


class PackerInfo(_Model):
    id: str = Field(..., description="The internal id (V1 to V9, V5m, CPSAT), for start_run's `packers`.")
    name: str = Field(..., description="The plain name people read (names.py), e.g. 'Search'.")
    algorithm: str = Field(..., description="The algorithm's own name, e.g. 'BRKGA with local search'.")
    family: str
    how: str = Field(..., description="How it works, in plain words.")
    good_at: str
    bad_at: str
    runs_in_v4: bool = Field(..., description="True when start_run and generate_variants can run it.")
    why_not: str | None = Field(None, description="Why V4 cannot run it, when it cannot.")
    default: bool = Field(..., description="Part of the default pair (V1 and V4).")
    evidence: list[PackerEvidence]


class DefaultReason(_Model):
    default: list[str]
    written_down: bool = Field(..., description="False: no recorded decision gives the reason.")
    searched: list[str] = Field(..., description="Where a recorded reason was looked for.")
    basis: str
    reason: str
    summary: str = Field(..., description="The inferred reason in two plain sentences.")
    numbers: str = Field(..., description="The numbers behind it, with their spread and source, one click away.")


class BenchmarkSource(_Model):
    id: EvidenceSource
    label: str
    file: str
    date: str | None = None
    measures: str
    instances: list[str] = Field(default_factory=list)
    headline: str
    caveats: list[str] = Field(default_factory=list)


class ListPackersOut(_Model):
    run_id: str | None = None
    packers: list[PackerInfo]
    default: list[str]
    default_reason: DefaultReason
    sources: list[BenchmarkSource]
    certifier: str


class PackerLine(_Model):
    id: str
    name: str = Field(..., description="The plain name to use with people.")
    algorithm: str
    how: str = Field(..., description="What it does, one sentence.")
    runs_in_v4: bool
    default: bool
    why_not: str | None = Field(None, description="Why it cannot run here, one sentence.")
    benchmark: str = Field(..., description="Its packer-benchmark mean rank with the spread, one sentence.")
    this_run: str | None = Field(None, description="How it did in the run, when run_id was given and it ran there.")


class ListPackersSummaryOut(_Model):
    """list_packers for an agent: one line per packer, the default and its inferred reason, the sources and the ties,
    small enough to read at once. With `packer`, detail is "one": that packer's line plus `full`, all its evidence.
    `more` says how to get the rest."""
    run_id: str | None = None
    detail: Literal["summary", "one"]
    packers: list[PackerLine]
    full: PackerInfo | None = Field(None, description="detail one only: the packer with all its evidence.")
    default: list[str]
    default_reason: str
    sources: list[str]
    ties: str
    certifier: str
    more: str

    @model_validator(mode="after")
    def _consistent(self) -> ListPackersSummaryOut:
        if (self.full is not None) != (self.detail == "one"):
            raise ValueError("full comes with detail one, and only then")
        return self


# ============================================================================================ packer guidance (read-only)
# recommend_packers (t2s_v4.guidance): which packers to run for a brief or a finished run, in goals, with the evidence
# behind the choice and at most one question for the user. Deterministic rules over the catalog and the brief; no
# language model in the server.
Goal = Literal["quick", "thorough", "compare"]


class RecommendPackersIn(_Model):
    """Exactly one of `brief` (before start_run) and `run_id` (after a run, to decide whether more packing helps)."""
    brief: dict[str, Any] | str | None = Field(None, description="The brief as JSON (object or text) or a file path.")
    run_id: str | None = Field(None, description="A finished run: whether another packer, more tries or another "
                                                 "size might help.")
    goal: Goal | None = Field(None, description="What the user wants, when they said it. quick: the usual search. "
                                                "thorough: the best packers for this kind of problem with a longer "
                                                "search. compare: every packer that runs here, to see how they differ.")
    asked_already: bool = Field(False, description="True when you already asked the user a packing question in this "
                                                   "design session; then `ask` stays null.")

    @model_validator(mode="after")
    def _one(self) -> RecommendPackersIn:
        if (self.brief is None) == (self.run_id is None):
            raise ValueError("give exactly one of brief and run_id")
        return self


class PackerPlan(_Model):
    """The call to make: start_run for a brief, generate_variants for a run."""
    op: Literal["start_run", "generate_variants"]
    packers: list[Packer] = Field(..., min_length=1)
    names: list[str] = Field(..., description="The packers' plain names, in the same order.")
    seeds: int = Field(..., ge=1, le=5, description="Tries per packer (start_run always makes 3).")
    budget_evals: int = Field(..., ge=1, le=MAX_BUDGET_EVALS)
    wall_limit_s: float | None = Field(None, description="start_run only: the time guard per layout, s.")
    form_factor: FormFactor | None = Field(None, description="generate_variants only.")
    layouts: int = Field(..., ge=1)
    time: str = Field(..., description="How long it may take, one sentence, with where the estimate comes from.")


class AskOption(_Model):
    answer: str = Field(..., description="What the user can choose, in their words.")
    changes: str = Field(..., description="What choosing it changes, one sentence.")
    plan: PackerPlan | None = Field(None, description="The call this answer leads to; null means pack no more.")
    reason: str = Field(..., description="The sentence to give as `reason` on that call.")


class Ask(_Model):
    question: str = Field(..., description="One question about goals, never about algorithms.")
    why: str = Field(..., description="Why the answer changes the result, one sentence.")
    options: list[AskOption] = Field(..., min_length=2, max_length=3)


class GuidanceEvidence(_Model):
    source: Literal["v3-benchmark", "v4-briefs", "this-run"]
    label: str = Field(..., description="The source's name for people.")
    file: str
    says: str = Field(..., description="What it shows, in plain words.")
    numbers: dict[str, Any] = Field(default_factory=dict, description="The numbers behind `says`, with their spread.")


class BriefFeatures(_Model):
    packs_in: str = Field(..., description="3U, 6U, 12U or custom.")
    packed_parts: int = Field(..., ge=0)
    own_shapes: int = Field(..., ge=0, description="Packed parts with the user's own STL shape.")
    covered: bool = Field(..., description="False when the benchmarks did not cover a problem like this one.")
    not_covered: list[str] = Field(default_factory=list, description="What the benchmarks did not cover, in words.")


class RecommendPackersOut(_Model):
    brief_id: str | None = None
    run_id: str | None = None
    goal: Goal | None = None
    plan: PackerPlan | None = Field(..., description="The call to make now, or null when packing more would not "
                                                     "help (or the user should answer `ask` first).")
    reason: str = Field(..., description="One plain sentence; give it as `reason` on the call.")
    features: BriefFeatures
    evidence: list[GuidanceEvidence] = Field(..., max_length=5)
    caveats: list[str]
    default_reason: str | None = Field(None, description="Said when the plan includes the default pair: it has no "
                                                         "recorded reason.")
    ask: Ask | None = Field(..., description="Null, or the one question to ask the user before packing.")
    ask_rule: str = Field(..., description="Why there is a question, or why not, one sentence.")
    more: str


# ============================================================================================ run record
class Proposer(_Model):
    kind: Literal["rules", "llm", "human"]
    name: str = Field(..., description="e.g. 'rules (brief catalog parts)' or 'claude-code subagent'.")


class RunRecord(_Model):
    """v4/data/runs/<run_id>/run.json (t2s-run/1)."""
    format: Literal["t2s-run/1"] = RUN_FORMAT
    contract: str = CONTRACT_VERSION
    run_id: str
    created_at: AwareDatetime
    finished_at: AwareDatetime | None = None
    brief: dict[str, Any] = Field(..., description="The brief as submitted (t2s-brief/1).")
    brief_sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$", description="sha256 of the brief file's bytes.")
    brief_rev: int = Field(..., ge=1, description="Bumped on every brief edit; results of an older rev are stale.")
    engine_commit: str = Field(..., description="git commit of backend/src/t2s the run imported.")
    catalog_version: str = Field(..., description="sha256 over backend/src/t2s/builder/catalog/data/*.json.")
    proposer: Proposer
    model: str | None = Field(None, description="LLM model id when the proposer is an LLM.")
    seeds: list[int]
    packers: list[Packer]
    form_factor: FormFactor
    budget_evals: int = Field(..., ge=1, le=MAX_BUDGET_EVALS)
    wall_limit_s: float = Field(..., gt=0, le=MAX_WALL_LIMIT_S)
    feedback: Feedback
    status: RunStatus
    verdict: Verdict
    verdict_reason: str | None = Field(None, description="Why, for no_certified_layout.")
    best_variant_id: str | None = None
    envelope: Envelope
    parts: list[RunPart]
    not_checked_yet: list[str] = Field(default_factory=lambda: list(NOT_CHECKED_YET_BASE),
                                       description="Base list plus send.unenforced() lines.")
    labels: list[str] = Field(default_factory=lambda: list(HONESTY_LABELS))
    wall_s: float | None = Field(None, ge=0)

    @model_validator(mode="after")
    def _consistent(self) -> RunRecord:
        check_unique_part_ids(self.parts)
        if self.verdict == "certified" and not self.best_variant_id:
            raise ValueError("a certified run names its best variant")
        if self.verdict == "no_certified_layout" and not self.verdict_reason:
            raise ValueError("no_certified_layout needs a verdict_reason")
        if not all(lbl in self.labels for lbl in HONESTY_LABELS):
            raise ValueError("a run keeps the honesty labels")
        return self


# ============================================================================================ events
EventKind = Literal["brief.validated", "brief.revised", "parts.chosen", "variant.started", "variant.packed",
                    "check.result", "certify.verdict", "fix.proposed", "output.made", "note"]
Stage = Literal["brief", "parts", "pack", "certify", "fix", "output"]
KIND_STAGE: dict[str, str | None] = {
    "brief.validated": "brief", "brief.revised": "brief", "parts.chosen": "parts", "variant.started": "pack",
    "variant.packed": "pack",
    "check.result": "certify", "certify.verdict": "certify", "fix.proposed": "fix", "output.made": "output",
    "note": None,   # any stage
}


class Actor(_Model):
    role: Literal["proposer", "engine", "certifier", "user", "system"]
    who: str = Field(..., description="e.g. 'rules', 'V4 packer', 'certifier', 'claude-code'.")
    model: str | None = None


class Evidence(_Model):
    kind: Literal["file", "variant", "check", "source", "url"]
    ref: str = Field(..., description="Run-relative path, variant id, check name or URL.")
    sha256: str | None = None
    note: str | None = None


class Cost(_Model):
    tokens: int = Field(0, ge=0)
    usd: float = Field(0.0, ge=0)


class BriefValidatedData(_Model):
    ok: bool
    brief_id: str | None = None
    brief_sha256: str | None = None
    errors: list[BriefError] = Field(default_factory=list)
    unsupported_reason: str | None = None


class BriefRevisedData(_Model):
    previous_rev: int = Field(..., ge=1)
    brief_rev: int = Field(..., ge=2)
    brief_sha256: str
    changed_paths: list[str] = Field(default_factory=list)


class PartChoice(_Model):
    catalog_id: str
    qty: int = Field(1, ge=1)
    role: PartRole
    subsystem: Subsystem | None = None
    shape: PartShape
    source: PartSource = Field("brief", description="brief, builder (V3's Builder engine filled it), default, proposed "
                                                    "(added by propose_layout) or user (the brief's own STL part).")
    reason: str | None = Field(None, description="Why a part not named by the brief was added, in one sentence.")


class PartsChosenData(_Model):
    parts: list[PartChoice] = Field(..., min_length=1)
    reason: str = Field(..., description="Why these parts, in one sentence.")


class VariantStartedData(_Model):
    """A variant left the queue: a pool worker began packing it (or checking its proposed poses). It lets a
    get_run long-poll wake when packing starts, not only when it ends."""
    packer: VariantSource
    seed: int | None
    budget_evals: int


class VariantPackedData(_Model):
    packer: VariantSource
    seed: int | None
    status: VariantStatus
    budget_evals: int
    evals_used: int | None = None
    setup_s: float | None = None
    pack_s: float | None = None
    placed: int = Field(..., ge=0)
    unplaced: list[str] = Field(default_factory=list)
    fill_pct: float | None = None


class CheckResultData(_Model):
    result: CheckResult
    failure: AnyFailure | None = None


class CertifyVerdictData(_Model):
    certified: bool
    verdict: Verdict
    checks_passed: int = Field(..., ge=0)
    checks_total: int = Field(..., ge=0)
    failed_checks: list[str] = Field(default_factory=list)


class FixProposedData(_Model):
    failed_check: str
    change: str = Field(..., description="What the proposer changes, in one sentence.")
    poses: list[Pose] | None = None
    new_variant_id: str | None = None


class OutputMadeData(_Model):
    kind: OutputKind
    path: str = Field(..., description="Run-relative path of the file written.")
    rows: int | None = None


class NoteData(_Model):
    text: str = Field(..., min_length=1)


EVENT_DATA: dict[str, type[_Model]] = {
    "brief.validated": BriefValidatedData, "brief.revised": BriefRevisedData, "parts.chosen": PartsChosenData,
    "variant.started": VariantStartedData, "variant.packed": VariantPackedData, "check.result": CheckResultData, "certify.verdict": CertifyVerdictData,
    "fix.proposed": FixProposedData, "output.made": OutputMadeData, "note": NoteData,
}


def event_summary(kind: str, data: dict[str, Any], variant_id: str | None = None) -> str:
    """The one generator of Event.summary (spec section 3: summary is generated from data)."""
    d = EVENT_DATA[kind].model_validate(data)
    v = f"{variant_id} " if variant_id else ""
    if isinstance(d, BriefValidatedData):
        if d.unsupported_reason:
            return f"Brief is valid but not supported yet. {d.unsupported_reason}"
        return "Brief is valid." if d.ok else f"Brief has {len(d.errors)} error(s)."
    if isinstance(d, BriefRevisedData):
        return f"Brief revised to rev {d.brief_rev}; results of rev {d.previous_rev} are now stale."
    if isinstance(d, PartsChosenData):
        n = {r: sum(p.qty for p in d.parts if p.role == r) for r in ("packed", "external", "frame")}
        return f"Chose {n['packed']} packed units, {n['external']} external and {n['frame']} frame."
    if isinstance(d, VariantStartedData):
        if d.packer == "proposed":
            return f"{v}is being checked with its own poses."
        return f"{v}started packing with {d.packer} seed {d.seed}."
    if isinstance(d, VariantPackedData):
        if d.status == "timed_out":
            return f"{v}hit the wall-time limit and was not certified."
        tail = f", {len(d.unplaced)} could not be placed" if d.unplaced else ""
        if d.packer == "proposed":
            return f"{v}proposed through propose_layout with its own poses, {d.placed} parts placed{tail}."
        return f"{v}packed by {d.packer} seed {d.seed}: {d.placed} parts placed{tail}."
    if isinstance(d, CheckResultData):
        word = "does not apply" if d.result.applies is False else "passes" if d.result.passed else "fails"
        return f"{v}{d.result.check} {word}. {d.result.sentence}"
    if isinstance(d, CertifyVerdictData):
        if d.certified:
            return f"{v}is certified: all {d.checks_total} checks pass."
        return f"{v}is not certified: {d.checks_passed} of {d.checks_total} checks pass."
    if isinstance(d, FixProposedData):
        return f"Proposed fix for {d.failed_check}. {d.change}"
    if isinstance(d, OutputMadeData):
        return f"{v}wrote the {d.kind.upper()} ({d.rows} rows)." if d.rows is not None else f"{v}wrote {d.kind}."
    return d.text  # NoteData


class Event(_Model):
    """One line of v4/data/runs/<run_id>/events.jsonl. Append-only: a correction is a new event with supersedes."""
    seq: int = Field(..., ge=1, description="1, 2, 3 ... per run, no gaps.")
    ts: AwareDatetime
    run_id: str
    brief_rev: int = Field(..., ge=1)
    stage: Stage
    kind: EventKind
    actor: Actor
    variant_id: str | None = None
    summary: str
    data: dict[str, Any]
    evidence: list[Evidence] = Field(default_factory=list)
    cost: Cost | None = None
    wall_s: float = Field(0.0, ge=0, description="Time the step took.")
    supersedes: int | None = Field(None, ge=1, description="seq of the event this one corrects.")

    @model_validator(mode="after")
    def _typed(self) -> Event:
        want = KIND_STAGE[self.kind]
        if want is not None and self.stage != want:
            raise ValueError(f"{self.kind} belongs to stage {want!r}, not {self.stage!r}")
        EVENT_DATA[self.kind].model_validate(self.data)
        if self.supersedes is not None and self.supersedes >= self.seq:
            raise ValueError("supersedes must name an earlier event")
        return self

    def typed_data(self) -> _Model:
        return EVENT_DATA[self.kind].model_validate(self.data)


GetRunOut.model_rebuild()


# ============================================================================================ registry
# Operation name -> (input model, output model). REST, CLI and MCP generate their argument parsing from this.
OPERATIONS: dict[str, tuple[type[_Model], type[_Model]]] = {
    "validate_brief": (ValidateBriefIn, ValidateBriefOut),
    "start_run": (StartRunIn, StartRunOut),
    "generate_variants": (GenerateVariantsIn, GenerateVariantsOut),
    "propose_layout": (ProposeLayoutIn, ProposeLayoutOut),
    "certify_layout": (CertifyLayoutIn, CertifyLayoutOut),
    "compare_variants": (CompareVariantsIn, CompareVariantsOut),
    "explain_check": (ExplainCheckIn, ExplainCheckOut),
    "get_run": (GetRunIn, GetRunOut),
    "get_outputs": (GetOutputsIn, GetOutputsOut),
    "get_variant": (GetVariantIn, GetVariantOut),
    "generate_build_log": (GenerateBuildLogIn, GenerateBuildLogOut),
    "list_catalog": (ListCatalogIn, ListCatalogOut),
    "list_packers": (ListPackersIn, ListPackersOut),
    "recommend_packers": (RecommendPackersIn, RecommendPackersOut),
}



# ============================================================================================ generated parts (Phase 5)
# generate_part runs an agent-written build123d script in the sandboxed CAD runner (v4/cad/runner.py, its own
# Python 3.13 environment) and checks the part. Appended here, and registered in OPERATIONS below, so this section
# merges as one block.
PartKind = Literal["bracket", "adapter_plate", "panel_standoff"]
PART_CHECKS = ("script_allowed", "time_limit", "memory_limit", "script_ran", "single_solid", "valid_solid",
               "watertight", "min_wall_mm", "print_volume", "envelope")


class GeneratePartIn(_Model):
    kind: PartKind = Field(..., description="What the part is for: bracket, adapter_plate or panel_standoff.")
    script: str = Field(..., min_length=1, max_length=100_000,
                        description="A build123d script that assigns `result` (a Part or Solid). Imports: build123d, "
                                    "math, typing only. No file, network or process access.")
    material: str = Field("pla", description="Material key from v4/cad/materials.json (density and whether it is "
                                             "printed), e.g. pla, petg, pa12, alsi10mg, ti6al4v, al6061.")
    run_id: str | None = Field(None, description="Optional run to note the generated part in.")
    name: str | None = Field(None, max_length=120, description="What to call the part (default from kind and id).")
    timeout_s: float = Field(60.0, gt=0, le=300, description="Wall-clock limit for the sandboxed run, s.")
    memory_mb: int = Field(2048, ge=512, le=8192, description="Memory limit for the sandboxed run, MB.")
    min_wall_mm: float = Field(1.0, ge=0, description="Smallest allowed wall thickness, mm.")
    envelope_mm: Vec3 | None = Field(None, description="Largest allowed size [x, y, z], mm (any axis-aligned "
                                                       "orientation).")
    print_volume_mm: Vec3 = Field(default_factory=lambda: [250.0, 210.0, 210.0],
                                  description="Printer build volume, mm; checked for additive materials only.")
    additive: bool | None = Field(None, description="Printed? Default: the material's usual process.")


class PartFailure(_Model):
    """A generated part's failure: the failure payload with a hint sentence (what to change in the script) instead
    of the layout Hint (which part moves where), and where on the part it was found."""
    check: str
    parts: list[str] = Field(default_factory=list)
    measured: Measured
    limit: Measured
    unit: str
    hint: str | None = None
    at_mm: Vec3 | None = Field(None, description="Where the failure was found, part frame, mm.")


class PartFile(_Model):
    path: str = Field(..., description="Repo-relative when the file is inside the repo, else absolute.")
    sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(..., ge=0)


class UserPartRef(_Model):
    """The t2s-brief/1 user-part form, ready to put in a brief's required_parts."""
    stl_path: str
    mass_g: float = Field(..., gt=0)
    name: str


class GeneratePartOut(_Model):
    part_id: str = Field(..., description="<kind>-<12 hex>, from the script, material and limits (same inputs, "
                                          "same id).")
    kind: PartKind
    valid: bool = Field(..., description="Every check passed.")
    checks_passed: int = Field(..., ge=0)
    checks_total: int = Field(..., ge=0)
    checks: list[CheckResult]
    failures: list[PartFailure]
    files: dict[str, PartFile] = Field(default_factory=dict, description=(
        "script, json, and when built stl, step; a part that fails a check has rejected_stl, rejected_step instead "
        "(for inspection, never for a brief)."))
    script_sha256: str = Field(..., pattern=r"^[0-9a-f]{64}$")
    material: str
    density_g_cm3: float
    additive: bool
    volume_mm3: float | None = None
    mass_g: float | None = Field(None, description="volume x nominal density (solid, 100 % infill).")
    bbox_mm: Vec3 | None = Field(None, description="Size [x, y, z], mm.")
    min_wall_mm: float | None = Field(None, description="Estimate; method in part.json.")
    sandbox: str = Field(..., description="sandbox-exec, or rlimits-only where it is missing.")
    user_part: UserPartRef | None = Field(None, description="Only for a valid part stored inside the repo.")
    labels: list[str] = Field(default_factory=lambda: list(HONESTY_LABELS))

    @model_validator(mode="after")
    def _valid(self) -> GeneratePartOut:
        if self.checks_passed != sum(c.passed for c in self.checks) or self.checks_total != len(self.checks):
            raise ValueError("checks_passed / checks_total disagree with checks[]")
        if self.valid and (self.failures or self.checks_passed != self.checks_total or not self.checks):
            raise ValueError("a valid part has every check passed and no failures")
        if self.user_part is not None and not self.valid:
            raise ValueError("only a valid part is offered as a user part")
        return self


OPERATIONS["generate_part"] = (GeneratePartIn, GeneratePartOut)


# ============================================================================================ real step data (t2s-steps/1)
# get_steps replays what the packer really did for one variant: the order the decoder placed the parts in, and each
# improvement of the best layout found during the search (engine.steps). Appended as one block, like Phase 5.
STEPS_SCHEMA = "t2s-steps/1"
MAX_STEP_FRAMES = 60


class StepScore(_Model):
    """The search's own measure of a layout: cv (constraint violation: parts left out, parts no bracket can hold,
    overflow beyond the end plate / 10 mm, centre of mass outside the CDS box / 10 mm; 0 is none) and g (the
    weighted score of the preset, lower is better; null only when it cannot be computed). Lower cv wins, then g."""
    cv: Finite = Field(..., ge=0)
    g: Finite | None


class StepTouch(_Model):
    """Something the part touches where the decoder put it, at the clearance the packer keeps (not in contact)."""
    what: Literal["wall", "end_plate", "rail", "harness", "part"]
    id: str | None = Field(None, description="The part_id (or static name) touched; null for a wall or end plate.")
    name: str = Field(..., description="Plain name, walls as the default view shows them: 'the bottom end plate', "
                                       "'the far left wall', 'a corner rail', 'the GomSpace NanoCom AX100'.")
    side: Literal["-x", "+x", "-y", "+y", "-z", "+z"] = Field(..., description="The face of this part that touches it.")


class StepBracket(_Model):
    """The part's bracket as the certifier's mount check records it (CubeSat frames only)."""
    ok: bool
    to: str | None = Field(None, description="What it is fixed to, in plain words ('the far right wall', 'a corner "
                                             "rail'); `target` keeps V3's own axis label.")
    type: str | None = Field(None, description="The bracket, as V3 names it ('machined spacer block').")
    gap_mm: Finite | None = Field(None, description="How far the bracket spans, part side to target, mm.")
    how: str = Field(..., description="The certifier's own line, with walls in the screens' words.")
    target: str | None = Field(None, description="The target as V3 labels it, with its axis ('+y wall', 'corner rail "
                                                 "-x+y (+y)').")


class StepWhy(_Model):
    """Why the part went where it did, from the recorded poses only (engine.why). The packer does not record the
    corners it rejected, so this never compares this corner with another."""
    sentence: str = Field(..., description="One or two plain sentences: what it rests on and beside, the used length "
                                           "after it, its bracket.")
    touches: list[StepTouch]
    turned: bool = Field(..., description="True when the pose is not the catalog orientation (orient 0). A fact for "
                                          "the detail only: V3 reports a turned pose for nearly every CubeSat part, so "
                                          "the sentence does not say it.")
    bracket: StepBracket | None = None
    length_mm: Finite = Field(..., description="Used length after this part, mm along z from the bottom end plate "
                                               "(a custom container's -z wall) to the top of the highest part so far, "
                                               "where the decoder put them.")
    length_before_mm: Finite | None = Field(None, description="Used length before this part; null for the first.")
    limit_mm: Finite = Field(..., description="The room's inside length along z, mm.")
    decoded_min_mm: Vec3 = Field(..., description="The part's box where the decoder put it, before any "
                                                  "centre-of-mass shift (equal to the pose when there was none).")
    decoded_max_mm: Vec3


class StepShift(_Model):
    """The centre-of-mass shift after the last part: every part in `moved` went `mm` along `axis` together."""
    mm: Finite
    axis: Literal["z"]
    moved: list[str]
    sentence: str


class StepFrame(_Model):
    """One part going in: its pose in the same shape, frame of reference and units (mm) as get_variant's
    placements, and one short line. `why` (added within t2s-steps/1; absent from old readers' view) says what the
    part touches, whether it was turned, its bracket and the used length after it."""
    part_id: str
    pose: Placement
    note: str
    why: StepWhy | None = None


class StepPlacement(_Model):
    order: list[str] = Field(..., description="part_ids as get_variant names them, in placement order.")
    is_decoder_order: bool = Field(..., description="True only when this is the order the decoder really placed "
                                                    "the parts in; otherwise a display order, and `how` says so.")
    how: str = Field(..., description="One plain sentence or two on where this order comes from.")
    frames: list[StepFrame]
    rule: str | None = Field(None, description="The packer's placement rule in plain words, said once.")
    shift: StepShift | None = Field(None, description="The centre-of-mass shift after the last part, said once; null "
                                                      "when there was none.")

    @model_validator(mode="after")
    def _consistent(self) -> StepPlacement:
        if [f.part_id for f in self.frames] != self.order:
            raise ValueError("frames must follow order, one frame per part")
        if duplicate_ids(self.order):
            raise ValueError("a part is placed twice in order")
        return self


class SearchImprovement(_Model):
    index: int = Field(..., ge=1, description="1-based position among all recorded improvements (\"improvement "
                                              "index of recorded\").")
    evals: Number = Field(..., ge=0, description="Evaluations (box-decode equivalents) used when it was found.")
    score: StepScore
    placed: list[str] = Field(..., description="part_ids placed in this layout, in the decoder's order.")
    poses: dict[str, Placement] = Field(..., description="part_id -> pose, the same shape as get_variant's "
                                                         "placements.")
    note: str

    @model_validator(mode="after")
    def _consistent(self) -> SearchImprovement:
        if set(self.placed) != set(self.poses) or len(self.placed) != len(self.poses):
            raise ValueError("placed and poses must name the same parts")
        if any(k != p.part_id for k, p in self.poses.items()):
            raise ValueError("each pose must be keyed by its own part_id")
        return self


class StepSearch(_Model):
    evals_total: Number = Field(..., ge=0, description="Evaluations the search spent (box-decode equivalents).")
    improvements: list[SearchImprovement] = Field(..., max_length=MAX_STEP_FRAMES)
    recorded: int = Field(..., ge=0, description="Improvements recorded during the search.")
    kept: int = Field(..., ge=0, description="Improvements in `improvements`.")
    dropped: int = Field(..., ge=0, description="recorded - kept: improvements thinned out, never dropped silently.")
    how: str = Field(..., description="What an improvement is and how the frames were thinned.")

    @model_validator(mode="after")
    def _consistent(self) -> StepSearch:
        if self.kept != len(self.improvements) or self.dropped != self.recorded - self.kept:
            raise ValueError("kept must count improvements and dropped must be recorded - kept")
        idx = [i.index for i in self.improvements]
        if idx != sorted(set(idx)) or (idx and (idx[0] != 1 or idx[-1] != self.recorded)):
            raise ValueError("improvements run from the first recorded to the last, in order")
        return self


STEPS_PAGE_MAX = 5                  # frames on one page (about 1.5 kB of text each)
STEPS_IMPROVEMENTS_PAGE_MAX = 2     # improvements on one page (every part's pose: about 4 kB each for 12 parts)


class GetStepsIn(_Model):
    """`detail` (added within t2s-steps/1) picks the answer: "full" (the default, what REST and the browser read) is
    the whole record, GetStepsOut. The others answer GetStepsViewOut, bounded for an agent to read in one go:
    "summary" is the placement order in plain sentences and a short search summary; "frames" and "improvements" are
    pages of the record's own placement frames (at most 5 a page) and search improvements (at most 2 a page, as each
    carries every part's pose), `count` from `start` (1-based)."""
    run_id: str
    variant_id: str
    detail: Literal["full", "summary", "frames", "improvements"] = Field(
        "full", description="full: the whole t2s-steps/1 record. summary: the order the parts went in, one plain "
                            "sentence each, and the search in brief. frames / improvements: a page of the full "
                            "placement frames (pose, touches, bracket) or of the search's improvements (every pose).")
    start: int | None = Field(None, ge=1, description="frames / improvements only: the first one on the page, "
                                                      "1-based (default 1).")
    count: int | None = Field(None, ge=1, le=STEPS_PAGE_MAX, description="frames / improvements only: how many, "
                                                                          f"1 to {STEPS_PAGE_MAX}; a page holds at "
                                                                          f"most {STEPS_PAGE_MAX} frames or "
                                                                          f"{STEPS_IMPROVEMENTS_PAGE_MAX} improvements "
                                                                          "(the default).")

    @model_validator(mode="after")
    def _paged_only(self) -> GetStepsIn:
        if self.detail in ("full", "summary") and (self.start is not None or self.count is not None):
            raise ValueError(f"start and count apply only to detail frames or improvements, not {self.detail}")
        return self


class GetStepsOut(_Model):
    """Read-only: the recorded steps of one variant (contract t2s-steps/1). available is false, with a plain reason,
    for a proposed layout (poses given, nothing searched), a variant packed before V4 recorded steps, one still
    packing, and one whose pack failed or timed out; then order, frames and improvements are empty."""
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True, serialize_by_alias=True)
    run_id: str
    variant_id: str
    schema_: Literal["t2s-steps/1"] = Field(STEPS_SCHEMA, alias="schema")
    available: bool
    reason: str | None
    packer: Packer | None
    seed: int | None
    budget_evals: Number | None
    placement: StepPlacement
    search: StepSearch

    @model_validator(mode="after")
    def _consistent(self) -> GetStepsOut:
        if self.available == (self.reason is not None):
            raise ValueError("a reason is given exactly when steps are not available")
        if not self.available and (self.placement.frames or self.search.improvements):
            raise ValueError("an unavailable answer carries no frames")
        return self


class StepLine(_Model):
    """One part going in, as the summary tells it: the frame's part, its display name and its `why` sentence."""
    step: int = Field(..., ge=1, description="1-based place in the order; the same number as the frame's.")
    part_id: str
    name: str = Field(..., description="The part's display name, as the screens show it.")
    sentence: str = Field(..., description="The frame's why.sentence (what it rests on and beside, the used length "
                                           "after it, its bracket); the frame's note when the record has no facts.")
    length_mm: Finite | None = Field(None, description="Used length after this part, mm (why.length_mm).")


class StepsSearchSummary(_Model):
    """The search in brief. The scores are StepScore (lower cv wins, then lower g)."""
    evals_total: Number = Field(..., ge=0)
    recorded: int = Field(..., ge=0, description="Improvements recorded during the search.")
    kept: int = Field(..., ge=0, description="Improvements kept in the record (the pages of detail improvements).")
    first: StepScore | None = Field(None, description="The first layout the search tried; null when none.")
    last: StepScore | None = Field(None, description="The best layout it found, the one the variant keeps.")
    first_note: str | None = None
    last_note: str | None = None
    sentence: str = Field(..., description="One or two plain sentences on what the search did.")


class StepsPage(_Model):
    start: int = Field(..., ge=1)
    end: int = Field(..., ge=0, description="The last one on this page, 1-based; start - 1 when the page is empty.")
    total: int = Field(..., ge=0, description="Frames, or kept improvements, in the whole record.")
    next_start: int | None = Field(None, description="start for the next page; null on the last.")


class GetStepsViewOut(_Model):
    """get_steps with detail summary, frames or improvements (t2s-steps/1, added within it): the same recorded data
    as GetStepsOut, cut to what an agent reads in one go. The summary carries `steps` (the order, one sentence each),
    the rule, the shift and the search in brief; a page carries the record's own `frames` or `improvements` instead,
    with `page`. `more` says in plain words how to get the rest."""
    model_config = ConfigDict(extra="forbid", validate_by_name=True, validate_by_alias=True, serialize_by_alias=True)
    run_id: str
    variant_id: str
    schema_: Literal["t2s-steps/1"] = Field(STEPS_SCHEMA, alias="schema")
    detail: Literal["summary", "frames", "improvements"]
    available: bool
    reason: str | None
    packer: Packer | None
    seed: int | None
    budget_evals: Number | None
    layout: str = Field(..., description="The layout's plain name, e.g. 'Search layout, try 1 of 3'.")
    view_url: str = Field(..., description="The V4 app's page for the run, where the user can step through it.")
    is_decoder_order: bool
    how: str | None = Field(None, description="Where the order comes from (placement.how).")
    rule: str | None = Field(None, description="The packer's placement rule in plain words, said once.")
    limit_mm: Finite | None = Field(None, description="The room's inside length along z, mm.")
    steps: list[StepLine] = Field(default_factory=list, description="summary only: the placement order.")
    shift: str | None = Field(None, description="The centre-of-mass shift after the last part, in one sentence.")
    search: StepsSearchSummary
    frames: list[StepFrame] = Field(default_factory=list, description="detail frames only: the record's frames.")
    improvements: list[SearchImprovement] = Field(default_factory=list,
                                                  description="detail improvements only: the record's improvements.")
    page: StepsPage | None = None
    more: str = Field(..., description="How to get more, in plain words.")

    @model_validator(mode="after")
    def _consistent(self) -> GetStepsViewOut:
        if self.available == (self.reason is not None):
            raise ValueError("a reason is given exactly when steps are not available")
        if not self.available and (self.steps or self.frames or self.improvements):
            raise ValueError("an unavailable answer carries no steps")
        if self.detail != "summary" and self.steps:
            raise ValueError("only the summary carries steps")
        if self.detail != "frames" and self.frames:
            raise ValueError("only detail frames carries frames")
        if self.detail != "improvements" and self.improvements:
            raise ValueError("only detail improvements carries improvements")
        if (self.page is None) != (self.detail == "summary"):
            raise ValueError("a page comes with frames or improvements, and only then")
        if self.page is not None:
            n = len(self.frames) + len(self.improvements)
            cap = STEPS_PAGE_MAX if self.detail == "frames" else STEPS_IMPROVEMENTS_PAGE_MAX
            if n != self.page.end - self.page.start + 1 or n > cap:
                raise ValueError("a page holds end - start + 1 items, at most 5 frames or 2 improvements")
        if [s.step for s in self.steps] != list(range(1, len(self.steps) + 1)):
            raise ValueError("steps are numbered 1, 2, 3 ... in order")
        return self


# get_steps answers GetStepsOut for detail "full" (the default) and GetStepsViewOut for the others; list_packers
# answers ListPackersOut for detail "full" (the default) and ListPackersSummaryOut for "summary" or a `packer`.
OPERATIONS["get_steps"] = (GetStepsIn, GetStepsOut)


# ============================================================================================ live view (t2s-activity/1, t2s-live-steps/1)
# Not operations: the activity feed and the live packing lines are read by two GET routes (api.py) that watch what
# the operations do. The models document the shapes and the tests validate the files against them.
ACTIVITY_SCHEMA = "t2s-activity/1"
LIVE_STEPS_SCHEMA = "t2s-live-steps/1"


class ActivityError(_Model):
    code: str | None
    message: str


class ActivityLine(_Model):
    """One line of <V4 data>/activity.jsonl: a service call made over MCP, the CLI or REST (the browser's own
    read-only polling is not logged). phase "begin" is written first for a call still running after about 1 s, with no
    result (ok, summary of the result, error and ms are then null or a plain 'working on it' sentence)."""
    seq: int = Field(..., ge=1, description="1, 2, 3, ... with no gaps, across every process writing the file.")
    ts: str = Field(..., description="UTC, ISO 8601 with milliseconds and Z.")
    via: Literal["mcp", "cli", "browser", "rest"]
    op: str
    phase: Literal["begin", "end"]
    run_id: str | None
    variant_id: str | None
    reason: str | None = Field(..., description="The caller's own sentence on why it made the call, or null.")
    args: dict[str, Any] = Field(..., description="The call's arguments, shortened for reading (strings cut to 600 "
                                                  "characters, a large brief to its id, title and mission).")
    ok: bool | None
    summary: str | None = Field(..., description="One plain sentence of what came back (begin: what is running).")
    error: ActivityError | None
    ms: int | None = Field(..., ge=0)


class ActivityOut(_Model):
    items: list[ActivityLine]
    last_seq: int = Field(..., ge=0, description="The seq of the last item returned, or the feed's last seq when "
                                                 "nothing is new: pass it back as since_seq.")


class LiveLine(_Model):
    """One line of <run>/variants/<vid>/steps.live.jsonl: the best layout so far while the variant packs, written at
    each improvement of the best candidate (at most about 5 a second, the final best always)."""
    k: int = Field(..., ge=1, description="1, 2, 3, ... per variant.")
    evals: int = Field(..., ge=0, description="Box-decode equivalents used when this layout was found.")
    evals_budget: int = Field(..., ge=0)
    placed: int = Field(..., ge=0)
    total: int = Field(..., ge=0, description="Packed parts in the variant.")
    placements: list[Placement] = Field(..., description="The variant's own Placement shape (pose and world box).")
    unplaced: list[str]
    moved: list[str] = Field(..., description="Parts whose box changed since the previous line (all, on the first).")
    note: str


class LiveOut(_Model):
    items: list[LiveLine]
    done: bool = Field(..., description="True once the variant has its final record (done, timed out or failed); "
                                        "then its steps (get_steps) are the authority.")


class RunSummary(_Model):
    """One recent run for the waiting screen (GET /api/v4/runs)."""
    run_id: str
    title: str | None = Field(..., description="The brief's title.")
    status: RunStatus
    started_at: str = Field(..., description="When the run was created, ISO 8601 with offset.")
    form_factor: str | None = Field(..., description="3U, 6U, 12U or custom.")


class RunsOut(_Model):
    runs: list[RunSummary] = Field(..., description="Newest first.")


# ============================================================================================ the pipeline
# The team's pipeline (2026-11-16): prompt -> requirements -> subsystems -> layout -> verification -> build package.
# get_pipeline reads one run and says, stage by stage, what was given, what passed, what failed, what has no data
# (not proven) and what nothing checks yet. It reuses V3's Builder analysis (engine.analyse) on exactly the run's
# catalog parts and adds mass properties from the layout. docs/agent/live/PIPELINE-BRIEF.md.
PIPELINE_FORMAT = "t2s-pipeline/1"
StageKey = Literal["prompt", "requirements", "subsystems", "layout", "verification", "build"]
STAGE_KEYS: tuple[str, ...] = ("prompt", "requirements", "subsystems", "layout", "verification", "build")
StageStatus = Literal["given", "pass", "fail", "unproven", "not_checked", "running", "not_applicable"]
ItemStatus = Literal["given", "pass", "fail", "unproven", "not_checked", "not_applicable"]


class PipelineInput(_Model):
    name: str = Field(..., description="The input's symbol or name, as the equation uses it.")
    value: Finite | str | None = None
    unit: str | None = None
    source: str = Field("", description="Where the value comes from (a catalog part, another calculation, "
                                        "an ASSUMED design choice).")


class Software(_Model):
    """One program a check runs, so anyone can rerun or audit it."""
    name: str = Field(..., description="e.g. 'CalculiX', 'FCL (python-fcl)', 'SciPy'.")
    version: str | None = Field(None, description="The version installed where the check ran.")
    licence: str = Field(..., description="e.g. 'GPL-2.0', 'BSD-3-Clause', 'proprietary'.")
    open_source: bool
    url: str | None = None


class Verifier(_Model):
    """How a check is computed: the method in a sentence, the software it runs, and the reference it follows."""
    method: str = Field(..., description="The algorithm in one sentence, e.g. 'Exact mesh-to-mesh distance "
                                         "(bounding-volume hierarchy), rechecked in float64'.")
    software: list[Software] = Field(default_factory=list)
    reference: str | None = Field(None, description="The standard, paper or textbook the method follows.")


class PipelineItem(_Model):
    """One check, calculation or given value inside a stage."""
    key: str = Field(..., description="Stable id, e.g. power.margin or check:min_clearance_mm.")
    title: str
    status: ItemStatus
    value: Finite | str | None = Field(None, description="The value, a number with `unit` or a short text.")
    unit: str | None = None
    limit: str | None = Field(None, description="What the value is held against, in words, e.g. 'at least 20 %'.")
    sentence: str = Field("", description="One plain sentence: what it means for this design.")
    fix: str | None = Field(None, description="What would fix a failure, when the check knows.")
    source: str = Field("", description="Who computed it: the certifier, V3's Builder analysis (with its "
                                        "reference), V4's mass properties, the brief.")
    equation: str | None = None
    inputs: list[PipelineInput] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    checked_by: Verifier | None = Field(None, description="How it is checked: method, software (version, licence, "
                                                         "open source or not) and reference. None for a given value.")


class PipelineGroup(_Model):
    """A toolbox in Verification (fit, mass and balance, power, link, thermal, ...) or a group in another stage."""
    key: str
    title: str
    status: ItemStatus
    sentence: str
    items: list[PipelineItem]


class PipelineStage(_Model):
    key: StageKey
    n: int = Field(..., ge=1, le=6)
    title: str
    status: StageStatus
    answer: str = Field(..., description="The stage's result in a few words, e.g. '3 of 9 fail'.")
    sentence: str = Field(..., description="One plain sentence on what the stage found.")
    on_fail: str | None = Field(None, description="Where a failure here sends the design back, and how.")
    groups: list[PipelineGroup] = Field(default_factory=list)


class MassProperties(_Model):
    """Mass, centre of mass and inertia of the layout as packed (the certifier's centre of mass, V4's inertia)."""
    mass_kg: Finite = Field(..., description="Mass of what is included (see `included`).")
    com_mm: Vec3 = Field(..., description="Centre of mass in the envelope frame (origin at its centre), mm.")
    com_box_mm: Vec3 | None = Field(None, description="Half-widths of the allowed centre-of-mass box around the "
                                                      "envelope centre, mm (CDS), or None when none applies.")
    com_offset_mm: Finite | None = None
    inertia_kgm2: list[Vec3] = Field(..., description="Inertia tensor about the centre of mass, kg·m², "
                                                      "envelope axes.")
    principal_kgm2: Vec3 = Field(..., description="Principal moments of inertia, smallest first, kg·m².")
    principal_axes: list[Vec3] = Field(..., description="Unit vector of each principal axis, same order.")
    box_check_kgm2: Vec3 | None = Field(None, description="Hand check: the moments of a uniform box of the same mass "
                                                          "and outer size (Ixx, Iyy, Izz), kg·m².")
    included: list[str] = Field(..., description="Parts in these numbers, by name.")
    left_out: list[str] = Field(default_factory=list, description="Parts not in these numbers, and why.")
    assumptions: list[str] = Field(default_factory=list)
    source: str


class GetPipelineIn(_Model):
    """`detail`: "full" (REST and the browser) carries every item with its inputs; "summary" (the MCP tool) keeps
    each stage's status and sentence, and only the items that fail, have no data or are not checked yet."""
    run_id: str
    variant_id: str | None = Field(None, description="The layout to verify; the run's best when left out.")
    detail: Literal["full", "summary"] = Field("full", description="full: every item with its inputs. summary: "
                                                                    "stage lines and the items that need work.")


class GetPipelineOut(_Model):
    format: Literal["t2s-pipeline/1"] = PIPELINE_FORMAT
    run_id: str | None = Field(..., description="The run, or None for check_design (a brief, nothing packed yet).")
    variant_id: str | None
    layout_name: str | None = Field(None, description="The layout's plain name, e.g. 'Search layout, try 1 of 3'.")
    run_status: RunStatus | None = Field(..., description="The run's status, or None for check_design.")
    headline: str = Field(..., description="One sentence over the whole pipeline.")
    stages: list[PipelineStage]
    mass_properties: MassProperties | None = None
    disclaimer: str


OPERATIONS["get_pipeline"] = (GetPipelineIn, GetPipelineOut)


class CheckDesignIn(_Model):
    """check_design: the same stages for a brief before anything is packed, so the subsystem, power, link, thermal
    and orbit checks come before the layout, in the team's order. Nothing is written."""
    brief: dict[str, Any] | str = Field(..., description="The brief as JSON (object or text) or a file path.")
    detail: Literal["full", "summary"] = Field("full", description="full: every item with its inputs. summary: "
                                                                    "stage lines and the items that need work.")


OPERATIONS["check_design"] = (CheckDesignIn, GetPipelineOut)


# ============================================================================== structure and vibration
STRUCTURE_FORMAT = "t2s-structure/1"
LaunchEnvironment = Literal["gevs", "spacex", "nanoracks"]


class CheckStructureIn(_Model):
    """check_structure: the layout's structure under launch loads, with V3's solvers. Starts the check if it has not
    run on this layout and environment (about a minute; longer when brackets need designing), else returns the
    result. Call again, or pass wait_s, until status is done."""
    run_id: str
    variant_id: str | None = Field(None, description="The layout; the run's best when left out.")
    environment: LaunchEnvironment = Field("gevs", description="Launch levels: gevs (NASA GSFC-STD-7000B, the "
                                                               "default while no launch is chosen), spacex "
                                                               "(Rideshare guide v11), nanoracks (deployer IDD).")
    wait_s: float = Field(0.0, ge=0.0, le=300.0, description="Wait up to this long for the result.")
    rerun: bool = Field(False, description="Run again even if a result for this layout exists.")


class StructureMount(_Model):
    part_id: str
    part: str = Field(..., description="The part's name.")
    kind: str = Field(..., description="V3's mount kind: direct, machined, metal_am, cradle, clamp, sheet, ...")
    how: str = Field(..., description="How it is held, in V3's words, e.g. 'direct (M3 fasteners + spacer "
                                      "washers)'.")
    gap_mm: Finite
    fasteners: int
    designed: bool = Field(..., description="True when a solid is designed for it (metal-AM bracket, cradle, "
                                            "clamp); a direct mount or spacer block has nothing to design.")


class StructureBracket(_Model):
    part_id: str
    part: str
    kind: str
    status: Literal["queued", "running", "done"]
    passed: bool | None = None
    reason: str | None = None
    label: str | None = None
    mass_g: Finite | None = None
    f1_hz: Finite | None = None
    ms_yield: Finite | None = None
    ms_ult: Finite | None = None
    governing: Any = None
    agreement: Any = Field(None, description="How closely CalculiX and NGSolve agree on this bracket.")
    solvers: Any = None
    seconds: Finite | None = None
    fallback: str | None = Field(None, description="When V3 could not use its first choice of shape, and why.")


class StructureBolt(_Model):
    """The screws of one direct mount, by hand (engine.structure.bolt_hand_check)."""
    part_id: str
    part: str
    mass_kg: Finite
    load_g: Finite = Field(..., description="Quasi-static load at the part's mass (GSFC mass acceleration curve).")
    fasteners: int
    force_per_screw_n: Finite
    ms: Finite = Field(..., description="Smallest margin of safety over tension, shear, bearing and pull-through.")
    governing: str


class StructureMode(_Model):
    f_hz: Finite
    eff_mass_frac: list[Finite] = Field(..., description="Share of the total mass moving in this mode along x, y, "
                                                         "z.")


class StructureMargins(_Model):
    ms_yield: Finite = Field(..., description="Margin of safety on yield; at least 0 passes.")
    ms_ult: Finite
    governing: str = Field(..., description="The load case that gives the smallest margin: static, random limit "
                                            "or random qualification.")
    mass_kg: Finite


class WholeSatellite(_Model):
    f1_hz: Finite | None = Field(..., description="First natural frequency of the satellite held at its rail ends.")
    f1_guidance_hz: Finite
    guidance_source: str
    passed: bool
    frame: StructureMargins | None = None
    mounts: StructureMargins | None = Field(None, description="The mounts and brackets together.")
    max_deflection_mm: Finite | None = None
    max_deflection_axis: str | None = None
    static_g: Finite | None = Field(None, description="Quasi-static load per axis (GSFC mass acceleration curve).")
    total_mass_kg: Finite | None = None
    frame_mass_kg: Finite | None = None
    n_modes: int | None = None
    highest_mode_hz: Finite | None = None
    modes: list[StructureMode] = Field(default_factory=list, description="The first modes (up to twelve).")
    estimated: list[str] = Field(default_factory=list, description="Mounts modelled as their reserved box (no "
                                                                   "designed solid): an estimate.")
    assumed: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class CheckStructureOut(_Model):
    format: Literal["t2s-structure/1"] = STRUCTURE_FORMAT
    run_id: str
    variant_id: str
    layout_name: str | None = None
    environment: LaunchEnvironment
    environment_name: str
    status: Literal["running", "done", "failed"]
    phase: str = Field(..., description="What the check is doing now, in a few words.")
    progress: Finite = Field(..., ge=0.0, le=1.0)
    seconds: Finite
    mounts: list[StructureMount] = Field(default_factory=list)
    brackets: list[StructureBracket] = Field(default_factory=list, description="Brackets designed for this layout "
                                                                               "(empty when every mount is direct).")
    whole_satellite: WholeSatellite | None = None
    bolts: list[StructureBolt] = Field(default_factory=list, description="Screws of the direct mounts, by hand.")
    problem: str | None = Field(None, description="Why the check did not finish, e.g. not enough memory.")
    memory_guard_mb: Finite | None = Field(None, description="Memory the check keeps free for other programs.")
    peak_memory_mb: Finite | None = None
    checked_by: list[Verifier] = Field(default_factory=list)


OPERATIONS["check_structure"] = (CheckStructureIn, CheckStructureOut)


# ============================================================================== a sentence to a brief (V6)
# read_sentence is V6's front end as one operation: fixed code reads a mission sentence, picks one real part per job
# from the catalog with the parts library added, swaps parts a check rules out, and returns a brief for start_run.
# Nothing is packed and nothing is saved. Appended as one block.
class ReadSentenceIn(_Model):
    """read_sentence: a mission sentence to requirements, parts and a brief."""
    sentence: str = Field(..., min_length=3, max_length=2000, description="What the satellite should do, in plain "
                                                                          "words; a size, orbit, payload power or "
                                                                          "launch named in it is used.")
    size_u: float | None = Field(None, description="The CubeSat size in U; read from the sentence when left out.")


class SentencePart(_Model):
    slot: str
    catalog_id: str
    name: str
    qty: int
    why: str | None = None


class ReadSentenceOut(_Model):
    sentence: str
    size: str = Field(..., description="The size the design uses, e.g. 3U.")
    launch: LaunchEnvironment = Field(..., description="The launch levels for check_structure.")
    launch_why: str
    found: list[dict] = Field(..., description="What was read from the sentence: {qid, value, why}.")
    not_used: list[dict] = Field(..., description="Words that set nothing, or ask for something not supported.")
    parts: list[SentencePart]
    missing: list[str] = Field(..., description="Jobs the catalog has no part for.")
    changes: list[dict] = Field(..., description="Every part swap tried, kept or not, with the reason.")
    failing_checks: list[str]
    checks_without_data: int = Field(..., description="Checks no published data can decide.")
    brief: dict | None = Field(None, description="A t2s-brief/1 for validate_brief and start_run; none when the "
                                                 "packer has no frame of this size.")
    disclaimer: str


OPERATIONS["read_sentence"] = (ReadSentenceIn, ReadSentenceOut)


# ================================================================================= what limits the layout
ATTRIBUTION_FORMAT = "t2s-attribution/1"


class AttributeConstraintsIn(_Model):
    """attribute_constraints: which layout rule costs the most, measured by re-running the search with each family of
    rules relaxed in turn (V3's constraint attribution). Starts it if the run has no result (a few minutes), else
    returns the result."""
    run_id: str
    wait_s: float = Field(0.0, ge=0.0, le=600.0, description="Wait up to this long for the result.")
    rerun: bool = Field(False, description="Measure again even if the run has a result.")


class ConstraintRow(_Model):
    family: str = Field(..., description="V3's id: none (all rules), clearances, frame, pcb_stack, harness, "
                                         "mounting, com_box.")
    title: str = Field(..., description="The rule family in plain words.")
    rule: str = Field(..., description="What the rule asks, in a sentence.")
    feasible: bool = Field(..., description="The search found a layout with no violation under these rules.")
    length_used_mm: Finite | None = Field(None, description="How much of the envelope's length the best layout "
                                                            "uses.")
    delta_length_mm: Finite | None = Field(None, description="Relaxed minus all rules; negative: relaxing it saves "
                                                             "length.")
    violation: Finite | None = Field(None, description="The search's violation measure (0: none).")
    delta_violation: Finite | None = None
    com_error_mm: Finite | None = None
    unplaced: int = 0
    seconds: Finite | None = None


class AttributeConstraintsOut(_Model):
    format: Literal["t2s-attribution/1"] = ATTRIBUTION_FORMAT
    run_id: str
    status: Literal["running", "done", "failed"]
    progress: Finite = Field(..., ge=0.0, le=1.0)
    rows: list[ConstraintRow] = Field(default_factory=list, description="The baseline first, then each relaxed "
                                                                        "family.")
    noise_mm: Finite | None = Field(None, description="Used length of the baseline with a second seed minus the "
                                                      "first: smaller differences are noise.")
    largest: str | None = Field(None, description="The rule that costs the most, in a sentence, or that none "
                                                  "stands out from the noise.")
    seed: int | None = None
    generations: int | None = None
    population: int | None = None
    note: str = ""
    problem: str | None = None
    seconds: Finite | None = None
    checked_by: Verifier | None = None


OPERATIONS["attribute_constraints"] = (AttributeConstraintsIn, AttributeConstraintsOut)


# ============================================================================================== harness routes
HARNESS_FORMAT = "t2s-harness/1"


class RouteHarnessIn(_Model):
    """route_harness: a cable for each electrical link between packed parts (power from the power board, data to the
    computer, over the interface both list), routed through the frame's free space and its harness channel. Fast (a
    second); the result is kept with the layout."""
    run_id: str
    variant_id: str | None = Field(None, description="The layout; the run's best when left out.")


class HarnessRoute(_Model):
    id: str
    from_part: str = Field(..., description="Part id of the first end.")
    to_part: str = Field(..., description="Part id of the second end.")
    from_name: str = ""
    to_name: str = ""
    kind: Literal["power", "battery", "data", "image"]
    interface: str = Field("", description="The link: a supply rail, or the data interface both parts list.")
    wires: int = Field(..., ge=1, description="Conductors in the cable (from the interface's definition; ASSUMED).")
    wires_why: str = ""
    routed: bool
    length_mm: Finite | None = None
    in_channel_mm: Finite | None = None
    path_mm: list[Vec3] = Field(default_factory=list)
    problem: str | None = None


class RouteHarnessOut(_Model):
    format: Literal["t2s-harness/1"] = HARNESS_FORMAT
    run_id: str
    variant_id: str
    routes: list[HarnessRoute] = Field(default_factory=list)
    routed: int = 0
    total_length_m: Finite | None = Field(None, description="Sum of every routed cable's length.")
    wire_length_m: Finite | None = Field(None, description="Sum of length times conductors.")
    channel_wires_max: int = Field(0, description="Conductors through the busiest point of the harness channel.")
    channel_thickness_mm: Finite | None = None
    not_routed: list[str] = Field(default_factory=list, description="Links left out and why (parts outside the "
                                                                    "frame, parts with no published interface).")
    assumptions: list[str] = Field(default_factory=list)
    method: str = ""
    seconds: Finite | None = None
    checked_by: Verifier | None = None


OPERATIONS["route_harness"] = (RouteHarnessIn, RouteHarnessOut)


# =============================================================================================== Fusion package
class ExportPackageIn(_Model):
    """export_package: the placed meshes, transforms, the app's results, the fit proof and a draft import script for
    Autodesk Fusion, as one ZIP. Prepared only: no Fusion API call is made."""
    run_id: str
    variant_id: str | None = Field(None, description="The layout; the run's best when left out.")


class ExportPackageOut(_Model):
    format: Literal["t2s-fusion-package/1"] = "t2s-fusion-package/1"
    run_id: str
    variant_id: str
    layout_name: str | None = None
    path: str = Field(..., description="The ZIP on this computer.")
    bytes: int
    files: list[str]
    parts: int
    mounts: int
    designed_brackets: int = Field(..., description="Mounts whose solid was designed (the rest are reserved boxes).")
    boxes: int = Field(..., description="Parts that are simplified boxes, not the maker's CAD.")
    status: str = Field(..., description="Prepared only: what has and has not been done in Fusion.")
    checked_by: Verifier


OPERATIONS["export_package"] = (ExportPackageIn, ExportPackageOut)


# ================================================================ V6's checks and design flow as agent tools (V4+V6)
# Each discipline's checks are their own tool, so an agent (the person's Claude or a stage agent) can ask for one
# discipline, read it and decide, instead of reading the whole pipeline. The items are the same ones get_pipeline
# shows in Verification: V3's Builder analysis, V4's own checks and V6's first estimates (source "V6 estimate").
Discipline = Literal["power", "battery", "thermal", "orbit_life", "radiation"]
DISCIPLINE_OPS = {"check_power": "power", "check_battery": "battery", "check_thermal": "thermal",
                  "check_orbit_life": "orbit_life", "check_radiation": "radiation"}


class DisciplineCheckIn(_Model):
    """check_power, check_battery, check_thermal, check_orbit_life, check_radiation: one discipline's checks on a run,
    every item with its equation, inputs, source and how it is checked. Read-only and fast, except the first
    check_radiation on a run (the dose model, under a minute). A custom box has no orbit: not applicable."""
    run_id: str
    variant_id: str | None = Field(None, description="The layout; the run's best when left out.")


class DisciplineCheckOut(_Model):
    run_id: str
    variant_id: str | None = None
    discipline: Discipline
    status: ItemStatus = Field(..., description="The worst item: fail, then unproven, not_checked, pass, given.")
    answer: str = Field(..., description="The result in a few words, e.g. '1 of 4 fail'.")
    sentence: str = Field(..., description="One plain sentence on what the checks found.")
    items: list[PipelineItem]
    note: str = Field(..., description="Which items are first estimates and what they do not count toward.")


for _op in DISCIPLINE_OPS:
    OPERATIONS[_op] = (DisciplineCheckIn, DisciplineCheckOut)


class WhatWouldWorkIn(_Model):
    """what_would_work: for a run whose energy margin is short, or whose parts do not fit, the changes that would
    work (V6): a bigger size, or the payload on for less of each orbit. Each is found by running the Builder again on
    the run's mission sentence; nothing in the run changes. Up to a minute."""
    run_id: str


class WorkOption(_Model):
    about: Literal["power", "layout"]
    title: str = Field(..., description="The change, e.g. 'Use a 6U'.")
    text: str = Field(..., description="What the Builder found with the change, in a sentence or two.")


class WhatWouldWorkOut(_Model):
    run_id: str
    statement: str = Field(..., description="The mission sentence the options were worked out from.")
    energy_margin_pct: Finite | None = Field(None, description="The run's energy margin now.")
    options: list[WorkOption] = Field(default_factory=list, description="Empty when the power balances and the "
                                                                        "parts fit.")
    note: str


OPERATIONS["what_would_work"] = (WhatWouldWorkIn, WhatWouldWorkOut)


class StartDesignIn(_Model):
    """start_design: V6's whole flow for a mission sentence, in the background. It reads the sentence, picks real parts
    and swaps any a check rules out, packs them (up to three rounds), checks the structure under the sentence's
    launch levels and writes the build package. A satellite takes 5 to 10 minutes, a box under one. One design runs
    at a time. Follow it with get_design."""
    sentence: str = Field(..., min_length=3, max_length=600, description="What the satellite (or box) should do, "
                                                                         "in plain words.")
    size_u: float | None = Field(None, description="The CubeSat size in U; read from the sentence when left out.")
    launch: LaunchEnvironment | None = Field(None, description="Launch levels for the structure check; read from "
                                                               "the sentence when left out, else gevs.")
    structure: bool = Field(True, description="Run the structure check (adds 1 to 4 minutes).")
    parts: list[dict[str, Any]] | None = Field(None, max_length=60, description=(
        "Your own part list, when you are the designer: [{catalog_id, qty, slot}] as a brief's required_parts (start "
        "from the brief read_sentence gives). The flow then checks, packs and draws these parts and swaps none."))


class GetDesignIn(_Model):
    """get_design: where a start_design run is, its steps so far, and when done its run and verdict."""
    design_id: str
    wait_s: float = Field(0.0, ge=0.0, le=30.0, description="Wait up to this long for the design to finish.")


class DesignOut(_Model):
    design_id: str
    sentence: str
    status: Literal["running", "done", "failed"]
    steps: list[str] = Field(default_factory=list, description="What the flow has done so far, in order.")
    seconds: Finite | None = None
    problem: str | None = Field(None, description="Why a failed design stopped.")
    kind: Literal["cubesat", "box"] | None = None
    size: str | None = Field(None, description="e.g. 3U, or the box's inner size.")
    run_id: str | None = Field(None, description="The packing run; every V4 tool takes it (get_pipeline, "
                                                 "check_power, get_steps, ...).")
    variant_id: str | None = None
    certified: bool | None = Field(None, description="Whether the best layout passes every layout check.")
    summary: str | None = Field(None, description="get_pipeline's headline for the design.")
    launch: LaunchEnvironment | None = None
    structure: str | None = Field(None, description="The structure check's status: done, failed or not run.")
    parts: int | None = Field(None, description="Kinds of part chosen.")
    swaps_kept: int | None = Field(None, description="Part swaps the fix loop kept.")
    next: str = ""


OPERATIONS["start_design"] = (StartDesignIn, DesignOut)
OPERATIONS["get_design"] = (GetDesignIn, DesignOut)
