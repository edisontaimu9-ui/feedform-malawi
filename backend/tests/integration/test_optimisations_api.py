"""Optimisation runs. All ingredient values, prices and targets are invented test data."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

URL = f"{API}/optimisations"


@pytest.fixture
def body(client: TestClient) -> dict[str, Any]:
    source = make_source(client)["id"]
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, price in [("Test maize", 9, 500), ("Test soya", 46, 1200)]:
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
        lines.append({"ingredient_id": ingredient})
    return {"ingredients": lines, "batch_kg": 100, "targets": {"cp": {"minimum": 20}}}


def _run(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(URL, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_optimal_run_is_recorded_and_can_be_saved_once(
    client: TestClient, body: dict[str, Any]
) -> None:
    run = _run(client, body)
    assert run["status"] == "optimal"
    quantities = [float(i["quantity_kg"]) for i in run["result"]["ingredients"]]
    assert sum(quantities) == pytest.approx(100)
    assert float(run["result"]["nutrients"]["cp"]) >= 20
    assert "No maximum inclusion" in run["warnings"][0]
    assert client.get(f"{URL}/{run['id']}").json() == run
    assert client.get(URL).json()["total"] == 1

    r = client.post(f"{URL}/{run['id']}/save", json={"name": "Cheapest"})
    assert r.status_code == 201, r.text
    saved = r.json()
    assert (saved["method"], saved["adequacy_status"]) == ("optimised", "meets")
    assert float(saved["total_cost"]) == pytest.approx(float(run["result"]["total_cost"]), abs=0.01)
    assert client.get(f"{URL}/{run['id']}").json()["formulation_id"] == saved["id"]
    assert client.post(f"{URL}/{run['id']}/save", json={"name": "Again"}).status_code == 409


def test_infeasible_run_is_diagnosed_and_cannot_be_saved(
    client: TestClient, body: dict[str, Any]
) -> None:
    run = _run(client, body | {"targets": {"cp": {"minimum": 60}}})
    assert run["status"] == "infeasible"
    assert run["result"]["ingredients"] == []
    assert run["result"]["diagnosis"] is not None
    assert client.get(f"{URL}/{run['id']}").json() == run
    assert client.post(f"{URL}/{run['id']}/save", json={"name": "No"}).status_code == 422


def test_missing_value_is_reported_not_zeroed(client: TestClient, body: dict[str, Any]) -> None:
    run = _run(client, body | {"targets": {"ca": {"minimum": 1}}})
    assert run["status"] == "missing_data"
    assert {m["item"] for m in run["result"]["missing"]} == {"ca"}


def test_save_is_refused_after_a_price_change(client: TestClient, body: dict[str, Any]) -> None:
    run = _run(client, body)
    ingredient = body["ingredients"][0]["ingredient_id"]
    price = client.get(f"{API}/ingredients/{ingredient}/prices").json()[0]["id"]
    assert client.patch(f"{API}/prices/{price}", json={"price_per_kg": 900}).status_code == 200
    assert client.post(f"{URL}/{run['id']}/save", json={"name": "Stale"}).status_code == 409
    assert client.get(f"{API}/formulations").json()["total"] == 0


@pytest.mark.parametrize(
    "change",
    [{"targets": {}}, {"targets": {"nope": {"minimum": 1}}}, {"batch_kg": 0}],
)
def test_bad_requests_record_nothing(
    client: TestClient, body: dict[str, Any], change: dict[str, Any]
) -> None:
    assert client.post(URL, json=body | change).status_code == 422
    assert client.get(URL).json()["total"] == 0


def test_unknown_run(client: TestClient) -> None:
    assert client.get(f"{URL}/999").status_code == 404


def test_unavailable_ingredient_is_not_used(client: TestClient, body: dict[str, Any]) -> None:
    ingredient = body["ingredients"][0]["ingredient_id"]
    r = client.patch(f"{API}/ingredients/{ingredient}", json={"availability_status": "unavailable"})
    assert r.status_code == 200, r.text
    run = _run(client, body)
    used = {i["key"]: float(i["quantity_kg"]) for i in run["result"]["ingredients"]}
    assert used[str(ingredient)] == 0
    assert any("unavailable" in w for w in run["warnings"])
