"""Saved formulations. All ingredient values, prices and targets are invented test data."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Formulation
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

URL = f"{API}/formulations"


@pytest.fixture
def body(client: TestClient) -> dict[str, Any]:
    source = make_source(client)["id"]
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, price, quantity in [("Test maize", 9, 500, 70), ("Test soya", 46, 1200, 30)]:
        ingredient = make_ingredient(client, name)["id"]
        assert add_value(client, ingredient, "cp", cp, source).status_code == 201
        r = client.post(
            f"{API}/ingredients/{ingredient}/prices",
            json={
                "supplier_id": supplier,
                "price_per_kg": price,
                "currency_code": "MWK",
                "effective_from": "2026-01-01",
            },
        )
        assert r.status_code == 201, r.text
        lines.append({"ingredient_id": ingredient, "quantity_kg": quantity})
    return {
        "name": "Test mix",
        "ingredients": lines,
        "batch_kg": 100,
        "targets": {"cp": {"minimum": 20}},
    }


def test_save_stores_a_snapshot(client: TestClient, body: dict[str, Any]) -> None:
    r = client.post(URL, json=body)
    assert r.status_code == 201, r.text
    saved = r.json()
    assert r.headers["Location"] == f"/formulations/{saved['id']}"
    assert (saved["adequacy_status"], saved["method"]) == ("meets", "manual")
    assert (saved["total_cost"], saved["cost_per_kg"]) == ("71000.00", "710.00")
    assert [i["price_per_kg"] for i in saved["ingredients"]] == ["500.0000", "1200.0000"]
    nutrients = {n["nutrient_code"]: n for n in saved["nutrients"]}
    assert len(nutrients) == 13
    assert (nutrients["cp"]["value"], nutrients["cp"]["status"]) == (20.1, "meets")
    assert nutrients["cp"]["minimum"] == 20
    assert (nutrients["ca"]["value"], nutrients["ca"]["status"]) == (None, "missing_data")
    assert nutrients["ca"]["missing_ingredients"] == ["Test maize", "Test soya"]

    # A later price change does not alter what was saved.
    price = client.get(f"{API}/ingredients/{body['ingredients'][0]['ingredient_id']}/prices")
    client.patch(f"{API}/prices/{price.json()[0]['id']}", json={"price_per_kg": 900})
    again = client.get(f"{URL}/{saved['id']}").json()
    assert again["cost_per_kg"] == "710.00"

    listed = client.get(URL).json()
    assert (listed["total"], listed["items"][0]["name"]) == (1, "Test mix")


def test_untargeted_value_and_missing_price(client: TestClient, body: dict[str, Any]) -> None:
    body["targets"] = {}
    extra = make_ingredient(client, "Test unpriced")["id"]
    body["ingredients"].append({"ingredient_id": extra, "quantity_kg": 0})
    saved = client.post(URL, json=body).json()
    assert saved["adequacy_status"] == "not_assessed"
    cp = next(n for n in saved["nutrients"] if n["nutrient_code"] == "cp")
    assert cp["status"] == "no_requirement"
    assert saved["ingredients"][2]["price_per_kg"] is None


def test_replace_and_delete(client: TestClient, body: dict[str, Any]) -> None:
    first = client.post(URL, json=body).json()
    body.update(name="Renamed mix", batch_kg=200, targets={"cp": {"minimum": 30}})
    for line in body["ingredients"]:
        line["quantity_kg"] *= 2
    r = client.put(f"{URL}/{first['id']}", json=body)
    assert r.status_code == 200, r.text
    updated = r.json()
    assert (updated["id"], updated["name"], updated["adequacy_status"]) == (
        first["id"],
        "Renamed mix",
        "fails",
    )
    assert (len(updated["ingredients"]), updated["total_cost"]) == (2, "142000.00")

    assert client.delete(f"{URL}/{first['id']}").status_code == 204
    for method in ("get", "delete"):
        assert getattr(client, method)(f"{URL}/{first['id']}").status_code == 404
    assert client.put(f"{URL}/{first['id']}", json=body).status_code == 404


def test_names_are_unique_ignoring_case(client: TestClient, body: dict[str, Any]) -> None:
    client.post(URL, json=body)
    r = client.post(URL, json={**body, "name": "  test   MIX "})
    assert r.status_code == 409, r.text
    other = client.post(URL, json={**body, "name": "Other"}).json()
    assert client.put(f"{URL}/{other['id']}", json=body).status_code == 409


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"batch_kg": 101}, "DOMAIN_RULE_VIOLATION"),
        ({"name": "   "}, "VALIDATION_ERROR"),
        ({"name": ""}, "VALIDATION_ERROR"),
        ({"name": "a\x00b"}, "VALIDATION_ERROR"),
        ({"total_cost": 1}, "VALIDATION_ERROR"),
    ],
)
def test_rejected_saves_store_nothing(
    client: TestClient, body: dict[str, Any], change: dict[str, Any], code: str
) -> None:
    r = client.post(URL, json={**body, **change})
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == code
    assert client.get(URL).json()["total"] == 0


def test_used_ingredient_cannot_be_deleted(client: TestClient, body: dict[str, Any]) -> None:
    client.post(URL, json=body)
    ingredient = body["ingredients"][0]["ingredient_id"]
    r = client.delete(f"{API}/ingredients/{ingredient}?confirm=true")
    assert r.status_code == 409
    assert r.json()["error"]["details"] == [{"field": "usage", "issue": "saved formulations: 1"}]


def test_concurrent_name_clash_is_a_conflict(
    client: TestClient,
    body: dict[str, Any],
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another request takes the name between the check and the insert."""
    flush = session.flush

    def clash(*args: Any) -> None:
        if any(isinstance(obj, Formulation) for obj in session.new):
            raise IntegrityError("insert", {}, Exception("duplicate name"))
        flush(*args)

    monkeypatch.setattr(session, "flush", clash)
    assert client.post(URL, json=body).status_code == 409


# Phase 5E hardening.


@pytest.mark.parametrize("path", ["formulations", "ingredients", "suppliers", "data-sources"])
@pytest.mark.parametrize(
    "page", ["1000001", "3000000000", "9223372036854775807", "99999999999999999999"]
)
def test_absurd_page_number_is_a_validation_error(client: TestClient, path: str, page: str) -> None:
    r = client.get(f"{API}/{path}?page={page}")
    assert r.status_code == 422, r.text
    assert r.json()["error"]["details"][0]["field"] == "query.page"


def test_last_allowed_page_is_an_empty_page(client: TestClient) -> None:
    r = client.get(f"{URL}?page=1000000&page_size=200")
    assert r.status_code == 200
    assert (r.json()["items"], r.json()["total"]) == ([], 0)


def test_blank_description_is_stored_as_none(client: TestClient, body: dict[str, Any]) -> None:
    body["description"] = "   "
    saved = client.post(URL, json=body)
    assert saved.status_code == 201, saved.text
    assert saved.json()["description"] is None
    body["description"] = " Notes "
    assert client.put(f"{URL}/{saved.json()['id']}", json=body).json()["description"] == "Notes"


def test_name_is_tidied_and_unique_regardless_of_spacing(
    client: TestClient, body: dict[str, Any]
) -> None:
    body["name"] = "Broiler\n\t  starter  test"
    assert client.post(URL, json=body).json()["name"] == "Broiler starter test"
    body["name"] = "BROILER STARTER TEST"
    assert client.post(URL, json=body).status_code == 409


def test_largest_batch_saves_without_a_database_error(
    client: TestClient, body: dict[str, Any]
) -> None:
    body["batch_kg"] = "99999999999.999"
    body["ingredients"] = [{**body["ingredients"][0], "quantity_kg": "99999999999.999"}]
    r = client.post(URL, json=body)
    assert r.status_code == 201, r.text
    assert (r.json()["batch_size_kg"], r.json()["total_cost"]) == (
        99999999999.999,
        "49999999999999.50",
    )
    assert client.get(f"{URL}/{r.json()['id']}").status_code == 200


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"ingredients": "dup"}, "ingredients[1].ingredient_id"),
        ({"ingredients": "unknown"}, "ingredients[0].ingredient_id"),
        ({"ingredients": "bad_supplier"}, "ingredients[0].supplier_id"),
        ({"targets": {"zzz": {"minimum": 1}}}, "targets.zzz"),
        ({"targets": {"cp": {"minimum": 30, "maximum": 20}}}, "targets.cp"),
        ({"targets": {"cp": {}}}, "targets.cp"),
        ({"targets": {"cp": {"minimum": "100.0001"}}}, "targets.cp"),
        ({"batch_kg": 0}, "batch_kg"),
        ({"currency_code": "USD"}, "currency_code"),
        ({"species_code": "nope"}, "species_code"),
    ],
)
def test_bad_save_is_rejected_and_stores_nothing(
    client: TestClient, body: dict[str, Any], change: dict[str, Any], field: str
) -> None:
    first = body["ingredients"][0]
    special = {
        "dup": [first, first],
        "unknown": [{"ingredient_id": 999_999, "quantity_kg": 100}],
        "bad_supplier": [{**first, "supplier_id": 999_999}, body["ingredients"][1]],
    }
    if "ingredients" in change:
        change = {"ingredients": special[change["ingredients"]]}
    r = client.post(URL, json={**body, **change})
    assert r.status_code == 422, r.text
    assert field in {d["field"] for d in r.json()["error"]["details"]}
    assert client.get(URL).json()["total"] == 0


@pytest.mark.parametrize("raw", ["null", "[]", "{oops", ""])
def test_malformed_bodies_are_validation_errors(client: TestClient, raw: str) -> None:
    for url in (URL, f"{API}/calculations/evaluate"):
        r = client.post(url, content=raw, headers={"content-type": "application/json"})
        assert r.status_code == 422, r.text
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"
