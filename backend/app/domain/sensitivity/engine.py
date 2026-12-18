"""Sensitivity analysis building blocks (Phase 8E).

A scenario is the base problem with a few inputs changed (a price, an ingredient made
unavailable, an ingredient added, a nutrient limit moved). Each scenario is solved again by the
ordinary least-cost optimiser; nothing here approximates or extrapolates. This module only

  - applies the simple input changes to optimiser ingredients, and
  - compares two solved mixes.

Rules:
  - A missing price stays missing. A price change never turns "no price" into a number.
  - Two mixes are compared only when both are `optimal`, because only an optimal result is a
    formulation that meets every limit it was given.
  - Differences are scenario minus base, exact, in the units of the results (nothing rounded).
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal

from app.domain.nutrition import CalculationError
from app.domain.optimisation import OptimisationResult, OptimiserIngredient

_HUNDRED = Decimal(100)

ShiftStatus = Literal["entered", "left", "changed", "unchanged"]


def scale_price(ingredient: OptimiserIngredient, change_pct: Decimal) -> OptimiserIngredient:
    """Price changed by a percentage (+20 is a rise of 20%). Must be above -100."""
    if change_pct <= -_HUNDRED:
        raise CalculationError(
            "Invalid price change",
            [{"field": "change_pct", "issue": "must be greater than -100"}],
        )
    if ingredient.price_per_kg is None:
        return ingredient
    price = ingredient.price_per_kg * (_HUNDRED + change_pct) / _HUNDRED
    return replace(ingredient, price_per_kg=price)


def shift_price(ingredient: OptimiserIngredient, amount_per_kg: Decimal) -> OptimiserIngredient:
    """Price moved by a fixed amount per kg (used for the transport part of a price)."""
    if ingredient.price_per_kg is None:
        return ingredient
    price = ingredient.price_per_kg + amount_per_kg
    if price < 0:
        raise CalculationError(
            "Invalid price change",
            [{"field": ingredient.name, "issue": "the changed price would be negative"}],
        )
    return replace(ingredient, price_per_kg=price)


def mark_unavailable(ingredient: OptimiserIngredient) -> OptimiserIngredient:
    """The ingredient can no longer be used: none of it is available."""
    return replace(ingredient, available_kg=Decimal(0))


@dataclass(frozen=True)
class IngredientShift:
    """One ingredient's quantity in the base mix and in the scenario mix."""

    key: str
    name: str
    base_kg: Decimal
    scenario_kg: Decimal
    change_kg: Decimal
    base_pct: Decimal
    scenario_pct: Decimal
    change_pct_points: Decimal
    status: ShiftStatus


@dataclass(frozen=True)
class MixComparison:
    """Scenario minus base. Positive cost figures mean the scenario costs more."""

    cost_per_kg_change: Decimal
    # None when the base cost is zero (a percentage of zero is not defined).
    cost_per_kg_change_pct: Decimal | None
    total_cost_change: Decimal
    cost_per_50kg_change: Decimal
    cost_per_100kg_change: Decimal
    mix_changed: bool
    # Every ingredient used in either mix, in key order.
    ingredients: tuple[IngredientShift, ...]


def compare_mixes(base: OptimisationResult, scenario: OptimisationResult) -> MixComparison | None:
    """Compare two optimal results for the same batch. None unless both are optimal."""
    if base.status != "optimal" or scenario.status != "optimal":
        return None
    if base.batch_kg != scenario.batch_kg:
        issue = "results are for different batches"
        raise CalculationError("Different batches", [{"field": "batch_kg", "issue": issue}])
    costs = (
        (base.total_cost, scenario.total_cost),
        (base.cost_per_kg, scenario.cost_per_kg),
        (base.cost_per_50kg, scenario.cost_per_50kg),
        (base.cost_per_100kg, scenario.cost_per_100kg),
    )
    if any(old is None or new is None for old, new in costs):
        issue = "a cost figure is missing"
        raise CalculationError("Incomplete optimal result", [{"field": "result", "issue": issue}])
    (total, total_new), (per_kg, per_kg_new), (bag, bag_new), (hundred, hundred_new) = (
        (Decimal(old or 0), Decimal(new or 0)) for old, new in costs
    )

    before = {i.key: i for i in base.ingredients}
    after = {i.key: i for i in scenario.ingredients}
    rows: list[IngredientShift] = []
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        base_kg = old.quantity_kg if old else Decimal(0)
        scenario_kg = new.quantity_kg if new else Decimal(0)
        if base_kg == 0 and scenario_kg == 0:
            continue
        status: ShiftStatus
        if base_kg == 0:
            status = "entered"
        elif scenario_kg == 0:
            status = "left"
        elif base_kg == scenario_kg:
            status = "unchanged"
        else:
            status = "changed"
        base_pct = old.inclusion_pct if old else Decimal(0)
        scenario_pct = new.inclusion_pct if new else Decimal(0)
        named = new or old
        rows.append(
            IngredientShift(
                key=key,
                name=named.name if named else key,
                base_kg=base_kg,
                scenario_kg=scenario_kg,
                change_kg=scenario_kg - base_kg,
                base_pct=base_pct,
                scenario_pct=scenario_pct,
                change_pct_points=scenario_pct - base_pct,
                status=status,
            )
        )
    change = per_kg_new - per_kg
    return MixComparison(
        cost_per_kg_change=change,
        cost_per_kg_change_pct=None if per_kg == 0 else change / per_kg * _HUNDRED,
        total_cost_change=total_new - total,
        cost_per_50kg_change=bag_new - bag,
        cost_per_100kg_change=hundred_new - hundred,
        mix_changed=any(row.status != "unchanged" for row in rows),
        ingredients=tuple(rows),
    )
