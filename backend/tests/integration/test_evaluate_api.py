"""POST /calculations/evaluate. All ingredient values and targets are invented test data."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_source

URL = f"{API}/calculations/evaluate"


@pytest.fixture
def mix(client: TestClient) -> list[dict[str, Any]]:
    """70 kg at 9 % CP and 30 kg at 46 % CP gives 20.1 %. Only the maize has calcium."""
    source = make_source(client)["id"]
    maize = make_ingredient(client, "Test maize")["id"]
    soya = make_ingredient(client, "Test soya")["id"]
    for ingredient, code, value in [(maize, "cp", 9), (soya, "cp", 46), (maize, "ca", 0.02)]:
        assert add_value(client, ingredient, code, value, source).status_code == 201
    return [
        {"ingredient_id": maize, "quantity_kg": 70},
        {"ingredient_id": soya, "quantity_kg": 30},
    ]


def _post(client: TestClient, mix: list[dict[str, Any]], **body: Any) -> Any:
    return client.post(URL, json={"ingredients": mix, "batch_kg": 100, **body})


def test_meets_on_inclusive_limits(client: TestClient, mix: list[dict[str, Any]]) -> None:
    r = _post(client, mix, targets={"cp": {"minimum": 20.1, "maximum": "20.1"}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["evaluation"]["status"] == "meets"
    assert body["evaluation"]["batch"] == {
        "batch_kg": 100.0,
        "total_kg": 100.0,
        "difference_kg": 0.0,
        "balanced": True,
    }
    assert body["evaluation"]["checks"] == [
        {
            "nutrient_code": "cp",
            "nutrient_name": body["evaluation"]["checks"][0]["nutrient_name"],
            "unit": "pct",
            "status": "meets",
            "value": 20.1,
            "minimum": 20.1,
            "maximum": 20.1,
            "gap": None,
        }
    ]
    # The full analysis comes with it, and the notice does not claim completeness.
    assert len(body["nutrients"]) == 13
    assert "does not mean" in body["notice"]


def test_deficiency_and_missing_data(client: TestClient, mix: list[dict[str, Any]]) -> None:
    targets = {"ca": {"minimum": 1}, "cp": {"minimum": 22}}
    evaluation = _post(client, mix, targets=targets).json()["evaluation"]
    assert evaluation["status"] == "fails"
    checks = {c["nutrient_code"]: c for c in evaluation["checks"]}
    assert (checks["cp"]["status"], checks["cp"]["gap"]) == ("below_min", 1.9)
    assert (checks["ca"]["status"], checks["ca"]["value"]) == ("missing_data", None)

    only_ca = _post(client, mix, targets={"ca": {"minimum": 1}}).json()["evaluation"]
    assert only_ca["status"] == "incomplete_data"


def test_excess(client: TestClient, mix: list[dict[str, Any]]) -> None:
    check = _post(client, mix, targets={"cp": {"maximum": 20}}).json()["evaluation"]["checks"][0]
    assert (check["status"], check["gap"]) == ("above_max", 0.1)


def test_batch_mismatch(client: TestClient, mix: list[dict[str, Any]]) -> None:
    r = _post(client, mix, batch_kg=120, targets={"cp": {"minimum": 1}})
    evaluation = r.json()["evaluation"]
    assert evaluation["status"] == "batch_mismatch"
    assert (evaluation["batch"]["difference_kg"], evaluation["batch"]["balanced"]) == (-20.0, False)


def test_without_targets_is_not_assessed(client: TestClient, mix: list[dict[str, Any]]) -> None:
    evaluation = _post(client, mix).json()["evaluation"]
    assert (evaluation["status"], evaluation["checks"]) == ("not_assessed", [])


def test_target_nutrient_is_added_to_the_requested_ones(
    client: TestClient, mix: list[dict[str, Any]]
) -> None:
    body = _post(client, mix, nutrient_codes=["ca"], targets={"cp": {"minimum": 1}}).json()
    assert sorted(n["code"] for n in body["nutrients"]) == ["ca", "cp"]
    assert body["evaluation"]["status"] == "meets"


@pytest.mark.parametrize(
    ("targets", "field"),
    [
        ({"nope": {"minimum": 1}}, "targets.nope"),
        ({"cp": {"minimum": 101}}, "targets.cp"),
        ({"cp": {}}, "targets.cp"),
        ({"cp": {"minimum": 5, "maximum": 4}}, "targets.cp"),
    ],
)
def test_invalid_targets(
    client: TestClient, mix: list[dict[str, Any]], targets: dict[str, Any], field: str
) -> None:
    r = _post(client, mix, targets=targets)
    assert r.status_code == 422, r.text
    error = r.json()["error"]
    assert error["code"] == "DOMAIN_RULE_VIOLATION"
    assert [d["field"] for d in error["details"]] == [field]


def test_zero_batch_size(client: TestClient, mix: list[dict[str, Any]]) -> None:
    r = _post(client, mix, batch_kg=0)
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "batch_kg"


@pytest.mark.parametrize(
    "body",
    [
        {"targets": {"cp": {"minimum": -1}}},
        {"targets": {"c\u0000p": {"minimum": 1}}},
        {"targets": {"cp": {"target": 1}}},
        {"batch_kg": None},
    ],
)
def test_malformed_bodies(
    client: TestClient, mix: list[dict[str, Any]], body: dict[str, Any]
) -> None:
    r = _post(client, mix, **body)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
