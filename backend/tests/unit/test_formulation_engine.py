"""Formulation checks. All quantities and nutrient values are invented test data."""

from decimal import Decimal as D

import pytest

from app.domain.formulation import Target, evaluate_formulation
from app.domain.nutrition import (
    CalculationError,
    FormulationAnalysis,
    IngredientInput,
    analyse_formulation,
)


def _mix(maize: str = "70", soya: str = "30", fish_cp: str | None = None) -> FormulationAnalysis:
    """70 kg at 9 % CP and 30 kg at 46 % CP gives 20.1 %."""
    items = [
        IngredientInput("m", "Maize", D(maize), {"cp": D(9), "ca": D("0.02")}),
        IngredientInput("s", "Soya", D(soya), {"cp": D(46), "ca": D("0.3")}),
    ]
    if fish_cp is not None:
        items.append(IngredientInput("f", "Fish", D(10), {"cp": D(fish_cp)}))
    return analyse_formulation(items, {"cp": "pct", "ca": "pct"})


def test_meets_on_inclusive_limits() -> None:
    r = evaluate_formulation(_mix(), 100, {"cp": Target(D("20.1"), D("20.1"))})
    assert (r.status, r.nutrients["cp"].status, r.nutrients["cp"].gap) == ("meets", "meets", None)


def test_below_and_above_report_the_gap() -> None:
    r = evaluate_formulation(
        _mix(), 100, {"cp": Target(minimum=D(22)), "ca": Target(maximum=D("0.1"))}
    )
    assert r.status == "fails"
    assert (r.nutrients["cp"].status, r.nutrients["cp"].gap) == ("below_min", D("1.9"))
    assert (r.nutrients["ca"].status, r.nutrients["ca"].gap) == ("above_max", D("0.004"))


def test_missing_data_is_not_judged() -> None:
    mix = _mix(maize="60", fish_cp="60")  # fish has no calcium value
    r = evaluate_formulation(mix, 100, {"cp": Target(minimum=D(1)), "ca": Target(minimum=D(1))})
    assert r.status == "incomplete_data"
    assert (r.nutrients["ca"].status, r.nutrients["ca"].value) == ("missing_data", None)


def test_a_failure_outranks_missing_data() -> None:
    mix = _mix(maize="60", fish_cp="60")
    r = evaluate_formulation(mix, 100, {"cp": Target(minimum=D(99)), "ca": Target(minimum=D(1))})
    assert r.status == "fails"


@pytest.mark.parametrize(
    ("batch", "difference"), [("101", "-1"), ("99", "1"), ("100.001", "-0.001")]
)
def test_batch_mismatch_is_never_meets(batch: str, difference: str) -> None:
    r = evaluate_formulation(_mix(), batch, {"cp": Target(minimum=D(1))})
    assert (r.status, r.batch.balanced, r.batch.difference_kg) == (
        "batch_mismatch",
        False,
        D(difference),
    )


def test_no_targets_is_not_assessed() -> None:
    r = evaluate_formulation(_mix(), 100, {})
    assert (r.status, r.batch.balanced) == ("not_assessed", True)


def test_invalid_targets_are_reported_together() -> None:
    with pytest.raises(CalculationError) as exc:
        evaluate_formulation(
            _mix(),
            0,
            {"cp": Target(D(5), D(4)), "ca": Target(), "me": Target(minimum=D(-1))},
        )
    fields = [i["field"] for i in exc.value.issues]
    assert fields == ["batch_kg", "targets.cp", "targets.ca", "targets.me", "targets.me.minimum"]


@pytest.mark.parametrize("batch", ["abc", 100.0])
def test_batch_must_be_an_exact_number(batch: object) -> None:
    with pytest.raises(CalculationError):
        evaluate_formulation(_mix(), batch, {})
