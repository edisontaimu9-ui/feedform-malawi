"""Pearson Square engine. All concentrations are invented test data."""

from decimal import Decimal as D

import pytest

from app.domain.nutrition import CalculationError
from app.domain.pearson import pearson_square


def test_golden_case() -> None:
    """A = 9, B = 45, target 18: parts A = 27, parts B = 9, so 75 % / 25 % of 100 kg.
    Check: 0.75 * 9 + 0.25 * 45 = 18."""
    r = pearson_square(9, 45, 18, 100)
    assert (r.a.parts, r.b.parts, r.total_parts) == (D(27), D(9), D(36))
    assert (r.a.pct, r.b.pct) == (D(75), D(25))
    assert (r.a.quantity_kg, r.b.quantity_kg) == (D(75), D(25))


def test_order_does_not_change_the_blend() -> None:
    r = pearson_square("45", "9", "18", "100")
    assert (r.a.pct, r.b.pct) == (D(25), D(75))


def test_rounded_quantities_add_up_to_the_batch() -> None:
    r = pearson_square(10, 40, 20, 100)  # two thirds / one third
    assert (r.a.quantity_kg, r.b.quantity_kg) == (D("66.667"), D("33.333"))
    assert r.a.quantity_kg + r.b.quantity_kg == r.batch_kg


@pytest.mark.parametrize(
    ("a", "b", "target"),
    [(9, 45, 9), (9, 45, 45), (9, 45, 8), (9, 45, 50), (20, 20, 20), (20, 20, 18)],
)
def test_unreachable_target(a: int, b: int, target: int) -> None:
    with pytest.raises(CalculationError) as exc:
        pearson_square(a, b, target, 100)
    assert exc.value.issues[0]["field"] == "target"


@pytest.mark.parametrize("batch", [0, "0.0001"])
def test_batch_too_small(batch: object) -> None:
    with pytest.raises(CalculationError) as exc:
        pearson_square(9, 45, 18, batch)
    assert exc.value.issues[0]["field"] == "batch_kg"


def test_all_bad_numbers_are_reported_together() -> None:
    with pytest.raises(CalculationError) as exc:
        pearson_square(-1, 45.0, "NaN", "abc")
    assert [i["field"] for i in exc.value.issues] == ["a", "b", "target", "batch_kg"]
