"""POST /api/v1/calculations/pearson-square. All data below is invented test data."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_source

URL = f"{API}/calculations/pearson-square"


def _stored(client: TestClient, source_id: int, name: str, cp: float | None) -> int:
    ing = make_ingredient(client, name)
    if cp is not None:
        assert add_value(client, ing["id"], "cp", cp, source_id).status_code == 201
    return int(ing["id"])


def _post(client: TestClient, a: dict[str, Any], b: dict[str, Any], **extra: Any) -> Any:
    return client.post(URL, json={"a": a, "b": b, "target": 18, "batch_kg": 100, **extra})


def test_stored_ingredients(client: TestClient) -> None:
    """9 % and 45 % to 18 %: 75 kg and 25 kg."""
    source = make_source(client)["id"]
    maize = _stored(client, source, "Test maize", 9)
    soya = _stored(client, source, "Test soya", 45)
    r = _post(client, {"ingredient_id": maize}, {"ingredient_id": soya})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["nutrient_code"], body["total_parts"]) == ("cp", 36)
    assert (body["a"]["quantity_kg"], body["b"]["quantity_kg"]) == (75, 25)
    assert body["a"]["source"] == "stored" and body["a"]["verification"] is not None


def test_typed_values(client: TestClient) -> None:
    r = _post(client, {"value": 9, "name": "Bran"}, {"value": "45"})
    assert r.status_code == 200, r.text
    a, b = r.json()["a"], r.json()["b"]
    assert (a["name"], a["inclusion_pct"], a["verification"]) == ("Bran", 75, None)
    assert (b["name"], b["source"]) == ("Ingredient B", "entered")


def test_missing_and_unknown_ingredients_are_reported_together(client: TestClient) -> None:
    empty = _stored(client, make_source(client)["id"], "Test empty", None)
    r = _post(client, {"ingredient_id": empty}, {"ingredient_id": 999999})
    assert r.status_code == 422
    issues = [d["issue"] for d in r.json()["error"]["details"]]
    assert "no selected value" in issues[0] and issues[1] == "Ingredient not found"


def test_inactive_and_repeated_ingredient(client: TestClient) -> None:
    ing = _stored(client, make_source(client)["id"], "Test old", 9)
    same = _post(client, {"ingredient_id": ing}, {"ingredient_id": ing})
    assert same.status_code == 422 and "two different" in same.text
    assert client.post(f"{API}/ingredients/{ing}/deactivate").status_code == 200
    r = _post(client, {"ingredient_id": ing}, {"value": 45})
    assert r.status_code == 422 and "inactive" in r.text


@pytest.mark.parametrize(
    ("a", "extra"),
    [
        ({"value": 9}, {"target": 50}),
        ({"value": 101}, {}),
        ({"value": 9}, {"batch_kg": 0}),
        ({"value": 9}, {"nutrient_code": "nope"}),
        ({"value": 9}, {"species_code": "nope"}),
        ({"value": 9}, {"nutrient_code": "cp\x00"}),
        ({"value": -1}, {}),
        ({"value": "NaN"}, {}),
        ({"ingredient_id": 2**63}, {}),
        ({}, {}),
        ({"value": 9, "ingredient_id": 1}, {}),
        ({"ingredient_id": 1, "name": "x"}, {}),
    ],
)
def test_rejected_requests(client: TestClient, a: dict[str, Any], extra: dict[str, Any]) -> None:
    r = _post(client, a, {"value": 45}, **extra)
    assert r.status_code == 422, r.text
