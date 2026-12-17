from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response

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
