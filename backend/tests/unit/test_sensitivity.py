"""Sensitivity building blocks (Phase 8E). All numbers are invented test data.

Hand calculation used throughout: maize (CP 9, 500/kg) and soya (CP 46, 1200/kg), CP minimum 20.
Soya share s: 9 + 37 s = 20, so s = 11/37 and the cost is 500 + 700 s = 708.108/kg.
"""

from decimal import Decimal

import pytest

from app.domain.formulation import Target
from app.domain.nutrition import CalculationError
from app.domain.optimisation import (
    OptimisationResult,
    OptimisedIngredient,
    OptimiserIngredient,
    optimise_least_cost,
)
from app.domain.sensitivity import (
    compare_mixes,
    mark_unavailable,
    scale_price,
    shift_price,
)

D = Decimal
BATCH = D(1000)
TARGETS = {"cp": Target(D(20), None)}


def ing(key: str, cp: int, price: int | None, **extra: object) -> OptimiserIngredient:
    return OptimiserIngredient(
        key=key, name=key.title(), price_per_kg=None if price is None else D(price),
        nutrients={"cp": D(cp)}, **extra,  # type: ignore[arg-type]
    )  # fmt: skip


def solve(*items: OptimiserIngredient) -> OptimisationResult:
    return optimise_least_cost(BATCH, list(items), TARGETS)


def test_scale_price_is_a_percentage_of_the_price() -> None:
    soya = ing("soya", 46, 1200)
    assert scale_price(soya, D(25)).price_per_kg == D(1500)
    assert scale_price(soya, D(-10)).price_per_kg == D(1080)
    assert scale_price(soya, D(0)).price_per_kg == D(1200)
    assert soya.price_per_kg == D(1200)  # the original is not changed


def test_a_missing_price_is_never_filled_in() -> None:
    soya = ing("soya", 46, None)
    assert scale_price(soya, D(25)).price_per_kg is None
    assert shift_price(soya, D(50)).price_per_kg is None


@pytest.mark.parametrize("pct", [D(-100), D(-150)])
def test_a_price_cannot_fall_by_100_percent_or_more(pct: Decimal) -> None:
    with pytest.raises(CalculationError):
        scale_price(ing("soya", 46, 1200), pct)


def test_shift_price_adds_a_fixed_amount_and_refuses_a_negative_price() -> None:
    soya = ing("soya", 46, 1200)
    assert shift_price(soya, D(30)).price_per_kg == D(1230)
    assert shift_price(soya, D(-200)).price_per_kg == D(1000)
    with pytest.raises(CalculationError):
        shift_price(soya, D(-1300))


def test_unavailable_ingredient_is_not_used() -> None:
    maize, soya = ing("maize", 9, 500), ing("soya", 46, 1200)
    assert mark_unavailable(soya).available_kg == D(0)
    result = solve(maize, mark_unavailable(soya))
    # Maize alone reaches CP 9, below the minimum of 20.
    assert result.status == "infeasible"


def test_price_rise_changes_cost_but_not_the_mix_when_one_limit_fixes_it() -> None:
    maize, soya = ing("maize", 9, 500), ing("soya", 46, 1200)
    base = solve(maize, soya)
    rise = solve(maize, scale_price(soya, D(25)))
    comparison = compare_mixes(base, rise)
    assert comparison is not None
    # Soya stays 11/37 of the batch, so the cost rises by 300 x 11/37 = 89.189 per kg.
    assert float(comparison.cost_per_kg_change) == pytest.approx(89.189, abs=0.01)
    assert float(comparison.cost_per_kg_change_pct or 0) == pytest.approx(12.596, abs=0.01)
    assert float(comparison.total_cost_change) == pytest.approx(89_189, abs=10)
    assert comparison.cost_per_50kg_change == comparison.cost_per_kg_change * 50
    assert comparison.cost_per_100kg_change == comparison.cost_per_kg_change * 100
    assert comparison.mix_changed is False
    assert {row.status for row in comparison.ingredients} == {"unchanged"}


def test_cheaper_protein_source_enters_and_soya_leaves() -> None:
    maize, soya = ing("maize", 9, 500), ing("soya", 46, 1200)
    beans = ing("beans", 30, 600)
    base = solve(maize, soya)
    with_beans = solve(maize, soya, beans)
    comparison = compare_mixes(base, with_beans)
    assert comparison is not None
    # Maize + beans: 9 + 21 s = 20, s = 11/21, cost 500 + 100 x 11/21 = 552.381.
    assert float(comparison.cost_per_kg_change) == pytest.approx(552.381 - 708.108, abs=0.01)
    by_key = {row.key: row for row in comparison.ingredients}
    assert by_key["beans"].status == "entered"
    assert by_key["soya"].status == "left"
    assert by_key["maize"].status == "changed"
    assert by_key["soya"].scenario_kg == 0 and by_key["soya"].change_kg == -by_key["soya"].base_kg
    assert by_key["beans"].base_pct == 0 and by_key["beans"].scenario_pct > 50
    assert by_key["beans"].change_pct_points == by_key["beans"].scenario_pct
    assert comparison.mix_changed is True
    assert [row.key for row in comparison.ingredients] == ["beans", "maize", "soya"]


def test_changing_the_price_of_an_unused_ingredient_changes_nothing() -> None:
    maize, soya, fish = ing("maize", 9, 500), ing("soya", 46, 1200), ing("fish", 60, 3000)
    base = solve(maize, soya, fish)
    comparison = compare_mixes(base, solve(maize, soya, scale_price(fish, D(50))))
    assert comparison is not None
    assert comparison.cost_per_kg_change == 0
    assert comparison.cost_per_kg_change_pct == 0
    assert comparison.mix_changed is False
    assert "fish" not in {row.key for row in comparison.ingredients}


def test_only_two_optimal_results_are_compared() -> None:
    maize, soya = ing("maize", 9, 500), ing("soya", 46, 1200)
    optimal = solve(maize, soya)
    infeasible = solve(maize)
    missing = solve(maize, ing("soya", 46, None))
    assert (infeasible.status, missing.status) == ("infeasible", "missing_data")
    for other in (infeasible, missing):
        assert compare_mixes(optimal, other) is None
        assert compare_mixes(other, optimal) is None
        assert compare_mixes(other, other) is None


def test_results_for_different_batches_are_refused() -> None:
    maize, soya = ing("maize", 9, 500), ing("soya", 46, 1200)
    other = optimise_least_cost(D(500), [maize, soya], TARGETS)
    with pytest.raises(CalculationError, match="Different batches"):
        compare_mixes(solve(maize, soya), other)


def _optimal(total: str | None, per_kg: str | None) -> OptimisationResult:
    def money(value: str | None) -> Decimal | None:
        return None if value is None else D(value)

    return OptimisationResult(
        "optimal",
        "ok",
        D(100),
        ingredients=(OptimisedIngredient("a", "A", D(100), D(100), D(0)),),
        total_cost=money(total),
        cost_per_kg=money(per_kg),
        cost_per_50kg=None if per_kg is None else D(per_kg) * 50,
        cost_per_100kg=None if per_kg is None else D(per_kg) * 100,
    )


def test_an_optimal_result_without_a_cost_is_refused() -> None:
    with pytest.raises(CalculationError, match="Incomplete"):
        compare_mixes(_optimal("100", "1"), _optimal(None, None))


def test_percentage_is_left_out_when_the_base_cost_is_zero() -> None:
    comparison = compare_mixes(_optimal("0", "0"), _optimal("100", "1"))
    assert comparison is not None
    assert comparison.cost_per_kg_change == 1
    assert comparison.cost_per_kg_change_pct is None
