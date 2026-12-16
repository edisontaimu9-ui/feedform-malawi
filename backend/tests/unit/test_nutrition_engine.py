"""Tests for the nutritional calculation engine.

All ingredient numbers here are invented test data (not real feed composition). Expected
results were worked out by hand, independently of the code.
"""

from decimal import Decimal

import pytest

from app.domain.nutrition import (
    CalculationError,
    IngredientInput,
    analyse_formulation,
    kcal_per_kg_to_mj_per_kg,
    mj_per_kg_to_kcal_per_kg,
    round_for_display,
    round_half_up,
    to_decimal,
)

D = Decimal
UNITS = {"cp": "pct", "me_poultry": "kcal_per_kg", "ca": "pct"}


def ing(
    key: str,
    qty: str | int,
    nutrients: dict[str, str] | None = None,
    price: str | None = None,
    verification: dict[str, str] | None = None,
) -> IngredientInput:
    return IngredientInput(
        key=key,
        name=f"Ingredient {key}",
        quantity_kg=D(qty),
        nutrients={k: D(v) for k, v in (nutrients or {}).items()},
        price_per_kg=D(price) if price is not None else None,
        verification=verification or {},  # type: ignore[arg-type]
    )


def golden() -> list[IngredientInput]:
    return [
        ing("a", 60, {"cp": "8", "me_poultry": "3300", "ca": "0.03"}, "100"),
        ing("b", 30, {"cp": "44", "me_poultry": "2300", "ca": "0.30"}, "400"),
        ing("c", 10, {"cp": "0", "me_poultry": "0", "ca": "38"}, "250"),
    ]


# --- normal calculations -----------------------------------------------------------------


def test_golden_weighted_averages() -> None:
    result = analyse_formulation(golden(), UNITS)
    assert result.total_kg == D(100)
    # CP = (60*8 + 30*44 + 10*0) / 100 = 18
    assert result.nutrients["cp"].value == D("18")
    # ME = (60*3300 + 30*2300 + 10*0) / 100 = 2670
    assert result.nutrients["me_poultry"].value == D("2670")
    # Ca = (60*0.03 + 30*0.30 + 10*38) / 100 = 3.908
    assert result.nutrients["ca"].value == D("3.908")
    assert all(n.status == "complete" for n in result.nutrients.values())


def test_golden_cost() -> None:
    cost = analyse_formulation(golden(), UNITS).cost
    # 60*100 + 30*400 + 10*250 = 20500
    assert cost.status == "complete"
    assert cost.total == D("20500.00")
    assert cost.per_kg == D("205.00")
    assert cost.per_50kg == D("10250.00")
    assert cost.per_100kg == D("20500.00")
    assert cost.by_ingredient == {"a": D("6000.00"), "b": D("12000.00"), "c": D("2500.00")}


def test_cost_per_bag_scales_with_batch_size() -> None:
    # 20 kg batch: concentrations and per-kg cost are unchanged, total is not.
    small = [ing("a", 12, {"cp": "8"}, "100"), ing("b", 8, {"cp": "44"}, "400")]
    result = analyse_formulation(small, {"cp": "pct"})
    # CP = (12*8 + 8*44) / 20 = 22.4 ; cost = 1200 + 3200 = 4400 ; per kg 220
    assert result.nutrients["cp"].value == D("22.4")
    assert result.cost.total == D("4400.00")
    assert result.cost.per_kg == D("220.00")
    assert result.cost.per_50kg == D("11000.00")


def test_contributions_and_shares() -> None:
    cp = analyse_formulation(golden(), UNITS).nutrients["cp"]
    by_key = {c.ingredient_key: c for c in cp.contributions}
    assert by_key["a"].contribution == D("4.8")
    assert by_key["b"].contribution == D("13.2")
    assert by_key["c"].contribution == D("0")
    assert sum(c.contribution for c in cp.contributions) == cp.value
    shares = [c.share_pct for c in cp.contributions]
    assert all(s is not None for s in shares)
    assert sum(s for s in shares if s is not None) == pytest.approx(D(100))
    assert by_key["a"].share_pct == pytest.approx(D("26.6666667"), abs=D("0.000001"))


def test_inclusion_percentages_sum_to_100() -> None:
    shares = analyse_formulation(golden(), UNITS).ingredients
    assert [s.inclusion_pct for s in shares] == [D(60), D(30), D(10)]
    thirds = analyse_formulation([ing(k, 1, {"cp": "10"}) for k in "xyz"], {"cp": "pct"})
    assert sum(s.inclusion_pct for s in thirds.ingredients) == pytest.approx(D(100))


def test_concentration_is_unchanged_by_scaling_the_batch() -> None:
    base = analyse_formulation(golden(), UNITS)
    doubled = analyse_formulation(
        [
            IngredientInput(
                key=i.key,
                name=i.name,
                quantity_kg=i.quantity_kg * 2,
                nutrients=i.nutrients,
                price_per_kg=i.price_per_kg,
            )
            for i in golden()
        ],
        UNITS,
    )
    for code in UNITS:
        assert doubled.nutrients[code].value == base.nutrients[code].value
    assert doubled.cost.per_kg == base.cost.per_kg
    assert doubled.cost.total == base.cost.total * 2  # type: ignore[operator]


def test_single_ingredient_equals_its_own_value() -> None:
    result = analyse_formulation([ing("a", 7, {"cp": "12.5"}, "10")], {"cp": "pct"})
    assert result.nutrients["cp"].value == D("12.5")
    assert result.nutrients["cp"].contributions[0].share_pct == D(100)


def test_input_order_does_not_change_results() -> None:
    forward = analyse_formulation(golden(), UNITS)
    backward = analyse_formulation(list(reversed(golden())), UNITS)
    for code in UNITS:
        assert forward.nutrients[code].value == backward.nutrients[code].value
    assert forward.cost.total == backward.cost.total


# --- missing data is never zero ---------------------------------------------------------


def test_zero_is_a_real_value_not_missing() -> None:
    cp = analyse_formulation(golden(), UNITS).nutrients["cp"]
    assert cp.status == "complete"
    assert cp.missing_ingredients == ()


def test_missing_value_makes_nutrient_incomplete() -> None:
    mix = golden()
    mix[2] = ing("c", 10, {"me_poultry": "0", "ca": "38"}, "250")  # no CP value
    cp = analyse_formulation(mix, UNITS).nutrients["cp"]
    assert cp.status == "incomplete"
    assert cp.value is None
    assert cp.display_value is None
    assert cp.missing_ingredients == ("Ingredient c",)
    assert cp.covered_pct == D(90)
    assert all(c.share_pct is None for c in cp.contributions)
    # Other nutrients are unaffected.
    assert analyse_formulation(mix, UNITS).nutrients["ca"].status == "complete"


def test_unrequested_or_unknown_nutrient_is_incomplete_everywhere() -> None:
    result = analyse_formulation(golden(), {"lys_total": "pct"})
    lys = result.nutrients["lys_total"]
    assert lys.status == "incomplete"
    assert lys.value is None
    assert len(lys.missing_ingredients) == 3
    assert lys.covered_pct == D(0)


def test_zero_quantity_ingredient_without_value_does_not_block() -> None:
    mix = golden() + [ing("d", 0, {})]
    result = analyse_formulation(mix, UNITS)
    assert result.nutrients["cp"].status == "complete"
    assert result.nutrients["cp"].value == D("18")
    assert result.cost.status == "complete"


def test_missing_price_makes_cost_incomplete() -> None:
    mix = golden()
    mix[1] = ing("b", 30, {"cp": "44", "me_poultry": "2300", "ca": "0.30"}, None)
    cost = analyse_formulation(mix, UNITS).cost
    assert cost.status == "incomplete"
    assert cost.total is None and cost.per_kg is None
    assert cost.per_50kg is None and cost.per_100kg is None
    assert cost.missing_price_ingredients == ("Ingredient b",)
    assert set(cost.by_ingredient) == {"a", "c"}


# --- data quality -----------------------------------------------------------------------


def test_weakest_verification_is_reported() -> None:
    mix = [
        ing("a", 50, {"cp": "10"}, verification={"cp": "verified"}),
        ing("b", 30, {"cp": "20"}, verification={"cp": "unverified"}),
        ing("c", 20, {"cp": "30"}, verification={"cp": "estimated"}),
    ]
    assert (
        analyse_formulation(mix, {"cp": "pct"}).nutrients["cp"].weakest_verification == "estimated"
    )
    assert (
        analyse_formulation(mix[:2], {"cp": "pct"}).nutrients["cp"].weakest_verification
        == "unverified"
    )
    assert (
        analyse_formulation(mix[:1], {"cp": "pct"}).nutrients["cp"].weakest_verification
        == "verified"
    )


def test_no_recorded_verification_gives_none() -> None:
    cp = analyse_formulation([ing("a", 1, {"cp": "10"})], {"cp": "pct"}).nutrients["cp"]
    assert cp.weakest_verification is None


# --- rounding ---------------------------------------------------------------------------


def test_exact_value_is_kept_and_display_value_is_rounded() -> None:
    mix = [ing("a", 3, {"cp": "10"}), ing("b", 4, {"cp": "20"})]
    cp = analyse_formulation(mix, {"cp": "pct"}).nutrients["cp"]
    # (30 + 80) / 7 = 15.714285714...
    assert cp.value is not None and cp.value > D("15.7142857")
    assert cp.display_value == D("15.714")


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        ("2.0005", "pct", "2.001"),  # half rounds up
        ("2.0004", "pct", "2.000"),
        ("2670.25", "kcal_per_kg", "2670.3"),
        ("12.5525", "mj_per_kg", "12.553"),
    ],
)
def test_display_rounding_is_half_up(value: str, unit: str, expected: str) -> None:
    assert round_for_display(D(value), unit) == D(expected)


def test_currency_rounding_is_half_up() -> None:
    assert round_half_up(D("1.005"), 2) == D("1.01")
    assert round_half_up(D("2.675"), 2) == D("2.68")


def test_cost_uses_currency_minor_units() -> None:
    result = analyse_formulation([ing("a", 3, {"cp": "1"}, "10.3333")], {"cp": "pct"})
    assert result.cost.total == D("31.00")
    zero_dp = analyse_formulation(
        [ing("a", 3, {"cp": "1"}, "10.3333")], {"cp": "pct"}, currency_minor_units=0
    )
    assert zero_dp.cost.total == D("31")


def test_energy_unit_conversion() -> None:
    assert kcal_per_kg_to_mj_per_kg(D(3000)) == D("12.552")
    assert mj_per_kg_to_kcal_per_kg(D("12.552")) == D(3000)


# --- invalid input ----------------------------------------------------------------------


def fields(exc: pytest.ExceptionInfo[CalculationError]) -> set[str]:
    return {i["field"] for i in exc.value.issues}


def test_empty_formulation_is_rejected() -> None:
    with pytest.raises(CalculationError):
        analyse_formulation([], UNITS)


def test_zero_total_weight_is_rejected() -> None:
    with pytest.raises(CalculationError) as exc:
        analyse_formulation([ing("a", 0, {"cp": "10"})], UNITS)
    assert "ingredients" in fields(exc)


def test_negative_quantity_is_rejected() -> None:
    with pytest.raises(CalculationError) as exc:
        analyse_formulation([ing("a", 10, {"cp": "10"}), ing("b", -1, {"cp": "10"})], UNITS)
    assert "ingredients[1].quantity_kg" in fields(exc)


def test_negative_nutrient_value_is_rejected() -> None:
    with pytest.raises(CalculationError) as exc:
        analyse_formulation([ing("a", 10, {"cp": "-1"})], UNITS)
    assert "ingredients[0].nutrients.cp" in fields(exc)


@pytest.mark.parametrize("price", ["0", "-5"])
def test_non_positive_price_is_rejected(price: str) -> None:
    with pytest.raises(CalculationError) as exc:
        analyse_formulation([ing("a", 10, {"cp": "10"}, price)], UNITS)
    assert "ingredients[0].price_per_kg" in fields(exc)


def test_duplicate_ingredient_keys_are_rejected() -> None:
    with pytest.raises(CalculationError) as exc:
        analyse_formulation([ing("a", 1, {"cp": "1"}), ing("a", 1, {"cp": "1"})], UNITS)
    assert "ingredients[1].key" in fields(exc)


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_numbers_are_rejected(bad: str) -> None:
    with pytest.raises(CalculationError):
        analyse_formulation([ing("a", 10, {"cp": bad})], UNITS)


def test_floats_and_bools_are_refused() -> None:
    bad_qty = IngredientInput(key="a", name="A", quantity_kg=1.5)  # type: ignore[arg-type]
    with pytest.raises(CalculationError):
        analyse_formulation([bad_qty], UNITS)
    with pytest.raises(CalculationError):
        to_decimal(True, "x")


def test_ints_and_numeric_strings_are_accepted() -> None:
    assert to_decimal(5, "x") == D(5)
    assert to_decimal("8.25", "x") == D("8.25")
    with pytest.raises(CalculationError):
        to_decimal("abc", "x")


def test_all_problems_are_reported_together() -> None:
    mix = [ing("a", -1, {"cp": "-2"}, "0"), ing("b", 5, {"cp": "1"})]
    with pytest.raises(CalculationError) as exc:
        analyse_formulation(mix, UNITS)
    assert {
        "ingredients[0].quantity_kg",
        "ingredients[0].nutrients.cp",
        "ingredients[0].price_per_kg",
    } <= fields(exc)


def test_large_batch_keeps_exact_precision() -> None:
    result = analyse_formulation(
        [ing("a", 1_000_000, {"cp": "0.1"}), ing("b", 1, {"cp": "0.2"})], {"cp": "pct"}
    )
    expected = (D(1_000_000) * D("0.1") + D("0.2")) / D(1_000_001)
    assert result.nutrients["cp"].value == expected
