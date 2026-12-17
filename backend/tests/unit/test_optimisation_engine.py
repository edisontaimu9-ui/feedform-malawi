"""Least-cost engine. All ingredient values and prices are invented test data."""

import random
from collections.abc import Mapping, Sequence
from decimal import Decimal as D
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from scipy.optimize import linprog as real_linprog

from app.domain.formulation import Target
from app.domain.nutrition import CalculationError
from app.domain.optimisation import (
    NutrientMargin,
    OptimisationResult,
    OptimiserIngredient,
    optimise_least_cost,
)
from app.domain.optimisation import engine as engine_module


def ing(
    key: str,
    price: str | None,
    cp: str | None = None,
    me: str | None = None,
    **limits: D,
) -> OptimiserIngredient:
    nutrients = {}
    if cp is not None:
        nutrients["cp"] = D(cp)
    if me is not None:
        nutrients["me"] = D(me)
    return OptimiserIngredient(
        key, key.title(), None if price is None else D(price), nutrients, **limits
    )


def test_two_ingredients_match_hand_calculation() -> None:
    # Maize 9 % CP at 1.0, soya 46 % CP at 3.0, CP >= 20: soya = 11/37 of the mix.
    r = optimise_least_cost(
        100, [ing("maize", "1", "9"), ing("soya", "3", "46")], {"cp": Target(minimum=D(20))}
    )
    assert r.status == "optimal"
    soya = next(i for i in r.ingredients if i.key == "soya")
    assert abs(soya.quantity_kg - D(1100) / 37) <= D("0.001")  # within one gram
    assert r.cost_per_kg is not None and abs(r.cost_per_kg - D(59) / 37) < D("0.001")
    assert r.total_cost is not None and abs(r.total_cost - D(5900) / 37) < D("0.1")
    assert D(20) <= r.nutrients["cp"] < D("20.001")
    assert sum(i.quantity_kg for i in r.ingredients) == 100


def test_three_ingredients_match_brute_force_grid() -> None:
    """Independent check: no point on a fine grid over the mixes beats the LP, and the best
    grid point is within a whisker of it."""
    mix = [
        ing("maize", "1.0", "9", "3300"),
        ing("soya", "3.0", "46", "2500"),
        ing("oil", "5.0", "0", "8000", max_inclusion_pct=D(6)),
    ]
    limits = {"cp": Target(minimum=D(20)), "me": Target(minimum=D(3000))}
    r = optimise_least_cost(100, mix, limits)
    assert r.status == "optimal" and r.cost_per_kg is not None

    step = 0.002
    g = np.arange(0, 1 + step / 2, step)
    maize, soya = np.meshgrid(g, g)
    oil = 1 - maize - soya
    ok = (oil >= -1e-12) & (oil <= 0.06 + 1e-12)
    cp = 9 * maize + 46 * soya
    me = 3300 * maize + 2500 * soya + 8000 * oil
    ok &= (cp >= 20 - 1e-9) & (me >= 3000 - 1e-9)
    cost = 1.0 * maize + 3.0 * soya + 5.0 * oil
    best = float(cost[ok].min())
    lp = float(r.cost_per_kg)
    assert lp <= best + 1e-9
    assert best - lp < 0.01


def test_maximum_inclusion_binds() -> None:
    # Soya is the cheaper ingredient, so it rises until its 20 % cap stops it.
    mix = [ing("maize", "3", "9"), ing("soya", "1", "46", max_inclusion_pct=D(20))]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    assert r.status == "optimal"
    soya = next(i for i in r.ingredients if i.key == "soya")
    assert soya.quantity_kg == 20 and soya.inclusion_pct == 20


def test_minimum_inclusion_forces_use() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46", min_inclusion_pct=D(10))]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    soya = next(i for i in r.ingredients if i.key == "soya")
    assert soya.quantity_kg == 10


def test_available_quantity_caps_use() -> None:
    mix = [ing("maize", "3", "9"), ing("soya", "1", "46", available_kg=D(5))]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    assert r.status == "optimal"
    assert next(i for i in r.ingredients if i.key == "soya").quantity_kg == 5
    # 5 kg of soya cannot reach 20 % CP.
    assert optimise_least_cost(100, mix, {"cp": Target(minimum=D(20))}).status == "infeasible"


def test_maximum_nutrient_limit() -> None:
    mix = [ing("maize", "3", "9"), ing("soya", "1", "46")]
    r = optimise_least_cost(100, mix, {"cp": Target(maximum=D(20))})
    assert r.status == "optimal"
    assert D("19.999") < r.nutrients["cp"] <= D(20)


def test_infeasible_is_reported_not_returned_as_a_mix() -> None:
    r = optimise_least_cost(
        100, [ing("maize", "1", "9"), ing("soya", "3", "46")], {"cp": Target(minimum=D(50))}
    )
    assert r.status == "infeasible"
    assert r.ingredients == () and r.total_cost is None and r.cost_per_kg is None


def test_limits_that_cannot_make_up_the_batch_are_infeasible() -> None:
    mix = [ing("a", "1", "9", max_inclusion_pct=D(40)), ing("b", "2", "9", max_inclusion_pct=D(40))]
    assert optimise_least_cost(100, mix, {"cp": Target(minimum=D(1))}).status == "infeasible"


def test_missing_price_and_value_are_listed_and_nothing_is_solved() -> None:
    mix = [ing("maize", None, "9"), ing("soya", "3"), ing("fish", "4", "60")]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "missing_data" and r.ingredients == ()
    assert {(m.ingredient_key, m.item) for m in r.missing} == {("maize", "price"), ("soya", "cp")}


def test_an_ingredient_that_cannot_be_used_is_not_asked_for_data() -> None:
    mix = [
        ing("maize", "1", "9"),
        ing("soya", "3", "46"),
        ing("ghost", None, None, max_inclusion_pct=D(0)),
    ]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "optimal"
    ghost = next(i for i in r.ingredients if i.key == "ghost")
    assert ghost.quantity_kg == 0 and ghost.cost == 0


def test_unlimited_nutrient_is_not_required() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3")]  # soya has no CP value, CP has no limit
    r = optimise_least_cost(100, mix, {})
    assert r.status == "optimal"
    assert next(i for i in r.ingredients if i.key == "maize").quantity_kg == 100


def test_result_does_not_depend_on_input_order_or_repeats() -> None:
    mix = [
        ing("maize", "1.0", "9", "3300"),
        ing("soya", "3.0", "46", "2500"),
        ing("oil", "5.0", "0", "8000", max_inclusion_pct=D(6)),
        ing("bran", "0.8", "14", "1900"),
    ]
    limits = {"cp": Target(minimum=D(20)), "me": Target(minimum=D(3000))}
    first = optimise_least_cost(100, mix, limits)
    shuffled = mix[:]
    random.Random(1).shuffle(shuffled)
    assert optimise_least_cost(100, shuffled, limits) == first
    assert optimise_least_cost(100, mix, limits) == first


def test_batch_size_scales_quantities_not_proportions() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    limits = {"cp": Target(minimum=D(20))}
    small = optimise_least_cost(100, mix, limits)
    big = optimise_least_cost(2500, mix, limits)
    assert small.cost_per_kg is not None and big.cost_per_kg is not None
    assert abs(small.cost_per_kg - big.cost_per_kg) < D("0.001")
    for a, b in zip(small.ingredients, big.ingredients, strict=True):
        assert abs(a.inclusion_pct - b.inclusion_pct) < D("0.001")


def test_mixed_nutrient_scales_are_handled() -> None:
    # ME in thousands next to calcium in tenths of a percent.
    maize = OptimiserIngredient("maize", "Maize", D("1"), {"me": D(3300), "ca": D("0.02")})
    lime = OptimiserIngredient("lime", "Limestone", D("0.4"), {"me": D(0), "ca": D(38)})
    r = optimise_least_cost(
        100, [maize, lime], {"me": Target(minimum=D(3000)), "ca": Target(minimum=D("0.9"))}
    )
    assert r.status == "optimal"
    assert r.nutrients["me"] >= 3000 and r.nutrients["ca"] >= D("0.9")


@pytest.mark.parametrize(
    "batch, mix, limits, field_name",
    [
        (0, [ing("a", "1")], {}, "batch_kg"),
        (-5, [ing("a", "1")], {}, "batch_kg"),
        (1.5, [ing("a", "1")], {}, "batch_kg"),
        ("abc", [ing("a", "1")], {}, "batch_kg"),
        (100, [], {}, "ingredients"),
        (100, [ing("a", "1"), ing("a", "2")], {}, "ingredients[1].key"),
        (100, [ing("", "1")], {}, "ingredients[0].key"),
        (100, [ing("a", "-1")], {}, "ingredients[0].price_per_kg"),
        (100, [ing("a", "1e13")], {}, "ingredients[0].price_per_kg"),
        (100, [ing("a", "1", "-4")], {}, "ingredients[0].nutrients.cp"),
        (100, [ing("a", "1", min_inclusion_pct=D(101))], {}, "ingredients[0].min_inclusion_pct"),
        (100, [ing("a", "1", max_inclusion_pct=D(101))], {}, "ingredients[0].max_inclusion_pct"),
        (100, [ing("a", "1", max_inclusion_pct=D(-1))], {}, "ingredients[0].max_inclusion_pct"),
        (
            100,
            [ing("a", "1", min_inclusion_pct=D(30), max_inclusion_pct=D(20))],
            {},
            "ingredients[0]",
        ),
        (100, [ing("a", "1", min_inclusion_pct=D(30), available_kg=D(10))], {}, "ingredients[0]"),
        (100, [ing("a", "1")], {"cp": Target()}, "targets.cp"),
        (100, [ing("a", "1")], {"cp": Target(D(5), D(4))}, "targets.cp"),
        (100, [ing("a", "1")], {"cp": Target(minimum=D(-1))}, "targets.cp.minimum"),
        (100, [ing("a", "1")], {"": Target(minimum=D(1))}, "targets"),
    ],
)
def test_invalid_input_is_rejected(
    batch: object,
    mix: Sequence[OptimiserIngredient],
    limits: Mapping[str, Target],
    field_name: str,
) -> None:
    with pytest.raises(CalculationError) as err:
        optimise_least_cost(batch, mix, limits)
    assert field_name in {i["field"] for i in err.value.issues}


def test_float_inputs_are_refused() -> None:
    bad = OptimiserIngredient("a", "A", 1.5)  # type: ignore[arg-type]
    with pytest.raises(CalculationError):
        optimise_least_cost(100, [bad], {})


def _stub(
    monkeypatch: pytest.MonkeyPatch, status: int, x: list[float] | None, message: str = "stub"
) -> None:
    monkeypatch.setattr(
        engine_module,
        "linprog",
        lambda *a, **k: SimpleNamespace(
            status=status, x=None if x is None else np.array(x), message=message
        ),
    )


def test_unbounded_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub(monkeypatch, 3, None)
    r = optimise_least_cost(100, [ing("a", "1")], {})
    assert r.status == "unbounded" and r.ingredients == ()


@pytest.mark.parametrize("status, x", [(1, None), (4, [1.0]), (0, None)])
def test_solver_failure_is_reported(
    monkeypatch: pytest.MonkeyPatch, status: int, x: list[float] | None
) -> None:
    _stub(monkeypatch, status, x, "iteration limit")
    r = optimise_least_cost(100, [ing("a", "1")], {})
    assert r.status == "solver_error" and r.ingredients == ()
    assert r.message.startswith("The solver failed")


def test_a_wrong_solver_answer_never_passes_as_optimal(monkeypatch: pytest.MonkeyPatch) -> None:
    # Claims success with CP of 9 % although 20 % is required.
    _stub(monkeypatch, 0, [1.0, 0.0])
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(20))})
    assert (
        r.status == "solver_error"
        and "cp is below its minimum" in r.message
        and r.ingredients == ()
    )


def test_a_wrong_solver_answer_above_maximum_and_wrong_total(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    _stub(monkeypatch, 0, [0.0, 1.0])
    r = optimise_least_cost(100, mix, {"cp": Target(maximum=D(20))})
    assert r.status == "solver_error" and "cp is above its maximum" in r.message
    _stub(monkeypatch, 0, [0.4, 0.4])
    r = optimise_least_cost(100, mix, {})
    assert r.status == "solver_error" and "do not add up" in r.message


# --- 7B: whole grams, exact check, cost totals ---------------------------------------------


def _is_whole_grams(value: D) -> bool:
    return value % D("0.001") == 0


def test_quantities_are_whole_grams_and_add_up_exactly() -> None:
    mix = [
        ing("maize", "1.0", "9", "3300"),
        ing("soya", "3.0", "46", "2500"),
        ing("oil", "5.0", "0", "8000", max_inclusion_pct=D(6)),
        ing("bran", "0.8", "14", "1900"),
    ]
    r = optimise_least_cost(137, mix, {"cp": Target(minimum=D(20)), "me": Target(minimum=D(3000))})
    assert r.status == "optimal"
    assert all(_is_whole_grams(i.quantity_kg) for i in r.ingredients)
    assert sum(i.quantity_kg for i in r.ingredients) == 137
    assert r.nutrients["cp"] >= 20 and r.nutrients["me"] >= 3000


def test_cost_totals_per_kg_per_bag_and_per_100_kg() -> None:
    mix = [ing("a", "2.5", "10"), ing("b", "4", "30")]
    r = optimise_least_cost(200, mix, {"cp": Target(minimum=D(10))})
    assert r.total_cost == sum(i.cost for i in r.ingredients)
    assert r.cost_per_kg == r.total_cost / 200
    assert r.cost_per_50kg == r.cost_per_kg * 50
    assert r.cost_per_100kg == r.cost_per_kg * 100
    assert r.cost_per_100kg == 2 * r.cost_per_50kg


def test_rounding_that_breaks_a_limit_triggers_a_tightened_solve() -> None:
    # Exact soya is 297.2972... kg. Rounded down to 297.297 kg the mix has 19.99999 % CP.
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "optimal" and r.tightened_for_rounding is True
    assert r.nutrients["cp"] >= 20  # exact, no tolerance
    assert all(_is_whole_grams(i.quantity_kg) for i in r.ingredients)
    # The price of tightening is tiny.
    assert r.cost_per_kg is not None and abs(r.cost_per_kg - D(59) / 37) < D("0.0001")


def test_a_limit_met_after_rounding_is_not_tightened() -> None:
    r = optimise_least_cost(
        100, [ing("maize", "1", "9"), ing("soya", "3", "46")], {"cp": Target(minimum=D(20))}
    )
    assert r.status == "optimal" and r.tightened_for_rounding is False


def test_maximum_limit_uses_the_tightened_path_too() -> None:
    mix = [ing("maize", "3", "9"), ing("soya", "1", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(maximum=D(20))})
    assert r.status == "optimal" and r.nutrients["cp"] <= 20


def test_batch_must_be_whole_grams() -> None:
    with pytest.raises(CalculationError) as err:
        optimise_least_cost("100.0005", [ing("a", "1")], {})
    assert "batch_kg" in {i["field"] for i in err.value.issues}


def test_limits_inside_one_gram_cannot_be_written() -> None:
    # 0.0003 to 0.0004 kg of "a" holds no whole gram.
    mix = [
        ing("a", "1", "9", min_inclusion_pct=D("0.0003"), max_inclusion_pct=D("0.0004")),
        ing("b", "2", "9"),
    ]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    assert r.status == "rounding_failed" and r.ingredients == () and r.cost_per_kg is None
    assert "whole gram" in r.message


def test_caps_that_cannot_add_up_in_whole_grams() -> None:
    # 33.3333 + 66.6667 = 100 kg exactly, but their whole-gram floors total 99.999 kg.
    mix = [
        ing("a", "1", "9", max_inclusion_pct=D("33.3333")),
        ing("b", "2", "9", max_inclusion_pct=D("66.6667")),
    ]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    assert r.status == "rounding_failed" and "add up to the batch" in r.message


def test_a_minimum_inclusion_that_is_not_a_whole_gram_is_rounded_up() -> None:
    mix = [
        ing("a", "9", "9", min_inclusion_pct=D("12.3456")),
        ing("b", "9", "9", min_inclusion_pct=D("12.3456")),
        ing("c", "9", "9", min_inclusion_pct=D("12.3456")),
        ing("d", "1", "9"),
    ]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    assert r.status == "optimal"
    by_key = {i.key: i.quantity_kg for i in r.ingredients}
    assert by_key["a"] == by_key["b"] == by_key["c"] == D("12.346")
    assert sum(by_key.values()) == 100


def test_limits_too_tight_to_leave_room_for_rounding_fail_cleanly() -> None:
    # A single feasible point: CP must be exactly 20 %, reachable only at 11/37 soya.
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(D(20), D(20))})
    assert r.status == "rounding_failed" and r.ingredients == ()


def test_tightened_solve_that_fails_is_a_solver_error(monkeypatch: pytest.MonkeyPatch) -> None:
    real = real_linprog
    calls = []

    def flaky(*a: Any, **k: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            return real(*a, **k)
        return SimpleNamespace(status=4, x=None, message="numerical difficulties")

    monkeypatch.setattr(engine_module, "linprog", flaky)
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "solver_error" and r.ingredients == ()


def test_a_tightened_answer_that_still_fails_the_exact_check_is_never_optimal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def always_fails(*a: Any, **k: Any) -> Any:
        calls.append(1)
        return (None, {}, "cp is below its minimum")

    monkeypatch.setattr(engine_module, "_to_grams", always_fails)
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "rounding_failed" and len(calls) == 2


def test_exact_check_catches_an_ingredient_over_its_cap() -> None:
    item = engine_module._Item(ing("a", "1", max_inclusion_pct=D(10)), D(1), {}, D(0), D(10))
    _, problem = engine_module._verify([item], [D(60)], D(60), {}, D(0))
    assert problem == "a is outside its inclusion limits"
    assert engine_module._verify([item], [D(10)], D(10), {}, D(0))[1] is None


def test_tightened_solve_found_infeasible_is_rounding_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = real_linprog
    calls = []

    def second_call_infeasible(*a: Any, **k: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            return real(*a, **k)
        return SimpleNamespace(status=2, x=None, message="infeasible")

    monkeypatch.setattr(engine_module, "linprog", second_call_infeasible)
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(minimum=D(20))})
    assert r.status == "rounding_failed" and r.ingredients == ()


@pytest.mark.parametrize("seed", range(40))
def test_random_problems_always_give_a_valid_whole_gram_answer_or_a_status(seed: int) -> None:
    rng = random.Random(seed)
    n = rng.randint(2, 6)
    mix = [
        ing(
            f"i{k}",
            str(round(rng.uniform(0.2, 6), 2)),
            str(round(rng.uniform(0, 60), 2)),
            str(round(rng.uniform(0, 9000), 1)),
            max_inclusion_pct=D(rng.choice([100, 60, 40, 15, 5])),
        )
        for k in range(n)
    ]
    limits = {
        "cp": Target(minimum=D(str(round(rng.uniform(5, 30), 2)))),
        "me": Target(minimum=D(str(round(rng.uniform(1000, 4000), 1)))),
    }
    batch = rng.choice([50, 100, 137, 1000, 2500])
    r = optimise_least_cost(batch, mix, limits)
    assert r.status in {"optimal", "infeasible", "rounding_failed"}
    if r.status == "optimal":
        assert sum(i.quantity_kg for i in r.ingredients) == batch
        assert all(_is_whole_grams(i.quantity_kg) for i in r.ingredients)
        assert r.nutrients["cp"] >= limits["cp"].minimum  # type: ignore[operator]
        assert r.nutrients["me"] >= limits["me"].minimum  # type: ignore[operator]
        for row, source in zip(r.ingredients, sorted(mix, key=lambda m: m.key), strict=True):
            assert row.quantity_kg <= batch * (source.max_inclusion_pct or D(100)) / 100


# --- 7C: binding constraints and margins ----------------------------------------------------


def _margin(result: OptimisationResult, code: str) -> NutrientMargin:
    return next(m for m in result.nutrient_margins if m.code == code)


def test_the_limit_that_sets_the_cost_is_binding_and_others_are_not() -> None:
    mix = [ing("maize", "1", "9", "3300"), ing("soya", "3", "46", "2500")]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(20)), "me": Target(minimum=D(2000))})
    assert r.status == "optimal"
    cp, me = _margin(r, "cp"), _margin(r, "me")
    assert cp.minimum_binding is True and cp.maximum_binding is False
    assert cp.margin_to_maximum is None and cp.maximum is None
    assert cp.margin_to_minimum is not None and 0 <= cp.margin_to_minimum < D("0.001")
    assert me.minimum_binding is False
    assert me.margin_to_minimum is not None and me.margin_to_minimum > 1000
    assert me.value - me.margin_to_minimum == 2000


def test_a_maximum_limit_can_bind() -> None:
    mix = [ing("maize", "3", "9"), ing("soya", "1", "46")]
    r = optimise_least_cost(100, mix, {"cp": Target(maximum=D(20))})
    cp = _margin(r, "cp")
    assert cp.maximum_binding is True and cp.minimum_binding is False
    assert cp.margin_to_maximum is not None and 0 <= cp.margin_to_maximum < D("0.001")


def test_equal_minimum_and_maximum_bind_both_ways() -> None:
    mix = [ing("a", "1", "10"), ing("b", "2", "40")]
    r = optimise_least_cost(100, mix, {"cp": Target(D(25), D(25))})
    cp = _margin(r, "cp")
    assert r.status == "optimal"
    assert (cp.minimum_binding, cp.maximum_binding) == (True, True)
    assert cp.margin_to_minimum == 0 and cp.margin_to_maximum == 0


def test_margins_are_never_negative_on_an_optimal_result() -> None:
    mix = [
        ing("maize", "1.0", "9", "3300"),
        ing("soya", "3.0", "46", "2500"),
        ing("oil", "5.0", "0", "8000", max_inclusion_pct=D(6)),
    ]
    limits = {
        "cp": Target(D(20), D(24)),
        "me": Target(minimum=D(3000)),
    }
    r = optimise_least_cost(1000, mix, limits)
    assert r.status == "optimal"
    assert [m.code for m in r.nutrient_margins] == ["cp", "me"]
    for m in r.nutrient_margins:
        assert m.value == r.nutrients[m.code]
        for margin in (m.margin_to_minimum, m.margin_to_maximum):
            assert margin is None or margin >= 0


def test_binding_is_still_found_when_the_tightened_solve_was_used() -> None:
    mix = [ing("maize", "1", "9"), ing("soya", "3", "46")]
    r = optimise_least_cost(1000, mix, {"cp": Target(minimum=D(20))})
    assert r.tightened_for_rounding is True
    cp = _margin(r, "cp")
    assert cp.minimum_binding is True
    assert cp.margin_to_minimum is not None and 0 <= cp.margin_to_minimum < D("0.001")


def test_binding_works_for_a_small_value_next_to_a_large_one() -> None:
    # ME (thousands) binds; calcium (tenths) has room. Different scales must not confuse them.
    maize = OptimiserIngredient("maize", "Maize", D("1"), {"me": D(3300), "ca": D("0.02")})
    lime = OptimiserIngredient("lime", "Limestone", D("0.4"), {"me": D(0), "ca": D(38)})
    r = optimise_least_cost(
        100, [maize, lime], {"me": Target(minimum=D(3000)), "ca": Target(minimum=D("0.9"))}
    )
    assert _margin(r, "me").minimum_binding is True
    ca = _margin(r, "ca")
    assert ca.minimum_binding is False and ca.margin_to_minimum is not None
    assert ca.margin_to_minimum > 1


def test_ingredients_held_at_their_limits_are_reported_with_the_limit_kind() -> None:
    mix = [
        ing("maize", "3", "9"),
        ing("soya", "1", "46", max_inclusion_pct=D(20)),
        ing("fish", "1.5", "60", available_kg=D(5)),
        ing("bran", "4", "14", min_inclusion_pct=D(10)),
    ]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    held = {(h.key, h.limit): h.quantity_kg for h in r.ingredient_limits}
    assert held[("soya", "maximum_inclusion")] == 20
    assert held[("fish", "available_quantity")] == 5
    assert held[("bran", "minimum_inclusion")] == 10
    assert not any(h.key == "maize" for h in r.ingredient_limits)


def test_trivial_limits_are_not_reported() -> None:
    mix = [
        ing("maize", "1", "9"),
        ing("soya", "3", "46"),  # unused: sits at a lower limit of zero
        ing("ghost", "1", "9", max_inclusion_pct=D(0)),  # cannot be used
    ]
    r = optimise_least_cost(100, mix, {"cp": Target(minimum=D(5))})
    assert r.ingredient_limits == ()


def test_nothing_is_reported_unless_the_result_is_optimal() -> None:
    r = optimise_least_cost(
        100, [ing("maize", "1", "9"), ing("soya", "3", "46")], {"cp": Target(minimum=D(50))}
    )
    assert r.status == "infeasible"
    assert r.nutrient_margins == () and r.ingredient_limits == ()


@pytest.mark.parametrize("batch", ["1e9", "5e10", "99999999999.999"])
def test_very_large_batches_are_solved_exactly(batch: str) -> None:
    ingredients = [
        OptimiserIngredient("1", "maize", D(500), {"cp": D(9)}),
        OptimiserIngredient("2", "soya", D(1200), {"cp": D(46)}),
    ]
    result = optimise_least_cost(D(batch), ingredients, {"cp": Target(D(20), None)})
    assert result.status == "optimal"
    assert sum(i.quantity_kg for i in result.ingredients) == D(batch)
    assert result.nutrients["cp"] >= 20


def test_rounding_failure_does_not_claim_that_no_mix_exists() -> None:
    ingredients = [
        OptimiserIngredient("1", "maize", D(500), {"cp": D(9)}),
        OptimiserIngredient("2", "soya", D(1200), {"cp": D(46)}),
    ]
    result = optimise_least_cost(D("0.001"), ingredients, {"cp": Target(D(20), None)})
    assert result.status == "rounding_failed"
    assert "try a larger batch" in result.message
