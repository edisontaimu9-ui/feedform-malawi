"""POST /api/v1/calculations/analyse (Phase 3B). All data below is invented test data."""

from collections.abc import Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Currency, Species
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

URL = f"{API}/calculations/analyse"


def _grain(client: TestClient, source_id: int, name: str, **values: float) -> dict[str, Any]:
    ing = make_ingredient(client, name)
    for code, value in values.items():
        assert add_value(client, ing["id"], code, value, source_id).status_code == 201
    return ing


def _price(
    client: TestClient, ing_id: int, sup_id: int, price: str, **extra: object
) -> dict[str, Any]:
    r = client.post(
        f"{API}/ingredients/{ing_id}/prices",
        json={"supplier_id": sup_id, "price_per_kg": price, **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _analyse(client: TestClient, lines: Sequence[tuple[int, float]], **extra: Any) -> Any:
    body = {
        "ingredients": [{"ingredient_id": i, "quantity_kg": q} for i, q in lines],
        **extra,
    }
    return client.post(URL, json=body)


def _nutrient(body: dict[str, Any], code: str) -> dict[str, Any]:
    return next(n for n in body["nutrients"] if n["code"] == code)


@pytest.fixture
def source(client: TestClient) -> dict[str, Any]:
    return make_source(client)


@pytest.fixture
def two_ingredients(client: TestClient, source: dict[str, Any]) -> tuple[dict, dict]:
    maize = _grain(client, source["id"], "Test maize", cp=9, me_poultry=3300, ca=0.02)
    soya = _grain(client, source["id"], "Test soya", cp=46, me_poultry=2400, ca=0.3)
    return maize, soya


def test_golden_composition_cost_and_price_rule(
    client: TestClient, two_ingredients: tuple[dict, dict]
) -> None:
    """70 kg maize + 30 kg soya, worked by hand:
    CP = (70*9 + 30*46) / 100 = 20.1 %;  ME = (70*3300 + 30*2400) / 100 = 3030 kcal/kg;
    Ca = (70*0.02 + 30*0.3) / 100 = 0.104 %.
    Cost = 70*500 + 30*1200 = 71000;  per kg 710;  per 50 kg 35500;  per 100 kg 71000.
    CP share of maize = 70*9/100 / 20.1 = 6.3/20.1 = 31.343 %.
    """
    maize, soya = two_ingredients
    sup = make_supplier(client)
    _price(client, maize["id"], sup["id"], "500")
    _price(client, soya["id"], sup["id"], "1200")

    r = _analyse(
        client,
        [(maize["id"], 70), (soya["id"], 30)],
        nutrient_codes=["cp", "me_poultry", "ca"],
    )
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["total_kg"] == 100 and body["currency"] == "MWK"
    assert [i["inclusion_pct"] for i in body["ingredients"]] == [70, 30]
    # Nutrients come back in the application's nutrient order, not request order.
    assert [n["code"] for n in body["nutrients"]] == ["me_poultry", "cp", "ca"]
    cp, me, ca = (_nutrient(body, c) for c in ("cp", "me_poultry", "ca"))
    assert cp["value"] == pytest.approx(20.1) and cp["display_value"] == 20.1
    assert me["value"] == pytest.approx(3030) and me["unit"] == "kcal_per_kg"
    assert ca["value"] == pytest.approx(0.104)
    assert cp["status"] == "complete" and cp["covered_pct"] == 100
    maize_share = next(c for c in cp["contributions"] if c["ingredient_id"] == maize["id"])
    assert maize_share["contribution"] == pytest.approx(6.3)
    assert maize_share["share_pct"] == pytest.approx(31.343, abs=1e-3)

    cost = body["cost"]
    assert cost["status"] == "complete"
    # Money is a decimal string, never a float.
    assert (cost["total"], cost["per_kg"]) == ("71000.00", "710.00")
    assert (cost["per_50kg"], cost["per_100kg"]) == ("35500.00", "71000.00")
    first = body["ingredients"][0]
    assert first["cost"] == "35000.00"
    assert first["price"]["selection"] == "lowest_effective_price"
    assert first["price"]["supplier"] == {"id": sup["id"], "name": "Test supplier"}
    assert first["price"]["effective_price_per_kg"] == "500.0000"

    assert body["missing_data"] == {"nutrients": [], "prices": []}
    quality = body["data_quality"]
    assert quality["nutrients_complete"] == 3 and quality["nutrients_incomplete"] == 0
    # The test values are user estimates, so the result must not look verified.
    assert quality["weakest_verification"] == "estimated" and quality["fully_verified"] is False
    assert "not an assessment of nutritional adequacy" in body["notice"]


def test_default_nutrients_are_the_13_core_nutrients(
    client: TestClient, two_ingredients: tuple[dict, dict]
) -> None:
    maize, _ = two_ingredients
    body = _analyse(client, [(maize["id"], 10)]).json()
    assert len(body["nutrients"]) == 13
    # Only cp, me_poultry and ca have data; every other core nutrient is incomplete, not zero.
    incomplete = [n for n in body["nutrients"] if n["status"] == "incomplete"]
    assert len(incomplete) == 10
    assert all(n["value"] is None and n["display_value"] is None for n in incomplete)
    assert body["data_quality"]["nutrients_incomplete"] == 10


def test_missing_value_is_incomplete_never_zero(client: TestClient, source: dict) -> None:
    has = _grain(client, source["id"], "Test has CP", cp=20)
    lacks = _grain(client, source["id"], "Test lacks CP", ca=1)
    body = _analyse(client, [(has["id"], 50), (lacks["id"], 50)], nutrient_codes=["cp"]).json()
    cp = _nutrient(body, "cp")
    # Treating the gap as zero would give 10 %. It must be reported as unknown.
    assert cp["status"] == "incomplete" and cp["value"] is None
    assert cp["missing_ingredients"] == ["Test lacks CP"]
    assert cp["covered_pct"] == 50
    assert cp["contributions"][0]["share_pct"] is None
    assert body["missing_data"]["nutrients"] == [
        {
            "nutrient_code": "cp",
            "nutrient_name": "Crude protein",
            "ingredients": ["Test lacks CP"],
        }
    ]


def test_recorded_zero_is_a_real_value(client: TestClient, source: dict) -> None:
    zero = _grain(client, source["id"], "Test zero CP", cp=0)
    some = _grain(client, source["id"], "Test some CP", cp=20)
    body = _analyse(client, [(zero["id"], 50), (some["id"], 50)], nutrient_codes=["cp"]).json()
    cp = _nutrient(body, "cp")
    assert cp["status"] == "complete" and cp["value"] == pytest.approx(10)


def test_only_the_selected_value_is_used(client: TestClient, source: dict) -> None:
    ing = make_ingredient(client, "Test two sources")
    other = make_source(client, title="Other source")
    first = add_value(client, ing["id"], "cp", 10, source["id"]).json()
    second = add_value(client, ing["id"], "cp", 30, other["id"]).json()
    assert first["is_selected"] and not second["is_selected"]

    def cp_value() -> float:
        body = _analyse(client, [(ing["id"], 1)], nutrient_codes=["cp"]).json()
        return _nutrient(body, "cp")["value"]

    assert cp_value() == pytest.approx(10)
    client.post(f"{API}/ingredients/{ing['id']}/nutrient-values/{second['id']}/select")
    assert cp_value() == pytest.approx(30)
    # Removing the selected value leaves a gap. The unselected 10 is not promoted silently.
    client.delete(f"{API}/ingredients/{ing['id']}/nutrient-values/{second['id']}")
    body = _analyse(client, [(ing["id"], 1)], nutrient_codes=["cp"]).json()
    assert _nutrient(body, "cp")["status"] == "incomplete"
    assert _nutrient(body, "cp")["value"] is None


def test_verification_status_is_carried_into_the_result(client: TestClient) -> None:
    lab = make_source(
        client,
        source_type="laboratory",
        title="Test lab report",
        lab_name="Test lab",
    )
    ing = make_ingredient(client, "Test lab grain")
    add_value(
        client,
        ing["id"],
        "cp",
        12,
        lab["id"],
        verification_status="verified",
        analysis_date="2026-01-05",
    )
    body = _analyse(client, [(ing["id"], 5)], nutrient_codes=["cp"]).json()
    assert _nutrient(body, "cp")["weakest_verification"] == "verified"
    assert body["data_quality"]["fully_verified"] is True

    est = _grain(client, make_source(client, title="Estimate")["id"], "Test est", cp=14)
    mixed = _analyse(client, [(ing["id"], 5), (est["id"], 5)], nutrient_codes=["cp"]).json()
    assert _nutrient(mixed, "cp")["weakest_verification"] == "estimated"
    assert mixed["data_quality"]["fully_verified"] is False


def test_species_specific_nutrient_uses_the_requested_species(
    client: TestClient, session: Session, source: dict
) -> None:
    ing = _grain(client, source["id"], "Test species grain", me_poultry=3000)
    session.add(Species(code="test_species", name="Test species"))
    session.flush()
    ok = _analyse(client, [(ing["id"], 10)], nutrient_codes=["me_poultry"]).json()
    assert _nutrient(ok, "me_poultry")["value"] == pytest.approx(3000)
    other = _analyse(
        client, [(ing["id"], 10)], nutrient_codes=["me_poultry"], species_code="test_species"
    ).json()
    assert _nutrient(other, "me_poultry")["status"] == "incomplete"
    bad = _analyse(client, [(ing["id"], 10)], species_code="nope")
    assert bad.status_code == 422 and bad.json()["error"]["details"][0]["field"] == "species_code"


def test_exact_decimal_arithmetic(client: TestClient, source: dict) -> None:
    a = _grain(client, source["id"], "Test A", cp=9)
    b = _grain(client, source["id"], "Test B", cp=46)
    body = _analyse(client, [(a["id"], 0.1), (b["id"], 0.2)], nutrient_codes=["cp"]).json()
    # (0.1*9 + 0.2*46) / 0.3 = 10.1 / 0.3 = 33.666...
    cp = _nutrient(body, "cp")
    assert cp["display_value"] == 33.667
    assert [i["inclusion_pct"] for i in body["ingredients"]] == [
        pytest.approx(33.3333333, abs=1e-6),
        pytest.approx(66.6666667, abs=1e-6),
    ]


def test_zero_quantity_ingredient_does_not_make_results_incomplete(
    client: TestClient, source: dict
) -> None:
    full = _grain(client, source["id"], "Test full", cp=20)
    bare = make_ingredient(client, "Test no data, no price")
    body = _analyse(client, [(full["id"], 10), (bare["id"], 0)], nutrient_codes=["cp"]).json()
    assert _nutrient(body, "cp")["status"] == "complete"
    assert body["missing_data"]["nutrients"] == []
    assert body["missing_data"]["prices"] == ["Test full"]  # only the one actually in the batch


# --- price resolution -------------------------------------------------------------------------


def _priced_one(client: TestClient, source: dict) -> tuple[dict, dict, dict]:
    ing = _grain(client, source["id"], "Test priced", cp=10)
    cheap, dear = make_supplier(client, "Test cheap"), make_supplier(client, "Test dear")
    return ing, cheap, dear


def _line(body: dict[str, Any]) -> dict[str, Any]:
    return body["ingredients"][0]["price"]


def test_cheapest_supplier_wins_and_the_choice_is_explained(
    client: TestClient, source: dict
) -> None:
    ing, cheap, dear = _priced_one(client, source)
    _price(client, ing["id"], dear["id"], "600")
    _price(client, ing["id"], cheap["id"], "480")
    body = _analyse(client, [(ing["id"], 10)]).json()
    price = _line(body)
    assert (
        price["supplier"]["name"] == "Test cheap" and price["selection"] == "lowest_effective_price"
    )
    assert price["note"] == "Cheapest of 2 suppliers"
    assert body["cost"]["total"] == "4800.00"


def test_named_supplier_is_used_even_if_dearer(client: TestClient, source: dict) -> None:
    ing, cheap, dear = _priced_one(client, source)
    _price(client, ing["id"], dear["id"], "600")
    _price(client, ing["id"], cheap["id"], "480")
    body = client.post(
        URL,
        json={
            "ingredients": [
                {"ingredient_id": ing["id"], "quantity_kg": 10, "supplier_id": dear["id"]}
            ]
        },
    ).json()
    assert _line(body)["supplier"]["name"] == "Test dear"
    assert _line(body)["selection"] == "supplier_chosen"
    assert body["cost"]["total"] == "6000.00"


def test_named_supplier_without_a_price_does_not_fall_back(
    client: TestClient, source: dict
) -> None:
    ing, cheap, dear = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "480")
    body = client.post(
        URL,
        json={
            "ingredients": [
                {"ingredient_id": ing["id"], "quantity_kg": 10, "supplier_id": dear["id"]}
            ]
        },
    ).json()
    assert _line(body)["status"] == "no_price" and _line(body)["supplier"] is None
    assert body["cost"]["status"] == "incomplete" and body["cost"]["total"] is None
    assert body["missing_data"]["prices"] == ["Test priced"]
    assert body["ingredients"][0]["cost"] is None


def test_no_price_at_all_gives_incomplete_cost_not_zero(client: TestClient, source: dict) -> None:
    ing = _grain(client, source["id"], "Test unpriced", cp=10)
    body = _analyse(client, [(ing["id"], 10)]).json()
    assert body["cost"]["status"] == "incomplete"
    assert body["cost"]["total"] is None and body["cost"]["per_kg"] is None
    assert _line(body)["status"] == "no_price" and "No price in effect" in _line(body)["note"]
    # Nutrient results are still returned.
    assert _nutrient(body, "cp")["status"] == "complete"


def test_unavailable_price_skipped_automatically_but_warned_when_chosen(
    client: TestClient, source: dict
) -> None:
    ing, cheap, dear = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "400", availability_status="unavailable")
    _price(client, ing["id"], dear["id"], "600")
    auto = _analyse(client, [(ing["id"], 10)]).json()
    assert _line(auto)["supplier"]["name"] == "Test dear" and auto["warnings"] == []
    chosen = client.post(
        URL,
        json={
            "ingredients": [
                {"ingredient_id": ing["id"], "quantity_kg": 10, "supplier_id": cheap["id"]}
            ]
        },
    ).json()
    assert _line(chosen)["supplier"]["name"] == "Test cheap"
    assert chosen["warnings"] == [
        "Test priced: Test cheap is marked unavailable for this ingredient"
    ]


def test_only_unavailable_prices_means_no_price(client: TestClient, source: dict) -> None:
    ing, cheap, _ = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "400", availability_status="unavailable")
    body = _analyse(client, [(ing["id"], 10)]).json()
    assert _line(body)["status"] == "no_price"
    assert "active, available supplier" in _line(body)["note"]


def test_inactive_supplier_is_skipped_and_cannot_be_named(client: TestClient, source: dict) -> None:
    ing, cheap, dear = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "400")
    _price(client, ing["id"], dear["id"], "600")
    client.post(f"{API}/suppliers/{cheap['id']}/deactivate")
    assert _line(_analyse(client, [(ing["id"], 10)]).json())["supplier"]["name"] == "Test dear"
    r = client.post(
        URL,
        json={
            "ingredients": [
                {"ingredient_id": ing["id"], "quantity_kg": 10, "supplier_id": cheap["id"]}
            ]
        },
    )
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "ingredients[0].supplier_id"


def test_prices_in_another_currency_are_not_converted(
    client: TestClient, session: Session, source: dict
) -> None:
    session.add(Currency(code="USD", name="US dollar", symbol="$", minor_units=2))
    session.flush()
    ing, cheap, _ = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "0.5", currency_code="USD")
    mwk = _analyse(client, [(ing["id"], 10)]).json()
    assert _line(mwk)["status"] == "no_price" and "none in MWK" in _line(mwk)["note"]
    usd = _analyse(client, [(ing["id"], 10)], currency_code="usd").json()
    assert usd["currency"] == "USD" and usd["cost"]["currency"] == "USD"
    assert usd["cost"]["total"] == "5.00"


def test_transport_follows_the_setting_and_can_be_overridden(
    client: TestClient, source: dict
) -> None:
    ing, cheap, _ = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "500", transport_cost_per_kg="25")

    off = _analyse(client, [(ing["id"], 10)]).json()
    assert off["cost"]["total"] == "5000.00" and _line(off)["transport_included"] is False
    assert _line(off)["transport_cost_per_kg"] == "25.0000"

    on = _analyse(client, [(ing["id"], 10)], include_transport=True).json()
    assert on["cost"]["total"] == "5250.00" and _line(on)["transport_included"] is True
    assert _line(on)["effective_price_per_kg"] == "525.0000"
    assert _line(on)["price_per_kg"] == "500.0000"

    client.patch(f"{API}/settings", json={"include_transport_in_price": True})
    assert _analyse(client, [(ing["id"], 10)]).json()["cost"]["total"] == "5250.00"
    forced_off = _analyse(client, [(ing["id"], 10)], include_transport=False).json()
    assert forced_off["cost"]["total"] == "5000.00"


def test_transport_can_change_which_supplier_is_cheapest(client: TestClient, source: dict) -> None:
    ing, near, far = _priced_one(client, source)
    _price(client, ing["id"], far["id"], "450", transport_cost_per_kg="100")
    _price(client, ing["id"], near["id"], "500", transport_cost_per_kg="10")
    without = _analyse(client, [(ing["id"], 1)], include_transport=False).json()
    with_transport = _analyse(client, [(ing["id"], 1)], include_transport=True).json()
    assert _line(without)["supplier"]["name"] == "Test dear"  # 450 < 500
    assert _line(with_transport)["supplier"]["name"] == "Test cheap"  # 510 < 550


def test_price_date_selects_the_price_in_effect(client: TestClient, source: dict) -> None:
    ing, cheap, _ = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "500", effective_from="2026-01-10")
    _price(client, ing["id"], cheap["id"], "550", effective_from="2026-03-01")

    def total(day: str) -> Any:
        body = _analyse(client, [(ing["id"], 10)], price_date=day).json()
        assert body["price_date"] == day
        return body["cost"]["total"]

    assert total("2026-01-09") is None  # before any price existed
    assert total("2026-01-10") == "5000.00"
    assert total("2026-02-28") == "5000.00"  # last day of the first price
    assert total("2026-03-01") == "5500.00"


# --- validation -------------------------------------------------------------------------------


def _error(r: Any) -> dict[str, Any]:
    assert r.status_code == 422, r.text
    return r.json()["error"]


def test_rejects_an_empty_or_malformed_request(client: TestClient) -> None:
    assert _error(client.post(URL, json={"ingredients": []}))["code"] == "VALIDATION_ERROR"
    assert _error(client.post(URL, json={}))["code"] == "VALIDATION_ERROR"
    extra = client.post(URL, json={"ingredients": [{"ingredient_id": 1, "quantity_kg": 1}], "x": 1})
    assert _error(extra)["code"] == "VALIDATION_ERROR"
    bad_qty = client.post(URL, json={"ingredients": [{"ingredient_id": 1, "quantity_kg": -1}]})
    assert _error(bad_qty)["details"][0]["field"] == "ingredients.0.quantity_kg"
    not_number = client.post(URL, json={"ingredients": [{"ingredient_id": 1, "quantity_kg": "x"}]})
    assert _error(not_number)["code"] == "VALIDATION_ERROR"


def test_reports_every_problem_with_ingredients_together(client: TestClient, source: dict) -> None:
    good = _grain(client, source["id"], "Test good", cp=10)
    gone = _grain(client, source["id"], "Test gone", cp=10)
    client.post(f"{API}/ingredients/{gone['id']}/deactivate")
    err = _error(_analyse(client, [(good["id"], 1), (good["id"], 2), (gone["id"], 1), (999999, 1)]))
    assert err["code"] == "DOMAIN_RULE_VIOLATION"
    issues = {d["field"]: d["issue"] for d in err["details"]}
    assert "more than once" in issues["ingredients[1].ingredient_id"]
    assert "inactive" in issues["ingredients[2].ingredient_id"]
    assert issues["ingredients[3].ingredient_id"] == "Ingredient not found"


def test_unknown_supplier_is_rejected(client: TestClient, source: dict) -> None:
    ing = _grain(client, source["id"], "Test x", cp=10)
    r = client.post(
        URL,
        json={
            "ingredients": [{"ingredient_id": ing["id"], "quantity_kg": 1, "supplier_id": 999999}]
        },
    )
    assert _error(r)["details"][0] == {
        "field": "ingredients[0].supplier_id",
        "issue": "Supplier not found",
    }


def test_all_zero_quantities_are_rejected(client: TestClient, source: dict) -> None:
    ing = _grain(client, source["id"], "Test zero batch", cp=10)
    err = _error(_analyse(client, [(ing["id"], 0)]))
    assert "greater than zero" in err["details"][0]["issue"]


def test_unknown_nutrient_and_currency_are_rejected(client: TestClient, source: dict) -> None:
    ing = _grain(client, source["id"], "Test y", cp=10)
    err = _error(_analyse(client, [(ing["id"], 1)], nutrient_codes=["cp", "nope", "nada"]))
    assert [d["issue"] for d in err["details"]] == [
        "Unknown nutrient 'nope'",
        "Unknown nutrient 'nada'",
    ]
    err = _error(_analyse(client, [(ing["id"], 1)], currency_code="XXX"))
    assert err["details"][0]["field"] == "currency_code"


def test_repeated_nutrient_codes_are_calculated_once(client: TestClient, source: dict) -> None:
    ing = _grain(client, source["id"], "Test dup codes", cp=10)
    body = _analyse(client, [(ing["id"], 1)], nutrient_codes=["cp", "cp"]).json()
    assert [n["code"] for n in body["nutrients"]] == ["cp"]


def test_analysis_is_read_only_and_repeatable(
    client: TestClient, two_ingredients: tuple[dict, dict]
) -> None:
    maize, soya = two_ingredients
    before = client.get(f"{API}/ingredients/{maize['id']}").json()
    lines = [(maize["id"], 70), (soya["id"], 30)]
    first = _analyse(client, lines, price_date="2026-06-01").json()
    second = _analyse(client, list(reversed(lines)), price_date="2026-06-01").json()
    # Same inputs give the same numbers whatever the order of the ingredients.
    assert _nutrient(first, "cp")["value"] == _nutrient(second, "cp")["value"]
    assert client.get(f"{API}/ingredients/{maize['id']}").json() == before
    assert client.get(f"{API}/ingredients?status=all").json()["total"] == 2


def test_named_supplier_price_in_another_currency_is_not_used(
    client: TestClient, session: Session, source: dict
) -> None:
    session.add(Currency(code="USD", name="US dollar", symbol="$", minor_units=2))
    session.flush()
    ing, cheap, _ = _priced_one(client, source)
    _price(client, ing["id"], cheap["id"], "0.5", currency_code="USD")
    body = client.post(
        URL,
        json={
            "ingredients": [
                {"ingredient_id": ing["id"], "quantity_kg": 10, "supplier_id": cheap["id"]}
            ]
        },
    ).json()
    assert _line(body)["status"] == "no_price"
    assert _line(body)["note"] == "The chosen supplier's price is not in MWK"


@pytest.mark.parametrize(
    ("line", "extra"),
    [
        ({"ingredient_id": 2**63}, {}),
        ({"ingredient_id": 0}, {}),
        ({"supplier_id": 2**40}, {}),
        ({}, {"nutrient_codes": ["cp\x00"]}),
        ({}, {"species_code": "poultry\x00"}),
        ({}, {"currency_code": "\x00WK"}),
    ],
)
def test_malformed_identifiers_are_rejected_not_crashed(
    client: TestClient, line: dict[str, Any], extra: dict[str, Any]
) -> None:
    body = {"ingredients": [{"ingredient_id": 1, "quantity_kg": 1, **line}], **extra}
    r = client.post(URL, json=body)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
