from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.domain.optimisation.engine import OptimisationResult, OptimisationStatus
from app.schemas.calculation import Kg, TargetIn
from app.schemas.common import Code, DbId
from app.schemas.formulation import Text
from app.schemas.specification import SpecificationRef

Percent = Annotated[float, Field(ge=0, le=100)]


class OptimiseIngredient(BaseModel):
    """Limits left out fall back to the ingredient's recorded defaults."""

    model_config = ConfigDict(extra="forbid")

    ingredient_id: DbId
    supplier_id: DbId | None = None
    min_inclusion_pct: Percent | None = None
    max_inclusion_pct: Percent | None = None
    available_kg: Kg | None = None


class OptimiseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ingredients: Annotated[list[OptimiseIngredient], Field(min_length=1, max_length=100)]
    batch_kg: Kg
    specification_id: DbId | None = None
    targets: Annotated[dict[Code, TargetIn], Field(max_length=60)] = Field(default_factory=dict)
    currency_code: Annotated[str, Field(pattern=r"^[A-Za-z]{3}$")] | None = None
    include_transport: bool | None = None
    price_date: date | None = None
    species_code: Code = "poultry"


class RunSave(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[Text, Field(min_length=1, max_length=150)]
    description: Annotated[Text, Field(max_length=2000)] | None = None


class RunNutrient(BaseModel):
    code: str
    name: str
    unit: str


class RunSummary(BaseModel):
    id: int
    status: OptimisationStatus
    batch_size_kg: float
    currency: str
    formulation_id: int | None
    created_at: datetime


class RunDetail(RunSummary):
    solver: str
    price_date: date
    specification: SpecificationRef | None
    nutrients: list[RunNutrient]
    result: OptimisationResult
    warnings: list[str]
    notice: str
