from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import Money, Quantity
from app.schemas.ingredient import VerificationStatus

Kg = Annotated[Quantity, Field(ge=0, max_digits=14, decimal_places=3)]
# Bounds match the database column type, so an oversized id is a 422 and never a database error.
DbId = Annotated[int, Field(ge=1, le=2_147_483_647)]
# Reference codes are plain identifiers. This also keeps NUL and other control characters
# away from the database.
Code = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_]+$")]


class AnalyseIngredient(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ingredient_id: DbId
    quantity_kg: Kg
    # Optional: use this supplier's price. Without it the cheapest effective price is used.
    supplier_id: DbId | None = None


class AnalyseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ingredients: Annotated[list[AnalyseIngredient], Field(min_length=1, max_length=100)]
    # Defaults to the 13 core nutrients. Codes come from GET /nutrients.
    nutrient_codes: Annotated[list[Code], Field(min_length=1, max_length=60)] | None = None
    # Defaults to the application's default currency. No currency conversion is ever done.
    currency_code: Annotated[str, Field(pattern=r"^[A-Za-z]{3}$")] | None = None
    # Defaults to the include_transport_in_price application setting.
    include_transport: bool | None = None
    # Prices in effect on this date are used. Defaults to today.
    price_date: date | None = None
    # Species-specific nutrients (e.g. poultry ME) use the values recorded for this species.
    species_code: Code = "poultry"


class SupplierRef(BaseModel):
    id: int
    name: str


class PriceUsed(BaseModel):
    """Which price was applied to an ingredient, and why."""

    status: Literal["priced", "no_price"]
    selection: Literal["supplier_chosen", "lowest_effective_price"] | None
    price_id: int | None
    supplier: SupplierRef | None
    price_per_kg: Money | None
    transport_cost_per_kg: Money | None
    transport_included: bool
    # The price per kg actually used in the cost (price, plus transport when included).
    effective_price_per_kg: Money | None
    availability_status: str | None
    note: str | None


class IngredientLine(BaseModel):
    ingredient_id: int
    name: str
    quantity_kg: Quantity
    inclusion_pct: Quantity
    price: PriceUsed
    cost: Money | None


class ContributionOut(BaseModel):
    ingredient_id: int
    ingredient_name: str
    quantity_kg: Quantity
    # Amount this ingredient adds to 1 kg of the mixture, in the nutrient's unit.
    contribution: Quantity
    share_pct: Quantity | None
    verification: VerificationStatus | None


class NutrientAnalysis(BaseModel):
    code: str
    name: str
    unit: str
    basis: str
    status: Literal["complete", "incomplete"]
    # None when incomplete: a missing value is never counted as zero.
    value: Quantity | None
    display_value: Quantity | None
    covered_pct: Quantity
    missing_ingredients: list[str]
    weakest_verification: VerificationStatus | None
    contributions: list[ContributionOut]


class CostOut(BaseModel):
    status: Literal["complete", "incomplete"]
    currency: str
    total: Money | None
    per_kg: Money | None
    per_50kg: Money | None
    per_100kg: Money | None
    missing_price_ingredients: list[str]


class MissingNutrient(BaseModel):
    nutrient_code: str
    nutrient_name: str
    ingredients: list[str]


class MissingData(BaseModel):
    nutrients: list[MissingNutrient]
    # Ingredients in the batch that have no price.
    prices: list[str]


class DataQuality(BaseModel):
    nutrients_requested: int
    nutrients_complete: int
    nutrients_incomplete: int
    # Least reliable status behind any calculated value (verified > unverified > estimated).
    weakest_verification: VerificationStatus | None
    # True only when every requested nutrient is complete and built from verified values.
    fully_verified: bool


class AnalyseResponse(BaseModel):
    price_date: date
    currency: str
    total_kg: Quantity
    ingredients: list[IngredientLine]
    nutrients: list[NutrientAnalysis]
    cost: CostOut
    missing_data: MissingData
    data_quality: DataQuality
    warnings: list[str]
    notice: str


Concentration = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]


class PearsonInput(BaseModel):
    """One side of the square: a stored ingredient, or a typed-in concentration."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ingredient_id: DbId | None = None
    value: Concentration | None = None
    # Label for a typed-in value.
    name: Annotated[str, Field(min_length=1, max_length=120)] | None = None

    @model_validator(mode="after")
    def _one_source(self) -> "PearsonInput":
        if (self.ingredient_id is None) == (self.value is None):
            raise ValueError("Give either ingredient_id or value, not both")
        if self.ingredient_id is not None and self.name is not None:
            raise ValueError("name is only used with a typed-in value")
        return self


class PearsonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a: PearsonInput
    b: PearsonInput
    target: Concentration
    batch_kg: Kg
    nutrient_code: Code = "cp"
    species_code: Code = "poultry"


class PearsonShareOut(BaseModel):
    ingredient_id: int | None
    name: str
    source: Literal["stored", "entered"]
    # None for typed-in values: nothing is known about where they came from.
    verification: VerificationStatus | None
    concentration: Quantity
    parts: Quantity
    inclusion_pct: Quantity
    quantity_kg: Quantity


class PearsonResponse(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    basis: str
    target: Quantity
    batch_kg: Quantity
    total_parts: Quantity
    a: PearsonShareOut
    b: PearsonShareOut
    notice: str


class TargetIn(BaseModel):
    """Caller-supplied limits for one nutrient, in the nutrient's unit. Inclusive."""

    model_config = ConfigDict(extra="forbid")

    minimum: Concentration | None = None
    maximum: Concentration | None = None


class EvaluateRequest(AnalyseRequest):
    """An analysis plus the intended batch size and the targets to check it against."""

    batch_kg: Kg
    # No defaults: nutrient requirements are never assumed. May be empty (totals check only).
    targets: Annotated[dict[Code, TargetIn], Field(max_length=60)] = Field(default_factory=dict)


class BatchCheckOut(BaseModel):
    batch_kg: Quantity
    total_kg: Quantity
    # total - batch: positive means too much, negative means still to add.
    difference_kg: Quantity
    balanced: bool


class NutrientCheckOut(BaseModel):
    nutrient_code: str
    nutrient_name: str
    unit: str
    status: Literal["meets", "below_min", "above_max", "missing_data"]
    value: Quantity | None
    minimum: Quantity | None
    maximum: Quantity | None
    # Distance outside the broken limit; None when nothing was broken or data is missing.
    gap: Quantity | None


class EvaluationOut(BaseModel):
    status: Literal["meets", "fails", "incomplete_data", "batch_mismatch", "not_assessed"]
    batch: BatchCheckOut
    checks: list[NutrientCheckOut]


class EvaluateResponse(AnalyseResponse):
    evaluation: EvaluationOut
