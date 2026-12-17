from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import DbId, Money, Quantity
from app.schemas.formulation import Adequacy


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    formulation_ids: Annotated[list[DbId], Field(min_length=2, max_length=6)]

    @field_validator("formulation_ids")
    @classmethod
    def _distinct(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise ValueError("Each formulation can appear only once")
        return value


class CompareIssue(BaseModel):
    code: str
    message: str


class ComparedFormulation(BaseModel):
    id: int
    name: str
    method: Literal["manual", "pearson", "optimised"]
    adequacy_status: Adequacy
    specification_name: str | None
    feeding_stage: str | None
    batch_size_kg: Quantity
    currency: str
    price_date: date
    transport_included: bool
    total_cost: Money | None
    cost_per_kg: Money | None
    cost_per_50kg: Money | None
    cost_per_100kg: Money | None
    rank: int | None
    difference_per_kg: Money | None
    difference_pct: Quantity | None
    issues: list[CompareIssue]


class IngredientEntry(BaseModel):
    quantity_kg: Quantity
    inclusion_pct: Quantity
    price_per_kg: Money | None
    supplier_name: str | None


class IngredientComparison(BaseModel):
    ingredient_id: int
    name: str
    # One entry per formulation, in the order of `formulations`; null when it is not used.
    entries: list[IngredientEntry | None]


class NutrientEntry(BaseModel):
    value: Quantity | None
    status: Literal["meets", "below_min", "above_max", "no_requirement", "missing_data"]
    minimum: Quantity | None
    maximum: Quantity | None


class NutrientComparison(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    entries: list[NutrientEntry | None]


class FormulationComparison(BaseModel):
    formulations: list[ComparedFormulation]
    cheapest_formulation_id: int | None
    ingredients: list[IngredientComparison]
    nutrients: list[NutrientComparison]
    notes: list[str]
    notice: str
