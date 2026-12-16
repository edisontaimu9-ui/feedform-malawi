from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Quantity
from app.schemas.data_source import DataSourceOut
from app.schemas.reference import IngredientCategoryOut, NutrientOut

Availability = Literal["available", "limited", "unavailable"]
VerificationStatus = Literal["verified", "unverified", "estimated"]
Pct = Annotated[Quantity, Field(ge=0, le=100)]


class IngredientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=150)]
    category_id: int
    description: str | None = None
    availability_status: Availability = "available"
    default_min_inclusion_pct: Pct | None = None
    default_max_inclusion_pct: Pct | None = None
    max_inclusion_rationale: str | None = None
    quality_notes: str | None = None


class IngredientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=150)] | None = None
    category_id: int | None = None
    description: str | None = None
    availability_status: Availability | None = None
    default_min_inclusion_pct: Pct | None = None
    default_max_inclusion_pct: Pct | None = None
    max_inclusion_rationale: str | None = None
    quality_notes: str | None = None


class NutrientValueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    nutrient_code: str
    value: Annotated[Quantity, Field(ge=0)]
    data_source_id: int
    verification_status: VerificationStatus | None = None
    analysis_date: date | None = None
    notes: str | None = None
    species_code: str | None = None
    # None = select automatically when no value is selected yet; True/False = explicit.
    select: bool | None = None


class NutrientValueUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    value: Annotated[Quantity, Field(ge=0)] | None = None
    data_source_id: int | None = None
    verification_status: VerificationStatus | None = None
    analysis_date: date | None = None
    notes: str | None = None


class NutrientValueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nutrient: NutrientOut
    species_id: int | None
    value: Quantity
    data_source: DataSourceOut
    verification_status: VerificationStatus
    analysis_date: date | None
    is_selected: bool
    notes: str | None


class NutrientEntry(BaseModel):
    """All values held for one nutrient. 'missing' is never a zero."""

    nutrient: NutrientOut
    status: Literal["ok", "missing", "no_selected_value"]
    selected: NutrientValueOut | None
    alternatives: list[NutrientValueOut]


class IngredientSummary(BaseModel):
    id: int
    name: str
    category: IngredientCategoryOut
    availability_status: Availability
    is_active: bool
    default_min_inclusion_pct: Quantity | None
    default_max_inclusion_pct: Quantity | None
    cp: Quantity | None
    me_poultry: Quantity | None
    missing_core_count: int
    updated_at: datetime


class IngredientDetail(BaseModel):
    id: int
    name: str
    category: IngredientCategoryOut
    description: str | None
    availability_status: Availability
    is_active: bool
    default_min_inclusion_pct: Quantity | None
    default_max_inclusion_pct: Quantity | None
    max_inclusion_rationale: str | None
    quality_notes: str | None
    created_at: datetime
    updated_at: datetime
    nutrients: list[NutrientEntry]
    missing_core_nutrients: list[str]
    core_complete: bool
