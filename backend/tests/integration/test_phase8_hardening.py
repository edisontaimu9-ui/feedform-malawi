"""Phase 8G hardening: awkward inputs on the Phase 8 endpoints and on the id parameters of the
older ones. All data is invented."""

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.factories import API
from tests.integration.test_sensitivity_api import URL, _ingredient


@pytest.fixture
def ids(client: TestClient) -> dict[str, int]:
    return {
        "maize": _ingredient(client, "Test maize", 9, 500, 50),
        "soya": _ingredient(client, "Test soya", 46, 1200, 100),
        "bare": _ingredient(client, "Test unpriced", 30, None),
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


def _paths() -> list[tuple[str, str, dict[str, Any]]]:
    spec = app.openapi()
    return [(m, p, op) for p, ops in spec["paths"].items() for m, op in ops.items()]


def test_an_oversized_id_is_never_a_server_error(client: TestClient) -> None:
    """Before 8G most id path parameters were plain integers, so 2**31 reached the database
    and came back as a 500. Every route with an id in its path must answer 4xx instead."""
    checked = 0
    for method, path, op in _paths():
        if "{" not in path:
            continue
        url = path
        for name in re.findall(r"\{(\w+)\}", path):
            kind: dict[str, Any] = next(
                (x["schema"] for x in op.get("parameters", []) if x["name"] == name), {}
            )
            url = url.replace(
                "{" + name + "}", "abc" if kind.get("type") == "string" else str(2**31)
            )
        kwargs: dict[str, Any] = {"json": {}} if method in ("post", "patch", "put") else {}
        response = getattr(client, method)(url, **kwargs)
        assert response.status_code < 500, f"{method.upper()} {path}: {response.status_code}"
        checked += 1
    assert checked >= 30


def test_an_oversized_category_filter_is_422(client: TestClient) -> None:
    assert client.get(f"{API}/ingredients", params={"category_id": 2**40}).status_code == 422


@pytest.mark.parametrize("flag", [True, False])
def test_true_and_false_are_not_percentages(
    client: TestClient, ids: dict[str, int], base: dict[str, Any], flag: bool
) -> None:
    price = {"name": "S", "price_changes": [{"ingredient_id": ids["soya"], "change_pct": flag}]}
    r = client.post(URL, json={"base": base, "scenarios": [price]})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "scenarios.0.price_changes.0.change_pct"
    transport = {"name": "T", "include_transport": True, "transport_change_pct": flag}
    assert client.post(URL, json={"base": base, "scenarios": [transport]}).status_code == 422


def test_a_price_change_on_an_unpriced_ingredient_is_not_reported_as_made(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    scenario = {
        "name": "Unpriced",
        "added_ingredients": [{"ingredient_id": ids["bare"]}],
        "price_changes": [{"ingredient_id": ids["bare"], "change_pct": 20}],
    }
    r = client.post(URL, json={"base": base, "scenarios": [scenario]})
    assert r.status_code == 200, r.text
    out = r.json()["scenarios"][0]
    assert (
        "Test unpriced has no price, so the price change of +20% was not applied." in out["changes"]
    )
    assert not any("Price of Test unpriced" in c for c in out["changes"])
    assert out["result"]["status"] == "missing_data"
    assert out["comparison"] is None


def test_twenty_extreme_scenarios_all_answer(
    client: TestClient, ids: dict[str, int], base: dict[str, Any]
) -> None:
    scenarios = [
        {
            "name": f"S{n}",
            "price_changes": [
                {"ingredient_id": ids["soya"], "change_pct": 1000 if n % 2 else -99.99},
                {"ingredient_id": ids["maize"], "change_pct": 1e-30},
            ],
            "include_transport": bool(n % 2),
            **({"transport_change_pct": 1000} if n % 2 else {}),
        }
        for n in range(20)
    ]
    r = client.post(URL, json={"base": base, "scenarios": scenarios})
    assert r.status_code == 200, r.text
    assert [s["name"] for s in r.json()["scenarios"]] == [f"S{n}" for n in range(20)]
    assert all(s["result"]["status"] == "optimal" for s in r.json()["scenarios"])
