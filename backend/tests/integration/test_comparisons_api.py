"""Formulation comparison. All ingredient values, prices and targets are invented test data."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import Currency
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

URL = f"{API}/comparisons"


@pytest.fixture
def mats(client: TestClient) -> dict[str, int]:
    source = make_source(client)["id"]
    supplier = make_supplier(client)["id"]
    out: dict[str, int] = {}
    for name, cp, price in [("Test maize", 9, 500), ("Test soya", 46, 1200)]:
        ing = make_ingredient(client, name)["id"]
        assert add_value(client, ing, "cp", cp, source).status_code == 201
        r = client.post(
            f"{API}/ingredients/{ing}/prices",
            json={"supplier_id": supplier, "price_per_kg": price, "effective_from": "2026-01-01"},
        )
        assert r.status_code == 201, r.text
        out[name] = ing
    return out


def save(
    client: TestClient, mats: dict[str, int], name: str, maize: float, soya: float, **extra: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "ingredients": [
            {"ingredient_id": mats["Test maize"], "quantity_kg": maize},
            {"ingredient_id": mats["Test soya"], "quantity_kg": soya},
        ],
        "batch_kg": maize + soya,
        "targets": {"cp": {"minimum": 20}},
        "price_date": "2026-06-01",
    }
    body.update(extra)
    r = client.post(f"{API}/formulations", json=body)
    assert r.status_code == 201, r.text
    saved: dict[str, Any] = r.json()
    return saved


def compare(client: TestClient, *ids: int) -> dict[str, Any]:
    r = client.post(URL, json={"formulation_ids": list(ids)})
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def test_ranks_by_cost_per_kg_across_batch_sizes(client: TestClient, mats: dict[str, int]) -> None:
    a = save(client, mats, "Mix A", 70, 30)  # 710/kg, cp 20.1
    b = save(client, mats, "Mix B", 60, 40)  # 780/kg, cp 23.8
    c = save(client, mats, "Mix C", 140, 60)  # 200 kg batch, 710/kg
    body = compare(client, b["id"], a["id"], c["id"])
    rows = body["formulations"]
    assert [r["name"] for r in rows] == ["Mix A", "Mix C", "Mix B"]
    assert [r["rank"] for r in rows] == [1, 1, 3]
    assert body["cheapest_formulation_id"] == a["id"]
    assert rows[0]["cost_per_kg"] == "710.00" and rows[0]["cost_per_50kg"] == "35500.00"
    assert rows[0]["cost_per_100kg"] == "71000.00"
    assert rows[2]["difference_per_kg"] == "70.00" and rows[2]["difference_pct"] == 9.9
    assert any("batch sizes differ" in n for n in body["notes"])
    maize = next(i for i in body["ingredients"] if i["name"] == "Test maize")
    assert [e["inclusion_pct"] for e in maize["entries"]] == [70, 70, 60]
    cp = next(n for n in body["nutrients"] if n["nutrient_code"] == "cp")
    assert [e["value"] for e in cp["entries"]] == [20.1, 20.1, 23.8]
    assert {e["status"] for e in cp["entries"]} == {"meets"}
    assert "not mean a feed is nutritionally complete" in body["notice"]


def test_a_failing_formulation_is_listed_but_never_cheapest(
    client: TestClient, mats: dict[str, int]
) -> None:
    ok = save(client, mats, "Meets", 70, 30)
    cheap = save(client, mats, "Fails cheaply", 90, 10)  # cp 12.7, 570/kg
    unchecked = save(client, mats, "No targets", 60, 40, targets={})
    assert cheap["adequacy_status"] == "fails" and unchecked["adequacy_status"] == "not_assessed"
    body = compare(client, cheap["id"], ok["id"], unchecked["id"])
    by_name = {r["name"]: r for r in body["formulations"]}
    assert (
        body["formulations"][0]["name"] == "Meets" and body["cheapest_formulation_id"] == ok["id"]
    )
    assert by_name["Fails cheaply"]["rank"] is None
    assert by_name["Fails cheaply"]["issues"][0]["code"] == "not_meeting_constraints"
    assert by_name["Fails cheaply"]["cost_per_kg"] == "570.00"
    assert by_name["No targets"]["issues"][0]["code"] == "not_assessed"
    soya = next(i for i in body["ingredients"] if i["name"] == "Test soya")
    assert [e["inclusion_pct"] for e in soya["entries"]] == [30, 10, 40]


def test_a_formulation_missing_a_price_has_no_cost(
    client: TestClient, mats: dict[str, int]
) -> None:
    ok = save(client, mats, "Priced", 70, 30)
    unpriced = make_ingredient(client, "Test unpriced")["id"]
    add_value(client, unpriced, "cp", 30, make_source(client)["id"])
    other = save(
        client,
        mats,
        "Has gap",
        70,
        30,
        ingredients=[
            {"ingredient_id": mats["Test maize"], "quantity_kg": 70},
            {"ingredient_id": unpriced, "quantity_kg": 30},
        ],
    )
    assert other["cost_per_kg"] is None
    body = compare(client, ok["id"], other["id"])
    gap = next(r for r in body["formulations"] if r["name"] == "Has gap")
    assert gap["rank"] is None and gap["cost_per_kg"] is None and gap["cost_per_100kg"] is None
    assert "no_cost" in [i["code"] for i in gap["issues"]]


def test_different_currencies_are_not_ranked(
    client: TestClient, session: Session, mats: dict[str, int]
) -> None:
    session.add(Currency(code="USD", name="US dollar", symbol="$", minor_units=2))
    session.flush()
    supplier = make_supplier(client, "Dollar supplier")["id"]
    for ing in mats.values():
        r = client.post(
            f"{API}/ingredients/{ing}/prices",
            json={
                "supplier_id": supplier,
                "price_per_kg": 1,
                "currency_code": "USD",
                "effective_from": "2026-01-01",
            },
        )
        assert r.status_code == 201, r.text
    mwk = save(client, mats, "In kwacha", 70, 30)
    usd = save(client, mats, "In dollars", 70, 30, currency_code="USD")
    body = compare(client, mwk["id"], usd["id"])
    assert all(r["rank"] is None for r in body["formulations"])
    assert body["cheapest_formulation_id"] is None
    assert any("different currencies" in n for n in body["notes"])


def test_notes_flag_different_transport_basis(client: TestClient, mats: dict[str, int]) -> None:
    a = save(client, mats, "No transport", 70, 30, include_transport=False)
    b = save(client, mats, "With transport", 70, 30, include_transport=True)
    body = compare(client, a["id"], b["id"])
    assert any("transport" in n for n in body["notes"])


def test_validation(client: TestClient, mats: dict[str, int]) -> None:
    a = save(client, mats, "Mix A", 70, 30)["id"]
    b = save(client, mats, "Mix B", 60, 40)["id"]
    for ids in ([a], [a, a], list(range(1, 8)), [a, 0], [a, 99_999_999_999]):
        assert client.post(URL, json={"formulation_ids": ids}).status_code == 422, ids
    assert client.post(URL, json={}).status_code == 422
    assert client.post(URL, json={"formulation_ids": [a, b], "x": 1}).status_code == 422
    r = client.post(URL, json={"formulation_ids": [a, 999_999]})
    assert r.status_code == 404
