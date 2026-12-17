from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.calculation import EvaluateRequest
from app.schemas.common import Money, Quantity
from app.schemas.ingredient import VerificationStatus

# No NUL: PostgreSQL cannot store it.
Text = Annotated[str, Field(pattern=r"^[^\x00]*$")]
Adequacy = Literal["meets", "fails", "incomplete_data", "not_assessed"]


class FormulationSave(EvaluateRequest):
    """Inputs only. Every figure that is stored is recalculated on the server."""

    name: Annotated[Text, Field(min_length=1, max_length=150)]
    description: Annotated[Text, Field(max_length=2000)] | None = None

    @field_validator("description")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        """A description of only spaces is no description."""
        return value or None


class FormulationSummary(BaseModel):
    id: int
    name: str
    specification_id: int | None
    # Snapshot taken when saved, so it still reads correctly if the specification is renamed.
    specification_name: str | None
    feeding_stage: str | None
    batch_size_kg: Quantity
    adequacy_status: Adequacy
    currency: str
    total_cost: Money | None
    cost_per_kg: Money | None
    created_at: datetime
    updated_at: datetime


class SavedIngredient(BaseModel):
    ingredient_id: int
    name: str
    quantity_kg: Quantity
    inclusion_pct: Quantity
    price_per_kg: Money | None
    supplier_id: int | None
    supplier_name: str | None


class SavedNutrient(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    value: Quantity | None
    status: Literal["meets", "below_min", "above_max", "no_requirement", "missing_data"]
    minimum: Quantity | None
    maximum: Quantity | None
    missing_ingredients: list[str]
    lowest_verification: VerificationStatus | None


class FormulationDetail(FormulationSummary):
    description: str | None
    method: Literal["manual", "pearson", "optimised"]
    price_date: date
    transport_included: bool
    ingredients: list[SavedIngredient]
    nutrients: list[SavedNutrient]
