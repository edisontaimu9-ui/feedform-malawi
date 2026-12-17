from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.db.models import Currency
from tests.factories import API, make_ingredient, make_supplier


def _price(
    client: TestClient, ing_id: int, sup_id: int, price: str = "500", **extra: object
) -> Response:
    return client.post(
        f"{API}/ingredients/{ing_id}/prices",
        json={"supplier_id": sup_id, "price_per_kg": price, **extra},
    )


def test_supplier_crud_and_filters(client: TestClient) -> None:
    s = make_supplier(client, "Test Agro", district="Zomba", phone="0999", email="a@b.mw")
    assert s["is_active"] is True and s["district"] == "Zomba"
    r = client.patch(f"{API}/suppliers/{s['id']}", json={"contact_person": "Mr T"})
    assert r.json()["contact_person"] == "Mr T"
    assert client.get(f"{API}/suppliers?q=zomba").json()["total"] == 1
    client.post(f"{API}/suppliers/{s['id']}/deactivate")
    assert client.get(f"{API}/suppliers").json()["total"] == 0
    assert client.get(f"{API}/suppliers?status=inactive").json()["total"] == 1
    assert client.post(f"{API}/suppliers/{s['id']}/reactivate").json()["is_active"] is True


def test_supplier_validation(client: TestClient) -> None:
    make_supplier(client, "Test Dup")
    assert client.post(f"{API}/suppliers", json={"name": "test dup"}).status_code == 409
    assert client.post(f"{API}/suppliers", json={"name": ""}).status_code == 422
    r = client.post(f"{API}/suppliers", json={"name": "Bad mail", "email": "not-an-email"})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "email"
    assert client.get(f"{API}/suppliers/999999").status_code == 404


def test_first_price_defaults_to_mwk_and_money_is_a_string(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    r = _price(client, ing["id"], sup["id"], "1250.5")
    assert r.status_code == 201
    body = r.json()
    assert body["currency_code"] == "MWK"
    assert body["price_per_kg"] == "1250.5000" and isinstance(body["price_per_kg"], str)
    assert body["transport_cost_per_kg"] == "0.0000"
    assert body["effective_to"] is None and body["supplier"]["id"] == sup["id"]


def test_new_price_closes_previous_and_keeps_history(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    d1 = date(2026, 1, 10)
    d2 = date(2026, 3, 1)
    _price(client, ing["id"], sup["id"], "500", effective_from=d1.isoformat())
    _price(client, ing["id"], sup["id"], "550", effective_from=d2.isoformat())
    current = client.get(f"{API}/ingredients/{ing['id']}/prices").json()
    assert [p["price_per_kg"] for p in current] == ["550.0000"]
    history = client.get(f"{API}/ingredients/{ing['id']}/prices?history=true").json()
    assert [p["price_per_kg"] for p in history] == ["550.0000", "500.0000"]
    assert history[1]["effective_to"] == (d2 - timedelta(days=1)).isoformat()


def test_price_not_after_current_start_is_rejected(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    _price(client, ing["id"], sup["id"], "500", effective_from="2026-05-01")
    for day in ("2026-05-01", "2026-04-01"):
        r = _price(client, ing["id"], sup["id"], "600", effective_from=day)
        assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "effective_from"
    assert len(client.get(f"{API}/ingredients/{ing['id']}/prices?history=true").json()) == 1


def test_prices_from_different_suppliers_coexist(client: TestClient) -> None:
    ing = make_ingredient(client)
    a, b = make_supplier(client, "Test A"), make_supplier(client, "Test B")
    _price(client, ing["id"], a["id"], "500")
    _price(client, ing["id"], b["id"], "480")
    assert len(client.get(f"{API}/ingredients/{ing['id']}/prices").json()) == 2
    assert len(client.get(f"{API}/suppliers/{a['id']}/prices").json()) == 1


@pytest.mark.parametrize("price", ["0", "-5", "abc", "1.23456"])
def test_invalid_prices(client: TestClient, price: str) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    assert _price(client, ing["id"], sup["id"], price).status_code == 422


def test_unknown_currency_and_inactive_parents(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    assert _price(client, ing["id"], sup["id"], currency_code="ZZZ").status_code == 422
    client.post(f"{API}/suppliers/{sup['id']}/deactivate")
    assert _price(client, ing["id"], sup["id"]).status_code == 422
    sup2 = make_supplier(client, "Test Two")
    client.post(f"{API}/ingredients/{ing['id']}/deactivate")
    assert _price(client, ing["id"], sup2["id"]).status_code == 422
    assert _price(client, 999999, sup2["id"]).status_code == 404


def test_correct_a_price_in_place(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    p = _price(client, ing["id"], sup["id"], "500").json()
    r = client.patch(
        f"{API}/prices/{p['id']}",
        json={"price_per_kg": "505", "transport_cost_per_kg": "12.5", "notes": "typo"},
    )
    assert r.status_code == 200
    assert r.json()["price_per_kg"] == "505.0000" and r.json()["transport_cost_per_kg"] == "12.5000"
    assert client.patch(f"{API}/prices/{p['id']}", json={"price_per_kg": None}).status_code == 422
    assert client.patch(f"{API}/prices/{p['id']}", json={"currency_code": "ZZZ"}).status_code == 422
    assert client.patch(f"{API}/prices/999999", json={"notes": "x"}).status_code == 404


def test_supplier_with_prices_cannot_be_deleted(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    p = _price(client, ing["id"], sup["id"]).json()
    assert client.delete(f"{API}/suppliers/{sup['id']}").status_code == 409
    assert client.delete(f"{API}/prices/{p['id']}").status_code == 204
    assert client.delete(f"{API}/suppliers/{sup['id']}").status_code == 204


def test_availability_and_quantities(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    r = _price(
        client,
        ing["id"],
        sup["id"],
        availability_status="limited",
        min_order_kg=50,
        available_quantity_kg=2000.5,
    )
    assert r.status_code == 201
    assert r.json()["availability_status"] == "limited"
    assert r.json()["min_order_kg"] == 50 and r.json()["available_quantity_kg"] == 2000.5
    assert (
        _price(client, ing["id"], make_supplier(client, "T3")["id"], min_order_kg=-1).status_code
        == 422
    )


def test_deleting_the_newest_price_reopens_the_one_it_closed(client: TestClient) -> None:
    ing, sup = make_ingredient(client), make_supplier(client)
    other = make_supplier(client, "Other supplier")
    first = _price(client, ing["id"], sup["id"], effective_from="2026-01-01").json()
    second = _price(client, ing["id"], sup["id"], effective_from="2026-03-01").json()
    third = _price(client, ing["id"], sup["id"], effective_from="2026-05-01").json()
    _price(client, ing["id"], other["id"], effective_from="2026-01-01")
    url = f"{API}/ingredients/{ing['id']}/prices?history=true"

    def ends() -> dict[int, str | None]:
        return {p["id"]: p["effective_to"] for p in client.get(url).json()}

    # Deleting a closed price changes no other row.
    assert client.delete(f"{API}/prices/{first['id']}").status_code == 204
    assert ends()[second["id"]] == "2026-04-30"
    assert client.delete(f"{API}/prices/{third['id']}").status_code == 204
    after = ends()
    assert after[second["id"]] is None
    assert len(after) == 2


# --- Phase 8B: supplier comparison ---


def _cmp(client: TestClient, ing_id: int, **params: object) -> dict[str, Any]:
    r = client.get(f"{API}/ingredients/{ing_id}/price-comparison", params=params)
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def test_comparison_ranks_suppliers_and_reports_transport_effect(client: TestClient) -> None:
    ing = make_ingredient(client)
    a, b = make_supplier(client, "Cmp A"), make_supplier(client, "Cmp B")
    _price(client, ing["id"], a["id"], "500", transport_cost_per_kg="80")
    _price(client, ing["id"], b["id"], "540", transport_cost_per_kg="10")
    plain = _cmp(client, ing["id"], include_transport="false")
    assert [r["supplier"]["id"] for r in plain["rows"]] == [a["id"], b["id"]]
    assert plain["cheapest_supplier_id"] == a["id"] and plain["transport_changes_cheapest"] is True
    assert plain["rows"][1]["difference_per_kg"] == "40.0000"
    assert plain["rows"][1]["difference_pct"] == 8.0
    delivered = _cmp(client, ing["id"], include_transport="true")
    assert delivered["cheapest_supplier_id"] == b["id"]
    assert delivered["rows"][0]["comparison_price_per_kg"] == "550.0000"
    assert any("transport" in n for n in delivered["notes"])


def test_comparison_quantity_total_and_limits(client: TestClient) -> None:
    ing = make_ingredient(client)
    a, b = make_supplier(client, "Qty A"), make_supplier(client, "Qty B")
    _price(client, ing["id"], a["id"], "500", min_order_kg=1000)
    _price(client, ing["id"], b["id"], "520", available_quantity_kg=2000)
    body = _cmp(client, ing["id"], quantity_kg="250", include_transport="false")
    assert (
        body["rows"][0]["supplier"]["id"] == b["id"]
        and body["rows"][0]["total_cost"] == "130000.00"
    )
    assert body["rows"][1]["rank"] is None
    assert body["rows"][1]["issues"][0]["code"] == "below_minimum_order"
    assert body["cheapest_supplier_id"] == b["id"]


def test_comparison_excludes_other_currencies_and_future_prices(
    client: TestClient, session: Session
) -> None:
    session.add(Currency(code="USD", name="US dollar", symbol="$", minor_units=2))
    session.flush()
    ing = make_ingredient(client)
    sup = make_supplier(client, "Cur A")
    other = make_supplier(client, "Cur B")
    _price(client, ing["id"], sup["id"], "500")
    _price(client, ing["id"], other["id"], "1", currency_code="USD")
    body = _cmp(client, ing["id"], include_transport="false")
    assert [r["supplier"]["id"] for r in body["rows"]] == [sup["id"]]
    assert body["other_currency_prices"] == 1 and any(
        "another currency" in n for n in body["notes"]
    )
    usd = _cmp(client, ing["id"], currency_code="USD", include_transport="false")
    assert [r["supplier"]["id"] for r in usd["rows"]] == [other["id"]]
    past = _cmp(client, ing["id"], price_date="2000-01-01")
    assert past["rows"] == [] and past["cheapest_supplier_id"] is None
    assert any("No supplier has a price" in n for n in past["notes"])


def test_comparison_inactive_supplier_and_validation(client: TestClient) -> None:
    ing = make_ingredient(client)
    sup = make_supplier(client, "Inact A")
    _price(client, ing["id"], sup["id"], "500")
    client.post(f"{API}/suppliers/{sup['id']}/deactivate")
    body = _cmp(client, ing["id"], include_transport="false")
    assert body["rows"][0]["rank"] is None and body["cheapest_supplier_id"] is None
    assert body["rows"][0]["issues"][0]["code"] == "supplier_inactive"
    url = f"{API}/ingredients/{ing['id']}/price-comparison"
    assert client.get(url, params={"quantity_kg": "0"}).status_code == 422
    assert client.get(url, params={"currency_code": "ZZZ"}).status_code == 422
    assert client.get(f"{API}/ingredients/999999/price-comparison").status_code == 404
    assert client.get(f"{API}/ingredients/99999999999/price-comparison").status_code == 422


def test_comparison_defaults_transport_from_settings(client: TestClient) -> None:
    ing = make_ingredient(client)
    sup = make_supplier(client, "Set A")
    _price(client, ing["id"], sup["id"], "500", transport_cost_per_kg="25")
    current = client.get(f"{API}/settings").json()["include_transport_in_price"]
    body = _cmp(client, ing["id"])
    assert body["include_transport"] is current
