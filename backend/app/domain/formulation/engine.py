"""Checks an analysed formulation against its batch size and the caller's nutrient targets.

Limits are inclusive and compared on the exact (unrounded) value. A nutrient with missing
data is never judged, and "meets" refers only to the targets given. It does not mean the
feed is nutritionally complete.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from app.domain.nutrition import CalculationError, FormulationAnalysis, to_decimal

# Quantities are recorded to the gram.
BATCH_TOLERANCE_KG = Decimal("0.001")

NutrientStatus = Literal["meets", "below_min", "above_max", "missing_data"]
OverallStatus = Literal["meets", "fails", "incomplete_data", "batch_mismatch", "not_assessed"]


@dataclass(frozen=True)
class Target:
    minimum: Decimal | None = None
    maximum: Decimal | None = None


@dataclass(frozen=True)
class NutrientCheck:
    code: str
    status: NutrientStatus
    value: Decimal | None
    minimum: Decimal | None
    maximum: Decimal | None
    # Distance outside the limit that was broken, in the nutrient's unit; None otherwise.
    gap: Decimal | None


@dataclass(frozen=True)
class BatchCheck:
    batch_kg: Decimal
    total_kg: Decimal
    # total - batch: positive means too much, negative means still to add.
    difference_kg: Decimal
    balanced: bool


@dataclass(frozen=True)
class Evaluation:
    status: OverallStatus
    batch: BatchCheck
    nutrients: Mapping[str, NutrientCheck]


def _validate(
    analysis: FormulationAnalysis, batch_kg: object, targets: Mapping[str, Target]
) -> tuple[Decimal, dict[str, Target]]:
    issues: list[dict[str, str]] = []

    def number(raw: object, field: str) -> Decimal | None:
        try:
            value = to_decimal(raw, field)
        except CalculationError as exc:
            issues.extend(exc.issues)
            return None
        if value < 0:
            issues.append({"field": field, "issue": "must not be negative"})
        return value

    batch = number(batch_kg, "batch_kg")
    if batch is not None and batch <= 0:
        issues.append({"field": "batch_kg", "issue": "must be greater than zero"})

    clean: dict[str, Target] = {}
    for code, target in targets.items():
        field = f"targets.{code}"
        if code not in analysis.nutrients:
            issues.append({"field": field, "issue": "nutrient was not calculated"})
        if target.minimum is None and target.maximum is None:
            issues.append({"field": field, "issue": "needs a minimum, a maximum or both"})
            continue
        low = None if target.minimum is None else number(target.minimum, f"{field}.minimum")
        high = None if target.maximum is None else number(target.maximum, f"{field}.maximum")
        if low is not None and high is not None and low > high:
            issues.append({"field": field, "issue": "minimum is greater than maximum"})
        clean[code] = Target(low, high)

    if batch is None or issues:
        raise CalculationError("Invalid formulation targets", issues)
    return batch, clean


def _check(code: str, value: Decimal | None, target: Target) -> NutrientCheck:
    status: NutrientStatus = "meets"
    gap: Decimal | None = None
    if value is None:
        status = "missing_data"
    elif target.minimum is not None and value < target.minimum:
        status, gap = "below_min", target.minimum - value
    elif target.maximum is not None and value > target.maximum:
        status, gap = "above_max", value - target.maximum
    return NutrientCheck(code, status, value, target.minimum, target.maximum, gap)


def evaluate_formulation(
    analysis: FormulationAnalysis, batch_kg: object, targets: Mapping[str, Target]
) -> Evaluation:
    """Overall status, in order of precedence: batch_mismatch (quantities do not add up to the
    batch), not_assessed (no targets), fails, incomplete_data, meets."""
    batch_size, clean = _validate(analysis, batch_kg, targets)
    difference = analysis.total_kg - batch_size
    batch = BatchCheck(
        batch_size, analysis.total_kg, difference, abs(difference) < BATCH_TOLERANCE_KG
    )
    checks = {c: _check(c, analysis.nutrients[c].value, t) for c, t in clean.items()}
    statuses = {c.status for c in checks.values()}

    status: OverallStatus = "meets"
    if not batch.balanced:
        status = "batch_mismatch"
    elif not checks:
        status = "not_assessed"
    elif statuses & {"below_min", "above_max"}:
        status = "fails"
    elif "missing_data" in statuses:
        status = "incomplete_data"
    return Evaluation(status, batch, checks)
