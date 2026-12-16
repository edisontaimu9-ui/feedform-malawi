"""Display rounding and the single documented unit conversion.

Calculations are exact; rounding is applied only to produce `display_value`.
"""

from decimal import ROUND_HALF_UP, Decimal

# 1 kcal = 4.184 kJ (thermochemical calorie), so 1 kcal/kg = 0.004184 MJ/kg.
KCAL_TO_MJ = Decimal("0.004184")

_DISPLAY_PLACES: dict[str, int] = {
    "pct": 3,
    "kcal_per_kg": 1,
    "mj_per_kg": 3,
    "mg_per_kg": 1,
    "iu_per_kg": 1,
}


def kcal_per_kg_to_mj_per_kg(value: Decimal) -> Decimal:
    return value * KCAL_TO_MJ


def mj_per_kg_to_kcal_per_kg(value: Decimal) -> Decimal:
    return value / KCAL_TO_MJ


def round_half_up(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def display_places(unit: str) -> int:
    return _DISPLAY_PLACES.get(unit, 3)


def round_for_display(value: Decimal, unit: str) -> Decimal:
    return round_half_up(value, display_places(unit))
