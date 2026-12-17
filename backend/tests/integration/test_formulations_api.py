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
