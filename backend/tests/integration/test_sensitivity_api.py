"""Sensitivity analysis API (Phase 8E). All values, prices and targets are invented test data.

Hand calculation: maize (CP 9, 500/kg) and soya (CP 46, 1200/kg), CP minimum 20, so soya is
11/37 of the batch and the cost is 500 + 700 x 11/37 = 708.108 per kg. Transport is 50/kg for
maize and 100/kg for soya.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.domain.nutrition import CalculationError
from app.domain.optimisation import optimise_least_cost
from app.services import sensitivity_service
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

URL = f"{API}/sensitivity-analyses"
BASE_COST = 500 + 700 * 11 / 37


def _ingredient(
    client: TestClient, name: str, cp: float, price: float | None, transport: float = 0
) -> int:
    source = make_source(client)["id"]
    supplier = make_supplier(client, f"{name} supplier")["id"]
    ingredient = make_ingredient(client, name)["id"]
    assert add_value(client, ingredient, "cp", cp, source).status_code == 201
    if price is not None:
        r = client.post(
            f"{API}/ingredients/{ingredient}/prices",
            json={
                "supplier_id": supplier,
                "price_per_kg": price,
                "transport_cost_per_kg": transport,
                "currency_code": "MWK",
                "effective_from": "2026-01-01",
            },
        )
        assert r.status_code == 201, r.text
    return int(ingredient)


@pytest.fixture
def ids(client: TestClient) -> dict[str, int]:
    return {
        "maize": _ingredient(client, "Test maize", 9, 500, 50),
        "soya": _ingredient(client, "Test soya", 46, 1200, 100),
    }


@pytest.fixture
def base(ids: dict[str, int]) -> dict[str, Any]:
    return {
        "ingredients": [{"ingredient_id": ids["maize"]}, {"ingredient_id": ids["soya"]}],
        "batch_kg": 1000,
        "targets": {"cp": {"minimum": 20}},
        "include_transport": False,
        "price_date": "2026-06-01",
    }


def _analyse(client: TestClient, body: dict[str, Any], status: int = 200) -> dict[str, Any]:
    r = client.post(URL, json=body)
    assert r.status_code == status, r.text
    return r.json()


def test_price_rise_is_compared_with_the_base_and_nothing_is_recorded(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    scenario = {
        "name": "Soya +25%",
        "price_changes": [{"ingredient_id": ids["soya"], "change_pct": 25}],
    }
    out = _analyse(client, {"base": base, "scenarios": [scenario]})
    assert out["base"]["name"] == "Base" and out["base"]["result"]["status"] == "optimal"
    assert float(out["base"]["result"]["cost_per_kg"]) == pytest.approx(BASE_COST, abs=0.01)
    assert (out["currency"], out["price_date"], out["include_transport"]) == (
        "MWK",
        "2026-06-01",
        False,
    )
    [rise] = out["scenarios"]
    assert rise["changes"] == ["Price of Test soya changed by +25%."]
    comparison = rise["comparison"]
    assert float(comparison["cost_per_kg_change"]) == pytest.approx(300 * 11 / 37, abs=0.01)
    assert float(comparison["cost_per_kg_change_pct"]) == pytest.approx(12.596, abs=0.01)
    assert comparison["mix_changed"] is False
    assert rise["not_compared_reason"] is None
    assert "not an assessment" in out["notice"]
    # Read-only: no optimisation run was recorded and no formulation saved.
    assert client.get(f"{API}/optimisations").json()["total"] == 0
    assert client.get(f"{API}/formulations").json()["total"] == 0


def test_unavailable_ingredient_gives_a_diagnosed_scenario_that_is_not_compared(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    scenario = {"name": "No soya", "unavailable_ingredient_ids": [ids["soya"]]}
    [out] = _analyse(client, {"base": base, "scenarios": [scenario]})["scenarios"]
    assert out["changes"] == ["Test soya treated as unavailable."]
    assert out["result"]["status"] == "infeasible"
    assert out["result"]["diagnosis"] is not None
    assert out["result"]["ingredients"] == []
    assert out["comparison"] is None
    assert "infeasible" in out["not_compared_reason"]


def test_another_protein_source_can_lower_the_cost_and_one_that_is_dearer_is_left_out(
    client: TestClient, base: dict[str, Any], ids: dict[str, int]
) -> None:
    beans = _ingredient(client, "Test beans", 30, 600)
    fish = _ingredient(client, "Test fish", 60, 2000)
    out = _analyse(
        client,
        {
            "base": base,
            "scenarios": [
                {"name": "Add beans", "added_ingredients": [{"ingredient_id": beans}]},
                {"name": "Add fish", "added_ingredients": [{"ingredient_id": fish}]},
            ],
        },
    )
    assert [s["name"] for s in out["scenarios"]] == ["Add beans", "Add fish"]
    with_beans, with_fish = out["scenarios"]
    assert with_beans["changes"] == ["Test beans added as a candidate ingredient."]
    shifts = {row["key"]: row["status"] for row in with_beans["comparison"]["ingredients"]}
    assert shifts == {str(beans): "entered", str(ids["soya"]): "left", str(ids["maize"]): "changed"}
    assert float(with_beans["comparison"]["cost_per_kg_change"]) == pytest.approx(
        500 + 100 * 11 / 21 - BASE_COST, abs=0.01
    )
    # Fish is dearer per unit of protein than soya, so it is not used and nothing changes.
    # (Whole-gram rounding can move the cost by a few thousandths, never more.)
    assert float(with_fish["comparison"]["cost_per_kg_change"]) == pytest.approx(0, abs=0.01)
    assert str(fish) not in {row["key"] for row in with_fish["comparison"]["ingredients"]}
    # Added ingredients have no recorded maximum, which the scenario says (the base did not
    # list them).
    assert any("Test beans" in w for w in with_beans["warnings"])


def test_transport_in_or_out_and_a_change_in_transport_cost(
    client: TestClient, base: dict[str, Any]
) -> None:
    out = _analyse(
        client,
        {
            "base": base,
            "scenarios": [
                {"name": "With transport", "include_transport": True},
                {
                    "name": "Dearer transport",
                    "include_transport": True,
                    "transport_change_pct": 100,
                },
                {"name": "No transport", "include_transport": False},
            ],
        },
    )
    s = 11 / 37
    with_transport, dearer, same = out["scenarios"]
    assert with_transport["changes"] == ["Prices include transport."]
    assert float(with_transport["comparison"]["cost_per_kg_change"]) == pytest.approx(
        50 + 50 * s, abs=0.01
    )
    # Transport doubled: maize 600, soya 1400.
    assert dearer["changes"] == ["Prices include transport.", "Transport cost changed by +100%."]
    assert float(dearer["comparison"]["cost_per_kg_change"]) == pytest.approx(
        100 + 100 * s, abs=0.01
    )
    assert same["changes"] == ["Prices leave out transport."]
    assert float(same["comparison"]["cost_per_kg_change"]) == 0


def test_transport_change_uses_the_base_when_the_base_includes_transport(
    client: TestClient, base: dict[str, Any]
) -> None:
    body = {
        "base": base | {"include_transport": True},
        "scenarios": [{"name": "Transport -50%", "transport_change_pct": -50}],
    }
    out = _analyse(client, body)
    assert out["include_transport"] is True
    assert float(out["scenarios"][0]["comparison"]["cost_per_kg_change"]) == pytest.approx(
        -25 - 25 * 11 / 37, abs=0.01
    )


def test_a_moved_nutrient_limit_is_a_new_scenario(client: TestClient, base: dict[str, Any]) -> None:
    out = _analyse(
        client,
        {"base": base, "scenarios": [{"name": "CP 22", "target_changes": {"cp": {"minimum": 22}}}]},
    )
    [scenario] = out["scenarios"]
    assert scenario["changes"][0].endswith("replaced: minimum 22, maximum none.")
    # Soya share 13/37: the cost rises by 700 x 2/37.
    assert float(scenario["comparison"]["cost_per_kg_change"]) == pytest.approx(
        700 * 2 / 37, abs=0.01
    )
    assert {n["code"] for n in out["nutrients"]} == {"cp"}


def test_a_scenario_can_limit_a_nutrient_the_base_did_not(
    client: TestClient, base: dict[str, Any]
) -> None:
    # The test ingredients have no calcium value, so the scenario cannot be solved. It is
    # reported as missing data, never worked out with calcium as zero.
    scenario = {"name": "Add Ca", "target_changes": {"ca": {"minimum": 1}}}
    out = _analyse(client, {"base": base, "scenarios": [scenario]})
    [result] = out["scenarios"]
    assert result["result"]["status"] == "missing_data"
    assert result["comparison"] is None
    assert {n["code"] for n in out["nutrients"]} == {"cp", "ca"}


def test_an_ingredient_without_a_price_is_missing_data_not_free(
    client: TestClient, base: dict[str, Any]
) -> None:
    unpriced = _ingredient(client, "Test unpriced", 40, None)
    scenario = {"name": "Add", "added_ingredients": [{"ingredient_id": unpriced}]}
    [out] = _analyse(client, {"base": base, "scenarios": [scenario]})["scenarios"]
    assert out["result"]["status"] == "missing_data"
    assert out["comparison"] is None


def test_base_that_is_not_optimal_gives_nothing_to_compare_with(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    body = {
        "base": base | {"targets": {"cp": {"minimum": 60}}},
        "scenarios": [
            {
                "name": "Soya -10%",
                "price_changes": [{"ingredient_id": ids["soya"], "change_pct": -10}],
            }
        ],
    }
    out = _analyse(client, body)
    assert out["base"]["result"]["status"] == "infeasible"
    [scenario] = out["scenarios"]
    assert scenario["comparison"] is None
    assert "base run gave 'infeasible'" in scenario["not_compared_reason"]


def test_a_saved_run_can_be_the_base_and_a_later_change_is_reported(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    run = client.post(f"{API}/optimisations", json=base).json()
    scenario = {
        "name": "Soya +10%",
        "price_changes": [{"ingredient_id": ids["soya"], "change_pct": 10}],
    }
    out = _analyse(client, {"run_id": run["id"], "scenarios": [scenario]})
    assert out["run_id"] == run["id"]
    assert float(out["base"]["result"]["cost_per_kg"]) == float(run["result"]["cost_per_kg"])
    assert not any("changed since run" in w for w in out["warnings"])

    price = client.get(f"{API}/ingredients/{ids['maize']}/prices").json()[0]["id"]
    assert client.patch(f"{API}/prices/{price}", json={"price_per_kg": 450}).status_code == 200
    later = _analyse(client, {"run_id": run["id"], "scenarios": [scenario]})
    assert any(f"changed since run {run['id']}" in w for w in later["warnings"])
    assert float(later["base"]["result"]["cost_per_kg"]) < float(run["result"]["cost_per_kg"])
    assert client.get(f"{API}/optimisations").json()["total"] == 1


def test_unknown_run_is_404(client: TestClient) -> None:
    body = {"run_id": 999, "scenarios": [{"name": "x", "include_transport": True}]}
    assert _analyse(client, body, 404)["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    "scenario",
    [
        {"name": "Nothing changes"},
        {"name": "", "include_transport": True},
        {"name": "Too low", "price_changes": [{"ingredient_id": 1, "change_pct": -100}]},
        {"name": "Too high", "price_changes": [{"ingredient_id": 1, "change_pct": 1001}]},
        {"name": "Twice", "price_changes": [{"ingredient_id": 1, "change_pct": 5}] * 2},
        {"name": "Twice", "unavailable_ingredient_ids": [1, 1]},
        {"name": "Twice", "added_ingredients": [{"ingredient_id": 1}, {"ingredient_id": 1}]},
        {"name": "Empty limit", "target_changes": {"cp": {}}},
        {"name": "Extra", "include_transport": True, "surprise": 1},
    ],
)
def test_a_badly_formed_scenario_is_422(
    client: TestClient, base: dict[str, Any], scenario: dict[str, Any]
) -> None:
    _analyse(client, {"base": base, "scenarios": [scenario]}, 422)


def test_the_request_itself_is_checked(client: TestClient, base: dict[str, Any]) -> None:
    one = {"name": "A", "include_transport": True}
    _analyse(client, {"scenarios": [one]}, 422)
    _analyse(client, {"base": base, "run_id": 1, "scenarios": [one]}, 422)
    _analyse(client, {"base": base, "scenarios": []}, 422)
    _analyse(client, {"base": base, "scenarios": [one, {**one, "name": "a"}]}, 422)
    many = [{"name": f"S{n}", "include_transport": True} for n in range(21)]
    _analyse(client, {"base": base, "scenarios": many}, 422)
    twenty = _analyse(client, {"base": base, "scenarios": many[:20]})
    assert len(twenty["scenarios"]) == 20


def _error_fields(response: dict[str, Any]) -> list[str]:
    return [d["field"] for d in response["error"]["details"]]


def test_changes_to_ingredients_that_are_not_in_the_scenario_are_refused(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    other = _ingredient(client, "Test other", 20, 700)
    price = {"name": "P", "price_changes": [{"ingredient_id": other, "change_pct": 5}]}
    out = _analyse(client, {"base": base, "scenarios": [price]}, 422)
    assert _error_fields(out) == ["scenarios[0].price_changes[0].ingredient_id"]
    gone = {"name": "U", "unavailable_ingredient_ids": [ids["soya"], other]}
    out = _analyse(client, {"base": base, "scenarios": [gone]}, 422)
    assert _error_fields(out) == ["scenarios[0].unavailable_ingredient_ids[1]"]
    assert "Scenario 'U'" in out["error"]["message"]
    # A price change on an ingredient added by the same scenario is allowed.
    ok = {
        "name": "Both",
        "added_ingredients": [{"ingredient_id": other}],
        "price_changes": [{"ingredient_id": other, "change_pct": -50}],
    }
    [scenario] = _analyse(client, {"base": base, "scenarios": [ok]})["scenarios"]
    assert scenario["changes"] == [
        "Test other added as a candidate ingredient.",
        "Price of Test other changed by -50%.",
    ]


def test_added_ingredient_must_be_new_and_must_exist(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    dup = {"name": "D", "added_ingredients": [{"ingredient_id": ids["soya"]}]}
    out = _analyse(client, {"base": base, "scenarios": [dup]}, 422)
    assert _error_fields(out) == ["scenarios[0].added_ingredients"]
    missing = {"name": "M", "added_ingredients": [{"ingredient_id": 987_654}]}
    out = _analyse(client, {"base": base, "scenarios": [missing]}, 422)
    assert _error_fields(out)[0].startswith("scenarios[0].added_ingredients[0]")


def test_unknown_nutrient_in_a_scenario_is_refused_in_the_scenarios_terms(
    client: TestClient, base: dict[str, Any]
) -> None:
    scenario = {"name": "N", "target_changes": {"nope": {"minimum": 1}}}
    out = _analyse(client, {"base": base, "scenarios": [scenario]}, 422)
    assert _error_fields(out) == ["scenarios[0].targets.nope"]


def test_transport_cost_cannot_change_when_prices_leave_it_out(
    client: TestClient, base: dict[str, Any]
) -> None:
    scenario = {"name": "T", "transport_change_pct": 10}
    out = _analyse(client, {"base": base, "scenarios": [scenario]}, 422)
    assert _error_fields(out) == ["scenarios[0].transport_change_pct"]
    off = {"name": "T", "include_transport": False, "transport_change_pct": 10}
    _analyse(client, {"base": base | {"include_transport": True}, "scenarios": [off]}, 422)


def test_an_invalid_base_is_refused_like_an_optimiser_run(
    client: TestClient, base: dict[str, Any]
) -> None:
    scenario = {"name": "A", "include_transport": True}
    _analyse(client, {"base": base | {"targets": {}}, "scenarios": [scenario]}, 422)


def test_unexpected_calculation_errors_become_422(
    client: TestClient,
    ids: dict[str, int],
    base: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = {
        "name": "Boom",
        "price_changes": [{"ingredient_id": ids["soya"], "change_pct": 5}],
    }
    body = {"base": base, "scenarios": [scenario]}

    def refuse(*args: object, **kwargs: object) -> None:
        raise CalculationError("Refused", [{"field": "x", "issue": "no"}])

    monkeypatch.setattr(sensitivity_service, "scale_price", refuse)
    out = _analyse(client, body, 422)
    assert (
        out["error"]["code"] == "DOMAIN_RULE_VIOLATION"
        and "Scenario 'Boom'" in out["error"]["message"]
    )
    monkeypatch.undo()

    real = optimise_least_cost
    calls: list[int] = []

    def second_call_fails(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        if len(calls) == 2:
            refuse()
        return real(*args, **kwargs)

    monkeypatch.setattr(sensitivity_service, "optimise_least_cost", second_call_fails)
    out = _analyse(client, body, 422)
    assert "Scenario 'Boom'" in out["error"]["message"]
    # The base itself can also be refused.
    monkeypatch.setattr(sensitivity_service, "optimise_least_cost", refuse)
    assert _analyse(client, body, 422)["error"]["code"] == "DOMAIN_RULE_VIOLATION"
