"""Least-cost feed formulation (Phase 7A): a deterministic linear programme.

Minimise  sum(price_i * x_i)  subject to
  - sum(x_i) = batch                                   (the quantities make up the batch)
  - for each nutrient with limits: min <= sum(x_i * v_i) / batch <= max
  - per ingredient: batch * min_pct / 100 <= x_i <= min(batch * max_pct / 100, available_kg)

Rules:
  - A missing price or nutrient value is never treated as zero. If an ingredient that could
    be used (upper bound above zero) lacks a price, or lacks a value for a nutrient that has
    a limit, nothing is solved and the gaps are listed (status "missing_data").
  - Inputs are exact Decimals (floats are refused). Only the solver works in floating point,
    on fractions of the batch so the result does not depend on the batch size. The answer is
    converted back to Decimal, snapped to exact ingredient bounds, then re-checked against
    every constraint with exact arithmetic. A solution that fails the check is never returned
    as optimal (status "solver_error").
  - Ingredients are sorted by key before solving, so the answer does not depend on input order.

7A returns unrounded quantities. Gram rounding and the strict final check come in 7B.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

import numpy as np
from scipy.optimize import linprog

from app.domain.formulation import Target
from app.domain.nutrition import CalculationError, to_decimal

OptimisationStatus = Literal["optimal", "infeasible", "unbounded", "missing_data", "solver_error"]

# Largest absolute number accepted anywhere; keeps float conversion safe.
MAX_ABS = Decimal("1e12")
# A solution is accepted if every constraint holds within this (relative to max(1, |limit|)).
VERIFY_TOLERANCE = Decimal("1e-6")
_SNAP = 1e-9
_QUANT = Decimal("1e-9")
_HUNDRED = Decimal(100)


@dataclass(frozen=True)
class OptimiserIngredient:
    """`nutrients` holds the selected value per nutrient code; an absent code means no value.
    Inclusion limits are % of the batch (default 0 to 100). `available_kg` caps the quantity."""

    key: str
    name: str
    price_per_kg: Decimal | None
    nutrients: Mapping[str, Decimal] = field(default_factory=dict)
    min_inclusion_pct: Decimal | None = None
    max_inclusion_pct: Decimal | None = None
    available_kg: Decimal | None = None


@dataclass(frozen=True)
class MissingData:
    ingredient_key: str
    ingredient_name: str
    # "price" or a nutrient code.
    item: str


@dataclass(frozen=True)
class OptimisedIngredient:
    key: str
    name: str
    quantity_kg: Decimal
    inclusion_pct: Decimal
    cost: Decimal


@dataclass(frozen=True)
class OptimisationResult:
    status: OptimisationStatus
    message: str
    batch_kg: Decimal
    # The next four are empty or None unless status is "optimal".
    ingredients: tuple[OptimisedIngredient, ...] = ()
    total_cost: Decimal | None = None
    cost_per_kg: Decimal | None = None
    # Value of every nutrient that has a limit, in the nutrient's unit.
    nutrients: Mapping[str, Decimal] = field(default_factory=dict)
    # Filled only for "missing_data".
    missing: tuple[MissingData, ...] = ()


@dataclass(frozen=True)
class _Item:
    ing: OptimiserIngredient
    price: Decimal | None
    nutrients: dict[str, Decimal]
    lower_kg: Decimal
    upper_kg: Decimal

    @property
    def usable(self) -> bool:
        return self.upper_kg > 0


def _validate(
    batch_kg: object,
    ingredients: Sequence[OptimiserIngredient],
    targets: Mapping[str, Target],
) -> tuple[Decimal, list[_Item], dict[str, Target]]:
    issues: list[dict[str, str]] = []

    def number(raw: object, field_name: str, *, positive: bool = False) -> Decimal | None:
        try:
            value = to_decimal(raw, field_name)
        except CalculationError as exc:
            issues.extend(exc.issues)
            return None
        if value < 0 or (positive and value == 0):
            issues.append(
                {
                    "field": field_name,
                    "issue": "must be greater than zero" if positive else "must not be negative",
                }
            )
            return None
        if value > MAX_ABS:
            issues.append({"field": field_name, "issue": "is too large"})
            return None
        return value

    def optional(raw: object | None, field_name: str) -> Decimal | None:
        return None if raw is None else number(raw, field_name)

    batch = number(batch_kg, "batch_kg", positive=True)
    if not ingredients:
        issues.append({"field": "ingredients", "issue": "at least one ingredient is required"})

    clean_targets: dict[str, Target] = {}
    for code, target in targets.items():
        field_name = f"targets.{code}"
        if not code:
            issues.append({"field": "targets", "issue": "nutrient code must not be empty"})
            continue
        if target.minimum is None and target.maximum is None:
            issues.append({"field": field_name, "issue": "needs a minimum, a maximum or both"})
            continue
        low = optional(target.minimum, f"{field_name}.minimum")
        high = optional(target.maximum, f"{field_name}.maximum")
        if low is not None and high is not None and low > high:
            issues.append({"field": field_name, "issue": "minimum is greater than maximum"})
        clean_targets[code] = Target(low, high)

    items: list[_Item] = []
    seen: set[str] = set()
    for i, ing in enumerate(ingredients):
        prefix = f"ingredients[{i}]"
        if not ing.key:
            issues.append({"field": f"{prefix}.key", "issue": "must not be empty"})
        elif ing.key in seen:
            issues.append({"field": f"{prefix}.key", "issue": f"duplicate ingredient '{ing.key}'"})
        seen.add(ing.key)
        price = optional(ing.price_per_kg, f"{prefix}.price_per_kg")
        values: dict[str, Decimal] = {}
        for code, raw in ing.nutrients.items():
            value = number(raw, f"{prefix}.nutrients.{code}")
            if value is not None:
                values[code] = value
        low_pct = optional(ing.min_inclusion_pct, f"{prefix}.min_inclusion_pct") or Decimal(0)
        high_pct = optional(ing.max_inclusion_pct, f"{prefix}.max_inclusion_pct")
        if high_pct is None:
            high_pct = _HUNDRED if ing.max_inclusion_pct is None else None
        available = optional(ing.available_kg, f"{prefix}.available_kg")
        if low_pct > _HUNDRED:
            issues.append({"field": f"{prefix}.min_inclusion_pct", "issue": "must not exceed 100"})
        if high_pct is not None and high_pct > _HUNDRED:
            issues.append({"field": f"{prefix}.max_inclusion_pct", "issue": "must not exceed 100"})
        if batch is None or high_pct is None:
            continue
        lower = batch * low_pct / _HUNDRED
        upper = batch * high_pct / _HUNDRED
        if available is not None:
            upper = min(upper, available)
        if lower > upper:
            issues.append(
                {
                    "field": prefix,
                    "issue": "minimum inclusion is greater than the maximum inclusion "
                    "or the available quantity",
                }
            )
        items.append(_Item(ing, price, values, lower, upper))

    if batch is None or issues:
        raise CalculationError("Invalid optimisation input", issues)
    items.sort(key=lambda item: item.ing.key)
    return batch, items, clean_targets


def _missing(items: Sequence[_Item], targets: Mapping[str, Target]) -> tuple[MissingData, ...]:
    gaps: list[MissingData] = []
    for item in items:
        if not item.usable:
            continue
        if item.price is None:
            gaps.append(MissingData(item.ing.key, item.ing.name, "price"))
        gaps.extend(
            MissingData(item.ing.key, item.ing.name, code)
            for code in sorted(targets)
            if code not in item.nutrients
        )
    return tuple(gaps)


def _solve(
    items: Sequence[_Item], batch: Decimal, targets: Mapping[str, Target]
) -> tuple[int, list[float] | None, str]:
    """Return (scipy status, fractions of the batch, solver message)."""
    cost = np.array([float(i.price or 0) for i in items])
    a_ub: list[np.ndarray] = []
    b_ub: list[float] = []
    for code in sorted(targets):
        row = np.array([float(i.nutrients.get(code, Decimal(0))) for i in items])
        scale = float(np.max(np.abs(row))) or 1.0
        target = targets[code]
        if target.minimum is not None:
            a_ub.append(-row / scale)
            b_ub.append(-float(target.minimum) / scale)
        if target.maximum is not None:
            a_ub.append(row / scale)
            b_ub.append(float(target.maximum) / scale)
    bounds = [(float(i.lower_kg / batch), float(i.upper_kg / batch)) for i in items]
    result = linprog(
        cost,
        A_ub=np.array(a_ub) if a_ub else None,
        b_ub=np.array(b_ub) if b_ub else None,
        A_eq=np.ones((1, len(items))),
        b_eq=np.array([1.0]),
        bounds=bounds,
        method="highs",
    )
    x = None if result.x is None else [float(v) for v in result.x]
    return int(result.status), x, str(result.message)


def _quantities(
    items: Sequence[_Item], fractions: Sequence[float], batch: Decimal
) -> list[Decimal]:
    """Convert solver fractions to kg, clip to the bounds and snap values that sit on a bound."""
    quantities: list[Decimal] = []
    for item, fraction in zip(items, fractions, strict=True):
        lo, hi = float(item.lower_kg / batch), float(item.upper_kg / batch)
        if abs(fraction - lo) <= _SNAP:
            qty = item.lower_kg
        elif abs(fraction - hi) <= _SNAP:
            qty = item.upper_kg
        else:
            qty = (batch * Decimal(repr(fraction))).quantize(_QUANT)
        quantities.append(min(max(qty, item.lower_kg), item.upper_kg))
    return quantities


def _verify(
    items: Sequence[_Item],
    quantities: Sequence[Decimal],
    batch: Decimal,
    targets: Mapping[str, Target],
) -> tuple[dict[str, Decimal], str | None]:
    """Exact re-check of every constraint. Returns nutrient values and the first problem."""
    values: dict[str, Decimal] = {}
    problem: str | None = None
    if abs(sum(quantities) - batch) > VERIFY_TOLERANCE:
        problem = "quantities do not add up to the batch"
    for code in sorted(targets):
        # An ingredient that cannot be used has quantity zero, so a missing value adds nothing.
        total = sum(
            q * i.nutrients.get(code, Decimal(0)) for i, q in zip(items, quantities, strict=True)
        )
        value = total / batch
        values[code] = value
        target = targets[code]
        if target.minimum is not None and value < target.minimum - VERIFY_TOLERANCE * max(
            Decimal(1), abs(target.minimum)
        ):
            problem = problem or f"{code} is below its minimum"
        if target.maximum is not None and value > target.maximum + VERIFY_TOLERANCE * max(
            Decimal(1), abs(target.maximum)
        ):
            problem = problem or f"{code} is above its maximum"
    return values, problem


def optimise_least_cost(
    batch_kg: object,
    ingredients: Sequence[OptimiserIngredient],
    targets: Mapping[str, Target],
) -> OptimisationResult:
    """Find the cheapest mix that meets every limit, or say why none was returned.

    Invalid input raises `CalculationError`. Everything else is a status on the result:
    "optimal", "infeasible" (no mix meets all limits), "unbounded" (cannot normally happen,
    reported rather than hidden), "missing_data" (a price or value is absent) or
    "solver_error" (the solver failed, or its answer did not pass the exact re-check).
    """
    batch, items, clean = _validate(batch_kg, ingredients, targets)

    gaps = _missing(items, clean)
    if gaps:
        return OptimisationResult(
            "missing_data",
            "Prices or nutrient values are missing for ingredients that could be used. "
            "Nothing was calculated: a missing value is never treated as zero.",
            batch,
            missing=gaps,
        )

    code, fractions, solver_message = _solve(items, batch, clean)
    if code == 2:
        return OptimisationResult(
            "infeasible", "No mix of these ingredients meets every limit.", batch
        )
    if code == 3:
        return OptimisationResult("unbounded", "The problem has no lower cost limit.", batch)
    if code != 0 or fractions is None:
        return OptimisationResult("solver_error", f"The solver failed: {solver_message}", batch)

    quantities = _quantities(items, fractions, batch)
    values, problem = _verify(items, quantities, batch, clean)
    if problem is not None:
        return OptimisationResult(
            "solver_error", f"The solver's answer failed the final check: {problem}.", batch
        )

    rows = tuple(
        OptimisedIngredient(
            item.ing.key,
            item.ing.name,
            qty,
            qty / batch * _HUNDRED,
            qty * (item.price or Decimal(0)),
        )
        for item, qty in zip(items, quantities, strict=True)
    )
    total = sum((r.cost for r in rows), Decimal(0))
    return OptimisationResult(
        "optimal",
        "Least-cost formulation found.",
        batch,
        ingredients=rows,
        total_cost=total,
        cost_per_kg=total / batch,
        nutrients=values,
    )
