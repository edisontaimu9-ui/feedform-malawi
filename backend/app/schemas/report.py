from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import Money, Quantity
from app.schemas.formulation import Adequacy as AdequacyStatus
from app.schemas.ingredient import VerificationStatus

RequirementStatus = Literal["meets", "below_min", "above_max", "no_requirement", "missing_data"]


class ReportSpecification(BaseModel):
    """The specification as recorded now. `changed_since_saved` says whether that differs."""

    id: int
    name: str
    version: str
    saved_as: str | None
    status: str
    feeding_stage: str
    breed_or_strain: str | None
    source_title: str
    source_type: str
    source_type_label: str
    publisher: str | None
    publication_year: int | None
    edition: str | None
    digestible_basis: str | None
    is_user_edited: bool
    changed_since_saved: bool


class ReportIngredient(BaseModel):
    ingredient_id: int
    name: str
    quantity_kg: Quantity
    inclusion_pct: Quantity
    price_per_kg: Money | None
    supplier_name: str | None


class ReportNutrient(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    unit_label: str
    value: Quantity | None
    minimum: Quantity | None
    maximum: Quantity | None
    status: RequirementStatus
    status_label: str
    missing_ingredients: list[str]
    lowest_verification: VerificationStatus | None
    lowest_verification_label: str | None


class ReportAdequacy(BaseModel):
    status: AdequacyStatus
    label: str
    statement: str
    not_met: list[str]
    data_missing: list[str]


class ReportCost(BaseModel):
    status: Literal["complete", "incomplete"]
    currency: str
    total: Money | None
    per_kg: Money | None
    per_50kg: Money | None
    per_100kg: Money | None
    missing_price_ingredients: list[str]


class ReportSource(BaseModel):
    id: int
    source_type: str
    source_type_label: str
    title: str
    publisher: str | None
    publication_year: int | None
    edition: str | None
    url: str | None
    lab_name: str | None
    sample_reference: str | None


class ReportSourcedValue(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    unit_label: str
    value: Quantity
    source_id: int
    verification_status: VerificationStatus
    verification_label: str
    analysis_date: date | None
    changed_since_saved: bool


class ReportIngredientSources(BaseModel):
    ingredient_id: int
    name: str
    values: list[ReportSourcedValue]


class ReportDocument(BaseModel):
    formulation_id: int
    name: str
    description: str | None
    method: Literal["manual", "pearson", "optimised"]
    generated_on: date
    saved_at: datetime
    feeding_stage: str | None
    batch_size_kg: Quantity
    currency: str
    price_date: date
    transport_included: bool
    specification: ReportSpecification | None
    ingredients: list[ReportIngredient]
    nutrients: list[ReportNutrient]
    adequacy: ReportAdequacy
    cost: ReportCost
    # Sources as recorded now (see `notes` when values changed after the formulation was saved).
    data_sources: list[ReportSource]
    ingredient_sources: list[ReportIngredientSources]
    notes: list[str]
    notice: str
