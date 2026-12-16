"""Small helpers that create records through the public API."""

from typing import Any

from fastapi.testclient import TestClient

API = "/api/v1"

# Core nutrient codes with a value that is valid for the unit (test data only).
CORE_TEST_VALUES = {
    "me_poultry": 3000,
    "cp": 20,
    "ca": 1,
    "p_total": 0.5,
    "p_avail": 0.3,
    "lys_total": 1,
    "met_total": 0.4,
    "metcys_total": 0.7,
    "thr_total": 0.7,
    "trp_total": 0.2,
    "fibre_crude": 3,
    "fat": 2,
    "moisture": 11,
}


def category_id(client: TestClient, code: str = "energy_source") -> int:
    cats = client.get(f"{API}/ingredient-categories").json()
    return next(c["id"] for c in cats if c["code"] == code)


def make_source(client: TestClient, **overrides: Any) -> dict[str, Any]:
    body = {"source_type": "user_estimate", "title": "Test source (not real data)"}
    body.update(overrides)
    r = client.post(f"{API}/data-sources", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def make_ingredient(
    client: TestClient, name: str = "Test grain", **overrides: Any
) -> dict[str, Any]:
    body = {"name": name, "category_id": category_id(client)}
    body.update(overrides)
    r = client.post(f"{API}/ingredients", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def add_value(
    client: TestClient,
    ingredient_id: int,
    nutrient: str,
    value: float,
    source_id: int,
    **extra: Any,
) -> Any:
    return client.post(
        f"{API}/ingredients/{ingredient_id}/nutrient-values",
        json={"nutrient_code": nutrient, "value": value, "data_source_id": source_id, **extra},
    )


def make_supplier(
    client: TestClient, name: str = "Test supplier", **overrides: Any
) -> dict[str, Any]:
    r = client.post(f"{API}/suppliers", json={"name": name, **overrides})
    assert r.status_code == 201, r.text
    return r.json()
