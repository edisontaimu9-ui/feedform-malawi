"""Pearson Square: blend two ingredients to reach one target concentration.

    parts_A = |b - t|      parts_B = |a - t|      % = parts / (parts_A + parts_B) * 100

The target must lie strictly between the two concentrations. Only the one nutrient is
balanced; this says nothing about the rest of a nutritional specification.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.nutrition import CalculationError, round_half_up, to_decimal

HUNDRED = Decimal(100)
KG_PLACES = 3


@dataclass(frozen=True)
class PearsonShare:
    concentration: Decimal
    # Cross-difference: the distance of the *other* ingredient from the target.
    parts: Decimal
    pct: Decimal
    # Rounded to the gram; the two quantities always add up to the batch exactly.
    quantity_kg: Decimal


@dataclass(frozen=True)
class PearsonResult:
    target: Decimal
    batch_kg: Decimal
    total_parts: Decimal
    a: PearsonShare
    b: PearsonShare


def pearson_square(a: object, b: object, target: object, batch_kg: object) -> PearsonResult:
    """`a` and `b` are the two concentrations, in the same unit and basis as `target`.

    Values must be exact (int, str or Decimal). Raises CalculationError for invalid numbers
    or an unreachable target.
    """
    issues: list[dict[str, str]] = []
    numbers: dict[str, Decimal] = {}
    for field, raw in (("a", a), ("b", b), ("target", target), ("batch_kg", batch_kg)):
        try:
            number = to_decimal(raw, field)
        except CalculationError as exc:
            issues.extend(exc.issues)
            continue
        if number < 0:
            issues.append({"field": field, "issue": "must not be negative"})
        numbers[field] = number
    if issues:
        raise CalculationError("Invalid Pearson Square input", issues)

    va, vb, t, batch = (numbers[k] for k in ("a", "b", "target", "batch_kg"))
    batch = round_half_up(batch, KG_PLACES)
    if batch <= 0:
        message = "Batch size must be at least 0.001 kg"
        raise CalculationError(message, [{"field": "batch_kg", "issue": message}])
    if not min(va, vb) < t < max(va, vb):
        message = (
            f"Target {t} must lie strictly between the two concentrations ({va} and {vb}). "
            "No blend of these two ingredients can be calculated for it."
        )
        raise CalculationError(message, [{"field": "target", "issue": message}])

    parts_a, parts_b = abs(vb - t), abs(va - t)
    total = parts_a + parts_b
    kg_a = round_half_up(batch * parts_a / total, KG_PLACES)
    return PearsonResult(
        target=t,
        batch_kg=batch,
        total_parts=total,
        a=PearsonShare(va, parts_a, parts_a / total * HUNDRED, kg_a),
        b=PearsonShare(vb, parts_b, parts_b / total * HUNDRED, batch - kg_a),
    )
