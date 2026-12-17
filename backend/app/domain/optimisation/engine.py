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

Whole grams (7B): the solver's answer is rounded to the gram so that the quantities add up
to the batch exactly, then every limit is checked again with exact arithmetic and no
tolerance. If rounding breaks a limit, the problem is solved again with each nutrient limit
moved inward by the most that rounding can shift it (plus a small solver margin), and the
result is flagged `tightened_for_rounding`. If that also fails the status is
"rounding_failed" (the method does not search every whole-gram mix). The batch must be a
whole number of grams.

Binding constraints and margins (7C): a limit is binding when the solver's own answer sits on
it (within a small tolerance), meaning it is what stops the cost falling further. Margins are
reported on the final whole-gram values, so they are exact distances to the original limits.

Infeasibility diagnosis (7D): an "infeasible" result carries a `diagnosis` (see diagnosis.py)
naming a set of limits that cannot all be met together, what each nutrient can reach with the
ingredient limits alone, and what changing a single limit would take.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import Literal

import numpy as np
from scipy.optimize import linprog

from app.domain.formulation import Target
from app.domain.nutrition import CalculationError, to_decimal
from app.domain.optimisation.diagnosis import InfeasibilityDiagnosis, diagnose

OptimisationStatus = Literal[
    "optimal", "infeasible", "unbounded", "missing_data", "solver_error", "rounding_failed"
]

# Largest absolute number accepted anywhere; keeps float conversion safe.
MAX_ABS = Decimal("1e12")
# A solution is accepted if every constraint holds within this (relative to max(1, |limit|)).
VERIFY_TOLERANCE = Decimal("1e-6")
_SNAP = 1e-9
_BATCH_SLACK = Decimal("1e-6")
_QUANT = Decimal("1e-9")
_HUNDRED = Decimal(100)
# Quantities are recorded to the gram.
GRAM = Decimal("0.001")
# Extra room, relative to the largest value in a nutrient row, for the solver's own tolerance.
_SOLVER_MARGIN = Decimal("1e-6")
# An ingredient is "at" a bound when within this share of the batch of it.
_BOUND_TOLERANCE = Decimal("1e-7")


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


IngredientLimitKind = Literal["minimum_inclusion", "maximum_inclusion", "available_quantity"]


@dataclass(frozen=True)
class NutrientMargin:
    """Where one limited nutrient ended up, on the final whole-gram mix.

    A margin is the distance to a limit in the nutrient's unit: never negative on an optimal
    result, and None where that limit does not exist. `*_binding` is true when the limit is
    what holds the cost up (the solver's answer sat on it).
    """

    code: str
    value: Decimal
    minimum: Decimal | None
    maximum: Decimal | None
    margin_to_minimum: Decimal | None
    margin_to_maximum: Decimal | None
    minimum_binding: bool
    maximum_binding: bool


@dataclass(frozen=True)
class IngredientLimit:
    """An ingredient held at one of its limits by the solver. Not reported: ingredients that
    cannot be used, a lower limit of zero, or an upper limit that is the whole batch."""

    key: str
    name: str
    limit: IngredientLimitKind
    quantity_kg: Decimal


@dataclass(frozen=True)
class OptimisationResult:
    status: OptimisationStatus
    message: str
    batch_kg: Decimal
    # The next eight are empty or None unless status is "optimal".
    ingredients: tuple[OptimisedIngredient, ...] = ()
    total_cost: Decimal | None = None
    cost_per_kg: Decimal | None = None
    cost_per_50kg: Decimal | None = None
    cost_per_100kg: Decimal | None = None
    # True when the nutrient limits had to be moved slightly inward so that whole-gram
    # quantities still meet the original limits (the cost can then be marginally higher).
    tightened_for_rounding: bool = False
    # Value of every nutrient that has a limit, in the nutrient's unit.
    nutrients: Mapping[str, Decimal] = field(default_factory=dict)
    nutrient_margins: tuple[NutrientMargin, ...] = ()
    ingredient_limits: tuple[IngredientLimit, ...] = ()
    # Filled only for "missing_data".
    missing: tuple[MissingData, ...] = ()
    # Filled for "infeasible" when the reason could be worked out (7D).
    diagnosis: InfeasibilityDiagnosis | None = None


@dataclass(frozen=True)
class _Item:
    ing: OptimiserIngredient
    price: Decimal | None
    nutrients: dict[str, Decimal]
    lower_kg: Decimal
    upper_kg: Decimal
    # Which limit set the upper bound.
    upper_source: Literal["maximum_inclusion", "available_quantity"] = "maximum_inclusion"
    # The two caps behind the upper bound, in kg (used by the infeasibility diagnosis).
    inclusion_kg: Decimal | None = None
    available_kg: Decimal | None = None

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
    if batch is not None and batch % GRAM != 0:
        issues.append(
            {"field": "batch_kg", "issue": "must be a whole number of grams (multiples of 0.001)"}
        )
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
        inclusion_cap = upper
        source: Literal["maximum_inclusion", "available_quantity"] = "maximum_inclusion"
        if available is not None and available < upper:
            upper, source = available, "available_quantity"
        if lower > upper:
            issues.append(
                {
                    "field": prefix,
                    "issue": "minimum inclusion is greater than the maximum inclusion "
                    "or the available quantity",
                }
            )
        items.append(_Item(ing, price, values, lower, upper, source, inclusion_cap, available))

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
    tolerance: Decimal,
) -> tuple[dict[str, Decimal], str | None]:
    """Exact re-check of every constraint. Returns nutrient values and the first problem."""
    values: dict[str, Decimal] = {}
    problem: str | None = None
    # On very large batches the solver's floating-point error in kg grows with the batch, so the
    # allowance does too. The whole-gram check passes a tolerance of zero and stays exact.
    if abs(sum(quantities) - batch) > tolerance * max(Decimal(1), batch * _BATCH_SLACK):
        problem = "quantities do not add up to the batch"
    for item, qty in zip(items, quantities, strict=True):
        if qty < item.lower_kg - tolerance or qty > item.upper_kg + tolerance:
            problem = problem or f"{item.ing.key} is outside its inclusion limits"
    for code in sorted(targets):
        # An ingredient that cannot be used has quantity zero, so a missing value adds nothing.
        total = sum(
            q * i.nutrients.get(code, Decimal(0)) for i, q in zip(items, quantities, strict=True)
        )
        value = total / batch
        values[code] = value
        target = targets[code]
        if target.minimum is not None and value < target.minimum - tolerance * max(
            Decimal(1), abs(target.minimum)
        ):
            problem = problem or f"{code} is below its minimum"
        if target.maximum is not None and value > target.maximum + tolerance * max(
            Decimal(1), abs(target.maximum)
        ):
            problem = problem or f"{code} is above its maximum"
    return values, problem


def _to_grams(
    items: Sequence[_Item],
    quantities: Sequence[Decimal],
    batch: Decimal,
    targets: Mapping[str, Target],
) -> tuple[list[Decimal] | None, dict[str, Decimal], str | None]:
    """Round to whole grams so the total equals the batch, then check with no tolerance.

    Each quantity is floored (within its limits) and the missing grams go, one at a time, to
    the ingredient with the largest remainder (ties: lowest key). Returns the quantities, or
    None and the reason when no valid whole-gram mix results.
    """
    lows = [int((i.lower_kg / GRAM).to_integral_value(ROUND_CEILING)) for i in items]
    highs = [int((i.upper_kg / GRAM).to_integral_value(ROUND_FLOOR)) for i in items]
    if any(lo > hi for lo, hi in zip(lows, highs, strict=True)):
        return None, {}, "an ingredient's limits do not include a whole gram"
    grams: list[int] = []
    remainders: list[Decimal] = []
    for qty, lo, hi in zip(quantities, lows, highs, strict=True):
        exact = qty / GRAM
        base = min(max(int(exact.to_integral_value(ROUND_FLOOR)), lo), hi)
        grams.append(base)
        remainders.append(exact - base)
    gap = int(batch / GRAM) - sum(grams)
    while gap != 0:
        step = 1 if gap > 0 else -1
        options = [
            n
            for n in range(len(items))
            if (grams[n] < highs[n] if step > 0 else grams[n] > lows[n])
        ]
        if not options:
            return None, {}, "the quantities cannot be made to add up to the batch in whole grams"
        pick = max(options, key=lambda n: remainders[n] * step)
        grams[pick] += step
        remainders[pick] -= step
        gap -= step
    rounded = [Decimal(g) * GRAM for g in grams]
    values, problem = _verify(items, rounded, batch, targets, Decimal(0))
    return (None, values, problem) if problem else (rounded, values, None)


def _row_scale(items: Sequence[_Item], code: str) -> Decimal:
    """Largest value of a nutrient among usable ingredients (at least 1): the size of the
    solver's rounding noise for that nutrient."""
    return max([Decimal(1), *(abs(i.nutrients.get(code, Decimal(0))) for i in items if i.usable)])


def _tightened(
    items: Sequence[_Item], batch: Decimal, targets: Mapping[str, Target]
) -> dict[str, Target] | None:
    """Move each limit inward by the most that whole-gram rounding can shift the nutrient
    (under 1 g per ingredient) plus a solver margin. None if a minimum would pass its maximum."""
    result: dict[str, Target] = {}
    for code, target in targets.items():
        values = [abs(i.nutrients.get(code, Decimal(0))) for i in items if i.usable]
        shift = sum(values, Decimal(0)) * GRAM / batch
        margin = shift + _SOLVER_MARGIN * _row_scale(items, code)
        low = None if target.minimum is None else target.minimum + margin
        high = None if target.maximum is None else target.maximum - margin
        if low is not None and high is not None and low > high:
            return None
        result[code] = Target(low, high)
    return result


def _binding(
    items: Sequence[_Item],
    solved: Sequence[Decimal],
    solved_targets: Mapping[str, Target],
    batch: Decimal,
    rounded: Sequence[Decimal],
    values: Mapping[str, Decimal],
    targets: Mapping[str, Target],
) -> tuple[tuple[NutrientMargin, ...], tuple[IngredientLimit, ...]]:
    """Margins on the final mix; binding flags from the solver's own answer and the limits
    it was given (moved inward when the tightened solve was used)."""
    margins: list[NutrientMargin] = []
    for code in sorted(targets):
        target, given = targets[code], solved_targets[code]
        noise = _SOLVER_MARGIN * _row_scale(items, code)
        at = sum(q * i.nutrients.get(code, Decimal(0)) for i, q in zip(items, solved, strict=True))
        at /= batch
        margins.append(
            NutrientMargin(
                code,
                values[code],
                target.minimum,
                target.maximum,
                None if target.minimum is None else values[code] - target.minimum,
                None if target.maximum is None else target.maximum - values[code],
                given.minimum is not None and at - given.minimum <= noise,
                given.maximum is not None and given.maximum - at <= noise,
            )
        )
    tolerance = _BOUND_TOLERANCE * batch
    limits: list[IngredientLimit] = []
    for item, qty, final in zip(items, solved, rounded, strict=True):
        if not item.usable:
            continue
        if item.lower_kg > 0 and qty - item.lower_kg <= tolerance:
            limits.append(IngredientLimit(item.ing.key, item.ing.name, "minimum_inclusion", final))
        if item.upper_kg < batch and item.upper_kg - qty <= tolerance:
            limits.append(IngredientLimit(item.ing.key, item.ing.name, item.upper_source, final))
    return tuple(margins), tuple(limits)


def optimise_least_cost(
    batch_kg: object,
    ingredients: Sequence[OptimiserIngredient],
    targets: Mapping[str, Target],
) -> OptimisationResult:
    """Find the cheapest whole-gram mix that meets every limit, or say why none was returned.

    Invalid input raises `CalculationError`. Everything else is a status on the result:
    "optimal", "infeasible" (no mix meets all limits), "unbounded" (cannot normally happen,
    reported rather than hidden), "missing_data" (a price or value is absent),
    "rounding_failed" (a mix exists but rounding it to whole grams breaks a limit) or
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
        diagnosis = diagnose(items, batch, clean)
        message = "No mix of these ingredients meets every limit."
        if diagnosis is None:
            message += " The reason could not be worked out."
        return OptimisationResult("infeasible", message, batch, diagnosis=diagnosis)
    if code == 3:
        return OptimisationResult("unbounded", "The problem has no lower cost limit.", batch)
    if code != 0 or fractions is None:
        return OptimisationResult("solver_error", f"The solver failed: {solver_message}", batch)

    exact = _quantities(items, fractions, batch)
    _, problem = _verify(items, exact, batch, clean, VERIFY_TOLERANCE)
    if problem is not None:
        return OptimisationResult(
            "solver_error", f"The solver's answer failed the final check: {problem}.", batch
        )

    solved, solved_targets = exact, clean
    rounded, values, problem = _to_grams(items, exact, batch, clean)
    tightened = False
    if rounded is None:
        # Rounding broke a limit. Solve again with the limits moved inward.
        tight = _tightened(items, batch, clean)
        if tight is None:
            return _rounding_failed(batch, problem)
        code, fractions, solver_message = _solve(items, batch, tight)
        if code == 2:
            return _rounding_failed(batch, problem)
        if code != 0 or fractions is None:
            return OptimisationResult("solver_error", f"The solver failed: {solver_message}", batch)
        solved, solved_targets = _quantities(items, fractions, batch), tight
        rounded, values, problem = _to_grams(items, solved, batch, clean)
        if rounded is None:
            return _rounding_failed(batch, problem)
        tightened = True

    rows = tuple(
        OptimisedIngredient(
            item.ing.key,
            item.ing.name,
            qty,
            qty / batch * _HUNDRED,
            qty * (item.price or Decimal(0)),
        )
        for item, qty in zip(items, rounded, strict=True)
    )
    total = sum((r.cost for r in rows), Decimal(0))
    per_kg = total / batch
    margins, held = _binding(items, solved, solved_targets, batch, rounded, values, clean)
    return OptimisationResult(
        "optimal",
        "Least-cost formulation found.",
        batch,
        ingredients=rows,
        total_cost=total,
        cost_per_kg=per_kg,
        cost_per_50kg=per_kg * 50,
        cost_per_100kg=per_kg * 100,
        tightened_for_rounding=tightened,
        nutrients=values,
        nutrient_margins=margins,
        ingredient_limits=held,
    )


def _rounding_failed(batch: Decimal, problem: str | None) -> OptimisationResult:
    return OptimisationResult(
        "rounding_failed",
        f"A mix was found, but it could not be rounded to whole grams within every limit: "
        f"{problem}. This can happen with very small batches; try a larger batch.",
        batch,
    )
