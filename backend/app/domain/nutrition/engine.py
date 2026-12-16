"""Weighted-average nutritional analysis and cost of a feed formulation.

Method (docs/FORMULATION_METHODOLOGY.md section 1), for nutrient n over ingredients i:

    C_n = sum(q_i * v_in) / sum(q_i)

Every calculation uses `Decimal`. If an ingredient that is in the batch (q_i > 0) has no value
for a nutrient, that nutrient is reported as incomplete. It is never computed by treating
the missing value as zero.
"""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from decimal import Decimal, InvalidOperation

from app.domain.nutrition.models import (
    VERIFICATION_ORDER,
    CalculationError,
    Contribution,
    CostResult,
    FormulationAnalysis,
    IngredientInput,
    IngredientShare,
    NutrientResult,
    VerificationStatus,
)
from app.domain.nutrition.units import round_for_display, round_half_up

HUNDRED = Decimal(100)
BAG_KG = Decimal(50)
BATCH_100_KG = Decimal(100)


def to_decimal(value: object, field: str) -> Decimal:
    """Accept int, str or Decimal. Floats are refused: their binary error would creep into
    nutritional results, so callers must pass exact decimals."""
    if isinstance(value, bool) or isinstance(value, float):
        raise CalculationError(
            f"{field}: pass an exact decimal (int, str or Decimal), not {type(value).__name__}",
            [{"field": field, "issue": "must be an exact decimal, not a float or bool"}],
        )
    try:
        result = Decimal(value) if isinstance(value, Decimal | int) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise CalculationError(
            f"{field}: not a number", [{"field": field, "issue": "not a number"}]
        ) from exc
    if not result.is_finite():
        raise CalculationError(
            f"{field}: must be finite", [{"field": field, "issue": "must be a finite number"}]
        )
    return result


def _normalise(ingredients: Sequence[IngredientInput]) -> list[IngredientInput]:
    """Validate every number and return copies holding exact Decimals."""
    issues: list[dict[str, str]] = []
    result: list[IngredientInput] = []
    seen: set[str] = set()
    for i, ing in enumerate(ingredients):
        prefix = f"ingredients[{i}]"
        if ing.key in seen:
            issues.append({"field": f"{prefix}.key", "issue": f"duplicate ingredient '{ing.key}'"})
        seen.add(ing.key)
        try:
            qty = to_decimal(ing.quantity_kg, f"{prefix}.quantity_kg")
            if qty < 0:
                issues.append({"field": f"{prefix}.quantity_kg", "issue": "must not be negative"})
            values: dict[str, Decimal] = {}
            for code, val in ing.nutrients.items():
                number = to_decimal(val, f"{prefix}.nutrients.{code}")
                if number < 0:
                    issues.append(
                        {"field": f"{prefix}.nutrients.{code}", "issue": "must not be negative"}
                    )
                values[code] = number
            price: Decimal | None = None
            if ing.price_per_kg is not None:
                price = to_decimal(ing.price_per_kg, f"{prefix}.price_per_kg")
                if price <= 0:
                    issues.append(
                        {"field": f"{prefix}.price_per_kg", "issue": "must be greater than zero"}
                    )
            result.append(replace(ing, quantity_kg=qty, nutrients=values, price_per_kg=price))
        except CalculationError as exc:
            issues.extend(exc.issues)
    if issues:
        raise CalculationError("Invalid formulation input", issues)
    return result


def _weakest(statuses: Sequence[VerificationStatus]) -> VerificationStatus | None:
    if not statuses:
        return None
    return max(statuses, key=VERIFICATION_ORDER.index)


def calculate_nutrient(
    code: str, unit: str, ingredients: Sequence[IngredientInput], total_kg: Decimal
) -> NutrientResult:
    present = [ing for ing in ingredients if ing.quantity_kg > 0]
    with_value = [ing for ing in present if code in ing.nutrients]
    missing = tuple(ing.name for ing in present if code not in ing.nutrients)

    covered_kg = sum((ing.quantity_kg for ing in with_value), Decimal(0))
    covered_pct = covered_kg / total_kg * HUNDRED
    weakest = _weakest([ing.verification[code] for ing in with_value if code in ing.verification])

    complete = not missing
    total_amount = sum((ing.quantity_kg * ing.nutrients[code] for ing in with_value), Decimal(0))
    value: Decimal | None = total_amount / total_kg if complete else None

    contributions = []
    for ing in with_value:
        contribution = ing.quantity_kg * ing.nutrients[code] / total_kg
        share = contribution / value * HUNDRED if value else None
        contributions.append(
            Contribution(
                ingredient_key=ing.key,
                ingredient_name=ing.name,
                quantity_kg=ing.quantity_kg,
                contribution=contribution,
                share_pct=share,
                verification=ing.verification.get(code),
            )
        )

    return NutrientResult(
        code=code,
        unit=unit,
        status="complete" if complete else "incomplete",
        value=value,
        display_value=round_for_display(value, unit) if value is not None else None,
        missing_ingredients=missing,
        covered_pct=covered_pct,
        weakest_verification=weakest,
        contributions=tuple(contributions),
    )


def calculate_cost(
    ingredients: Sequence[IngredientInput],
    total_kg: Decimal,
    currency: str,
    minor_units: int = 2,
) -> CostResult:
    present = [ing for ing in ingredients if ing.quantity_kg > 0]
    missing = tuple(ing.name for ing in present if ing.price_per_kg is None)
    by_ingredient = {
        ing.key: ing.quantity_kg * ing.price_per_kg
        for ing in present
        if ing.price_per_kg is not None
    }
    if missing:
        return CostResult(
            status="incomplete",
            currency=currency,
            total=None,
            per_kg=None,
            per_50kg=None,
            per_100kg=None,
            missing_price_ingredients=missing,
            by_ingredient=by_ingredient,
        )
    total = sum(by_ingredient.values(), Decimal(0))
    per_kg = total / total_kg
    return CostResult(
        status="complete",
        currency=currency,
        total=round_half_up(total, minor_units),
        per_kg=round_half_up(per_kg, minor_units),
        per_50kg=round_half_up(per_kg * BAG_KG, minor_units),
        per_100kg=round_half_up(per_kg * BATCH_100_KG, minor_units),
        missing_price_ingredients=(),
        by_ingredient={k: round_half_up(v, minor_units) for k, v in by_ingredient.items()},
    )


def analyse_formulation(
    ingredients: Sequence[IngredientInput],
    nutrient_units: Mapping[str, str],
    *,
    currency: str = "MWK",
    currency_minor_units: int = 2,
) -> FormulationAnalysis:
    """Analyse a batch. `nutrient_units` maps each nutrient code to calculate to its unit.

    Raises CalculationError for negative or non-finite numbers, duplicate ingredients, an
    empty batch, or a batch whose total weight is zero.
    """
    if not ingredients:
        raise CalculationError("A formulation needs at least one ingredient")
    ingredients = _normalise(ingredients)
    total_kg = sum((ing.quantity_kg for ing in ingredients), Decimal(0))
    if total_kg <= 0:
        raise CalculationError(
            "Total batch weight must be greater than zero",
            [{"field": "ingredients", "issue": "total quantity must be greater than zero"}],
        )

    shares = tuple(
        IngredientShare(
            key=ing.key,
            name=ing.name,
            quantity_kg=ing.quantity_kg,
            inclusion_pct=ing.quantity_kg / total_kg * HUNDRED,
        )
        for ing in ingredients
    )
    nutrients = {
        code: calculate_nutrient(code, unit, ingredients, total_kg)
        for code, unit in nutrient_units.items()
    }
    cost = calculate_cost(ingredients, total_kg, currency, currency_minor_units)
    return FormulationAnalysis(
        total_kg=total_kg, ingredients=shares, nutrients=nutrients, cost=cost
    )
