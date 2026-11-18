"""The design-brief format (t2s-brief/1): one JSON file per brief in benchmarks/briefs/.

A brief is what a user would hand T2S: a mission in plain words, a form factor, the parts that must fly and the
constraints a finished layout must meet. Instead of a CubeSat size, a brief may give a custom container: a plain
rectangular box, any size from 10 mm to 20 m a side (`container`, with form_factor "choose"), so other teams can pack
a UAV avionics bay or a lab box with the same packers and checks. `expected` holds the correct answer, so the runner can score briefs that
are meant to be rejected. Units are in the field names (kg, g, mm).

Regenerate the JSON Schema after changing a model:
    cd backend && uv run --frozen python ../benchmarks/brief.py --write-schema
(backend/tests/test_benchmarks.py fails when the committed schema is out of date.)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FORMAT = "t2s-brief/1"
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
BRIEFS_DIR = HERE / "briefs"
SCHEMA_PATH = HERE / "schema" / "brief.schema.json"

Category = Literal["simple", "tight_fit", "deployables", "user_parts", "infeasible", "custom_container"]
FormFactor = Literal["1U", "1.5U", "2U", "3U", "6U", "12U", "choose"]
# What a part does on the spacecraft. The V3 adapter maps each one to Builder slots (backends/v3.py SUBSYSTEM_SLOTS).
Subsystem = Literal["payload", "adcs", "power", "comms", "obc", "gnss", "propulsion", "structure"]

_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAX_USER_MASS_G = 100_000.0     # 100 kg: far above any CubeSat part; catches typos in g vs kg and absurd values
# Custom container sides, mm: 10 mm (smaller holds no catalog part) to 20 m (a hangar-sized box; anything larger is a
# unit mistake, e.g. metres typed as millimetres twice). Walls up to 1 m.
CONTAINER_MIN_MM, CONTAINER_MAX_MM = 10.0, 20_000.0
CONTAINER_WALL_MAX_MM = 1_000.0


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _PartBase(_Strict):
    qty: int = Field(1, ge=1, le=12, description="How many of this part fly.")
    slot: str | None = Field(None, description="Builder slot to put a catalog part in (e.g. 'payload', 'radio_data'). "
                                               "Leave empty to use the default slot for the part's category.")
    subsystem: Subsystem | None = Field(None, description="The part's job on the spacecraft.")


class CatalogPart(_PartBase):
    """A part from the V3 Builder catalog (backend/src/t2s/builder/catalog/data/*.json)."""
    catalog_id: str = Field(..., min_length=1, description="Builder catalog id, e.g. 'simera-sense-multiscape50'.")


class LibraryPart(_PartBase):
    """A part from Dadmehr's 436-part library (satellite_parts/catalog.csv on dadmehr_real_parts_database)."""
    library_id: str = Field(..., min_length=1, description="Library part id as search_parts_library returns it.")


class UserPart(_PartBase):
    """A part the user supplies as a mesh, with its mass."""
    stl_path: str = Field(..., description="Repo-relative path to an .stl file (mm units).")
    mass_g: float = Field(..., gt=0, le=MAX_USER_MASS_G, allow_inf_nan=False,
                          description="Mass of one unit in grams (finite, at most 100 kg).")
    name: str = Field(..., min_length=1, description="What the user calls the part.")

    @field_validator("stl_path")
    @classmethod
    def _repo_relative_stl(cls, v: str) -> str:
        p = Path(v)
        if p.is_absolute() or v.startswith(("/", "\\")) or ".." in p.parts:
            raise ValueError("stl_path must be repo-relative, without '..'")
        if p.suffix.lower() != ".stl":
            raise ValueError("stl_path must name an .stl file")
        return v


RequiredPart = Annotated[CatalogPart | LibraryPart | UserPart,
                         Field(description="One of {catalog_id}, {library_id} or {stl_path, mass_g, name}, "
                                           "plus qty and optional slot/subsystem.")]


# strict: a JSON number only (true or "300" is refused, never read as 1 or 300)
ContainerSide = Annotated[float, Field(ge=CONTAINER_MIN_MM, le=CONTAINER_MAX_MM, allow_inf_nan=False, strict=True)]
HalfWidth = Annotated[float, Field(gt=0, le=CONTAINER_MAX_MM / 2, allow_inf_nan=False, strict=True)]


class Container(_Strict):
    """A custom container: a plain rectangular box the parts are packed into, in place of a CubeSat size. It is not
    a CubeSat frame: no rails, end plates, harness channel or brackets are modelled or checked."""
    inner_mm: list[ContainerSide] = Field(..., min_length=3, max_length=3,
                                          description="Inside size x, y, z in mm, each 10 to 20,000. Parts pack "
                                                      "from the -z face; z is the height for a box that sits on a "
                                                      "floor.")
    wall_mm: float | None = Field(None, ge=0, le=CONTAINER_WALL_MAX_MM, allow_inf_nan=False, strict=True,
                                  description="Wall thickness in mm (0 to 1,000). It only sets the outer size that "
                                              "is drawn; the walls' strength and mass are not modelled.")
    name: str | None = Field(None, min_length=1, max_length=80, description="What the user calls the container, "
                                                                             "e.g. 'UAV avionics bay'.")
    com_box_mm: list[HalfWidth] | None = Field(None, min_length=3, max_length=3,
                                               description="Optional centre-of-mass box: half-widths x, y, z in mm "
                                                           "about the container centre, each at most half the "
                                                           "inside size. When given, the packed parts' centre of "
                                                           "mass must sit inside it.")

    @field_validator("name")
    @classmethod
    def _named(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("name, when given, is not blank")
        return v.strip() if v is not None else v

    @model_validator(mode="after")
    def _com_box_inside(self) -> Container:
        if self.com_box_mm is not None:
            for k, (h, side) in enumerate(zip(self.com_box_mm, self.inner_mm)):
                if h > side / 2 + 1e-9:
                    raise ValueError(f"com_box_mm[{k}] is {h:g} mm, more than half the inside size ({side / 2:g} mm)")
        return self


class Constraints(_Strict):
    max_mass_kg: float | None = Field(None, gt=0, description="Total spacecraft mass limit, kg.")
    com_offset_max_mm: float | None = Field(None, ge=0, description="Largest allowed distance from the centre of "
                                                                    "mass to the target point, mm.")
    min_clearance_mm: float | None = Field(None, ge=0, description="Smallest allowed gap between packed parts, mm.")
    required_subsystems: list[Subsystem] = Field(default_factory=list,
                                                 description="Subsystems the design must include.")


class Preferences(_Strict):
    """Soft wishes. Trade sliders run 0 to 1 (the V3 Builder's own sliders); none of these is a pass/fail check."""
    cost_performance: float | None = Field(None, ge=0, le=1, description="0 lowest cost, 1 best performance.")
    mass_capability: float | None = Field(None, ge=0, le=1, description="0 lightest, 1 most capable.")
    power_efficiency: float | None = Field(None, ge=0, le=1, description="0 ignore power, 1 least power.")
    reliability_cost: float | None = Field(None, ge=0, le=1, description="0 single string, 1 redundant.")
    imaging: float | None = Field(None, ge=0, le=1, description="0 just meet it, 1 sharpest.")
    packaging: float | None = Field(None, ge=0, le=1, description="0 ignore volume, 1 smallest parts.")
    lifetime_years: float | None = Field(None, gt=0, le=15, description="Mission lifetime override, years.")
    note: str = Field("", description="Anything else the user would like, in plain words.")


class Expected(_Strict):
    feasible: bool = Field(..., description="Whether a correct system can deliver a certified layout.")
    reason: str = Field("", description="Why. Required for infeasible briefs: the 'no' a correct system gives.")
    failing_checks: list[str] = Field(default_factory=list,
                                      description="Optional: check names (runner vocabulary) whose failure is the "
                                                  "right reason to reject an infeasible brief.")

    @model_validator(mode="after")
    def _reason_for_no(self) -> Expected:
        if not self.feasible and not self.reason.strip():
            raise ValueError("an infeasible brief needs expected.reason")
        if self.feasible and self.failing_checks:
            raise ValueError("failing_checks is only for infeasible briefs")
        return self


class Brief(_Strict):
    format: Literal["t2s-brief/1"] = FORMAT
    id: str = Field(..., description="Slug; the file is briefs/<id>.json.")
    title: str = Field(..., min_length=1)
    category: Category
    difficulty: int = Field(..., ge=1, le=5, description="1 easy to 5 hard.")
    mission_summary: str = Field(..., min_length=10, description="The mission in plain words, as a user would "
                                                                 "write it.")
    form_factor: FormFactor = Field(..., description="CubeSat size, or 'choose' to let the system pick. With a "
                                                     "container it must be 'choose': the container sets the room.")
    container: Container | None = Field(None, description="A custom container (plain rectangular box) to pack into "
                                                          "instead of a CubeSat size; set form_factor to 'choose'.")
    required_parts: list[RequiredPart] = Field(default_factory=list)
    constraints: Constraints = Field(default_factory=Constraints)
    preferences: Preferences | None = None
    expected: Expected
    notes: str = ""

    @field_validator("id")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not _ID.match(v):
            raise ValueError("id is lower-case letters, digits and dashes")
        return v

    @model_validator(mode="after")
    def _category_matches(self) -> Brief:
        if (self.category == "infeasible") != (not self.expected.feasible):
            raise ValueError("category 'infeasible' and expected.feasible=false go together")
        if self.container is not None and self.form_factor != "choose":
            raise ValueError(f"a brief with a container sets form_factor to 'choose', not {self.form_factor!r}: the "
                             "container, not a CubeSat size, sets the room")
        if self.category == "custom_container" and self.container is None:
            raise ValueError("category 'custom_container' needs a container")
        return self


# ============================================================================================ loading
def load_brief(path: Path | str) -> Brief:
    return Brief.model_validate_json(Path(path).read_text(encoding="utf-8"))


def brief_paths(folder: Path = BRIEFS_DIR) -> list[Path]:
    return sorted(p for p in folder.glob("*.json"))


def load_all(folder: Path = BRIEFS_DIR) -> list[Brief]:
    briefs = [load_brief(p) for p in brief_paths(folder)]
    seen: set[str] = set()
    for b in briefs:
        if b.id in seen:
            raise ValueError(f"duplicate brief id {b.id}")
        seen.add(b.id)
    return briefs


def schema() -> dict:
    s = Brief.model_json_schema()
    s["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    s["$id"] = "https://text-to-spaceship.local/benchmarks/brief.schema.json"
    s["title"] = "T2S design brief (t2s-brief/1)"
    return s


def schema_text() -> str:
    return json.dumps(schema(), indent=2, sort_keys=True) + "\n"


def write_schema(path: Path = SCHEMA_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(schema_text(), encoding="utf-8")
    return path


if __name__ == "__main__":
    if "--write-schema" in sys.argv[1:]:
        print(f"wrote {write_schema()}")
    else:
        for b in load_all():
            print(f"{b.id}: ok")
