"""Plain data structures for the nutritional calculation engine.

The engine is deliberately independent of the database and the web layer: it receives
ingredient quantities, selected nutrient values and prices, and returns exact `Decimal`
results. All quantities are in kilograms; nutrient values are on the as-fed basis, in the
unit of the nutrient (e.g. % or kcal/kg).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

VerificationStatus = Literal["verified", "unverified", "estimated"]

# Weakest last. Used to report the least reliable data behind a calculated value.
VERIFICATION_ORDER: tuple[VerificationStatus, ...] = ("verified", "unverified", "estimated")


class CalculationError(ValueError):
    """Invalid calculation input. `issues` lists each problem as {"field", "issue"}."""

    def __init__(self, message: str, issues: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or [{"field": "", "issue": message}]


@dataclass(frozen=True)
class IngredientInput:
    """One ingredient in a formulation.

    `nutrients` holds the *selected* value per nutrient code. A nutrient that is absent has
    no value; it is never treated as zero. `price_per_kg` is the price the caller has chosen
    to use (for example price plus transport); None means no price is known.
    """

    key: str
    name: str
    quantity_kg: Decimal
    nutrients: Mapping[str, Decimal] = field(default_factory=dict)
    price_per_kg: Decimal | None = None
    verification: Mapping[str, VerificationStatus] = field(default_factory=dict)


@dataclass(frozen=True)
class Contribution:
    ingredient_key: str
    ingredient_name: str
    quantity_kg: Decimal
    # Amount this ingredient adds to one kg of the mixture, in the nutrient's unit.
    contribution: Decimal
    # Share of the mixture's value, in %. None when the nutrient total is incomplete.
    share_pct: Decimal | None
    verification: VerificationStatus | None


@dataclass(frozen=True)
class NutrientResult:
    code: str
    unit: str
    status: Literal["complete", "incomplete"]
    # None when incomplete: a missing value is never counted as zero.
    value: Decimal | None
    display_value: Decimal | None
    missing_ingredients: tuple[str, ...]
    # Share of the batch weight (in %) whose ingredients have a value for this nutrient.
    covered_pct: Decimal
    # Least reliable verification status among contributing values (None if none recorded).
    weakest_verification: VerificationStatus | None
    contributions: tuple[Contribution, ...]


@dataclass(frozen=True)
class IngredientShare:
    key: str
    name: str
    quantity_kg: Decimal
    inclusion_pct: Decimal


@dataclass(frozen=True)
class CostResult:
    status: Literal["complete", "incomplete"]
    currency: str
    # None when any ingredient in the batch has no price.
    total: Decimal | None
    per_kg: Decimal | None
    per_50kg: Decimal | None
    per_100kg: Decimal | None
    missing_price_ingredients: tuple[str, ...]
    # Per-ingredient cost (quantity x price) where a price is known.
    by_ingredient: Mapping[str, Decimal]


@dataclass(frozen=True)
class FormulationAnalysis:
    total_kg: Decimal
    ingredients: tuple[IngredientShare, ...]
    nutrients: Mapping[str, NutrientResult]
    cost: CostResult
