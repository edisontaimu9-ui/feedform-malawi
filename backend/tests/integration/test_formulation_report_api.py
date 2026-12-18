"""Formulation report content (Phase 9A). All names, values and prices are invented test data."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.models import Formulation, IngredientNutrientValue, NutritionalSpecification
from app.services import report_service
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

FORMULATIONS = f"{API}/formulations"


def price(client: TestClient, ingredient: int, supplier: int, per_kg: int) -> None:
    r = client.post(
        f"{API}/ingredients/{ingredient}/prices",
        json={
            "supplier_id": supplier,
            "price_per_kg": per_kg,
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        },
    )
    assert r.status_code == 201, r.text


@pytest.fixture
def source(client: TestClient) -> int:
    return int(make_source(client, title="Test reference (invented)")["id"])


@pytest.fixture
def body(client: TestClient, source: int) -> dict[str, Any]:
    """Maize (CP 9, 500/kg) 70 kg and soya (CP 46, 1200/kg) 30 kg: CP 20.1 %, 710/kg."""
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, per_kg, quantity in [("Test maize", 9, 500, 70), ("Test soya", 46, 1200, 30)]:
        ingredient = make_ingredient(client, name)["id"]
        assert add_value(client, ingredient, "cp", cp, source).status_code == 201
        price(client, ingredient, supplier, per_kg)
        lines.append({"ingredient_id": ingredient, "quantity_kg": quantity})
    return {
        "name": "Test mix",
        "description": "Invented mix",
        "ingredients": lines,
        "batch_kg": 100,
        "targets": {"cp": {"minimum": 20}},
    }


def save(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post(FORMULATIONS, json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


def report(client: TestClient, formulation_id: int) -> dict[str, Any]:
    r = client.get(f"{FORMULATIONS}/{formulation_id}/report")
    assert r.status_code == 200, r.text
    return dict(r.json())


def make_spec(client: TestClient, source: int, **overrides: Any) -> dict[str, Any]:
    spec = {
        "name": "Test starter",
        "version": "3",
        "feeding_stage_code": "starter",
        "breed_or_strain": "Test breed",
        "data_source_id": source,
        "requirements": {"cp": {"minimum": 20}},
    }
    spec.update(overrides)
    r = client.post(f"{API}/specifications", json=spec)
    assert r.status_code == 201, r.text
    return dict(r.json())


# ---- content ----


def test_report_restates_the_saved_record(client: TestClient, body: dict[str, Any]) -> None:
    saved = save(client, body)
    doc = report(client, saved["id"])

    assert (doc["formulation_id"], doc["name"], doc["description"]) == (
        saved["id"],
        "Test mix",
        "Invented mix",
    )
    assert (doc["method"], doc["batch_size_kg"], doc["currency"]) == ("manual", 100, "MWK")
    assert doc["price_date"] == saved["price_date"]
    assert doc["saved_at"] == saved["updated_at"]
    assert doc["feeding_stage"] is None and doc["specification"] is None

    assert doc["ingredients"] == [
        {
            "ingredient_id": i["ingredient_id"],
            "name": i["name"],
            "quantity_kg": i["quantity_kg"],
            "inclusion_pct": i["inclusion_pct"],
            "price_per_kg": i["price_per_kg"],
            "supplier_name": "Test supplier",
        }
        for i in saved["ingredients"]
    ]
    assert [(i["name"], i["quantity_kg"], i["inclusion_pct"]) for i in doc["ingredients"]] == [
        ("Test maize", 70, 70),
        ("Test soya", 30, 30),
    ]
    assert [i["price_per_kg"] for i in doc["ingredients"]] == ["500.0000", "1200.0000"]


def test_nutrients_carry_the_saved_values_limits_and_labels(
    client: TestClient, body: dict[str, Any]
) -> None:
    saved = save(client, body)
    nutrients = {n["nutrient_code"]: n for n in report(client, saved["id"])["nutrients"]}
    assert len(nutrients) == 13
    for stored in saved["nutrients"]:
        shown = nutrients[stored["nutrient_code"]]
        for key in ("nutrient_name", "unit", "value", "minimum", "maximum", "status"):
            assert shown[key] == stored[key]
        assert shown["missing_ingredients"] == stored["missing_ingredients"]
        assert shown["lowest_verification"] == stored["lowest_verification"]
    cp = nutrients["cp"]
    # 0.7 x 9 + 0.3 x 46 = 20.1
    assert (cp["value"], cp["minimum"], cp["status_label"]) == (20.1, 20, "Meets requirement")
    assert (cp["unit"], cp["unit_label"]) == ("pct", "%")
    assert cp["lowest_verification_label"] is not None
    ca = nutrients["ca"]
    assert (ca["value"], ca["status_label"]) == (None, "Missing nutritional data")
    assert ca["lowest_verification_label"] is None
    assert nutrients["fat"]["status_label"] == "Missing nutritional data"


def test_cost_lines(client: TestClient, body: dict[str, Any]) -> None:
    saved = save(client, body)
    cost = report(client, saved["id"])["cost"]
    # 0.7 x 500 + 0.3 x 1200 = 710 per kg; 100 kg batch = 71 000.
    assert cost == {
        "status": "complete",
        "currency": "MWK",
        "total": "71000.00",
        "per_kg": "710.00",
        "per_50kg": "35500.00",
        "per_100kg": "71000.00",
        "missing_price_ingredients": [],
    }


def test_adequacy_meets_is_not_called_complete(client: TestClient, body: dict[str, Any]) -> None:
    saved = save(client, body)
    adequacy = report(client, saved["id"])["adequacy"]
    assert (adequacy["status"], adequacy["label"]) == ("meets", "Meets its constraints")
    assert adequacy["statement"].startswith("Meets the 1 nutritional limit(s)")
    assert "not mean the feed is nutritionally complete or safe to feed" in adequacy["statement"]
    assert (adequacy["not_met"], adequacy["data_missing"]) == ([], [])


def test_adequacy_fails_names_the_figures(client: TestClient, body: dict[str, Any]) -> None:
    body["targets"] = {"cp": {"minimum": 30}}
    saved = save(client, body)
    assert saved["adequacy_status"] == "fails"
    adequacy = report(client, saved["id"])["adequacy"]
    assert adequacy["label"] == "Does not meet its constraints"
    assert adequacy["not_met"] == ["Crude protein: 20.1 % is below the minimum of 30 %"]


def test_adequacy_incomplete_data(client: TestClient, body: dict[str, Any]) -> None:
    body["targets"] = {"cp": {"minimum": 20}, "ca": {"minimum": 0.9}}
    saved = save(client, body)
    assert saved["adequacy_status"] == "incomplete_data"
    adequacy = report(client, saved["id"])["adequacy"]
    assert adequacy["data_missing"] == ["Calcium"]
    assert adequacy["not_met"] == []


def test_adequacy_not_assessed(client: TestClient, body: dict[str, Any]) -> None:
    del body["targets"]
    saved = save(client, body)
    assert saved["adequacy_status"] == "not_assessed"
    adequacy = report(client, saved["id"])["adequacy"]
    assert adequacy["label"] == "Not assessed"
    assert "nothing can be said" in adequacy["statement"]


def test_report_is_a_snapshot_of_prices_and_values(
    client: TestClient, body: dict[str, Any]
) -> None:
    saved = save(client, body)
    first = report(client, saved["id"])
    first_ingredient = body["ingredients"][0]["ingredient_id"]
    prices = client.get(f"{API}/ingredients/{first_ingredient}/prices").json()
    client.patch(f"{API}/prices/{prices[0]['id']}", json={"price_per_kg": 900})
    again = report(client, saved["id"])
    assert again["cost"] == first["cost"]
    assert again["ingredients"] == first["ingredients"]
    assert again["nutrients"] == first["nutrients"]


def test_building_a_report_changes_nothing(
    client: TestClient, session: Session, body: dict[str, Any]
) -> None:
    saved = save(client, body)
    before = session.get(Formulation, saved["id"]).updated_at  # type: ignore[union-attr]
    report(client, saved["id"])
    report(client, saved["id"])
    session.expire_all()
    assert session.get(Formulation, saved["id"]).updated_at == before  # type: ignore[union-attr]
    assert client.get(f"{FORMULATIONS}/{saved['id']}").json() == saved


def test_generated_on_is_the_day_the_report_was_built(
    client: TestClient, session: Session, body: dict[str, Any]
) -> None:
    saved = save(client, body)
    fixed = report_service.build_report(session, saved["id"], today=date(2026, 12, 18))
    assert fixed.generated_on == date(2026, 12, 18)
    today = datetime.now(UTC).date()
    assert report(client, saved["id"])["generated_on"] in {
        today.isoformat(),
        (today + timedelta(days=1)).isoformat(),
    }


def test_notice_is_present(client: TestClient, body: dict[str, Any]) -> None:
    saved = save(client, body)
    notice = report(client, saved["id"])["notice"]
    assert "not automatically safe or suitable for commercial feeding" in notice
    assert "professional review" in notice


# ---- cost gaps ----


def test_a_missing_price_makes_the_cost_incomplete(
    client: TestClient, source: int, body: dict[str, Any]
) -> None:
    unpriced = make_ingredient(client, "Test unpriced")["id"]
    add_value(client, unpriced, "cp", 30, source)
    body["ingredients"] = [
        {"ingredient_id": body["ingredients"][0]["ingredient_id"], "quantity_kg": 90},
        {"ingredient_id": unpriced, "quantity_kg": 10},
    ]
    saved = save(client, body)
    assert saved["cost_per_kg"] is None
    doc = report(client, saved["id"])
    assert doc["cost"] == {
        "status": "incomplete",
        "currency": "MWK",
        "total": None,
        "per_kg": None,
        "per_50kg": None,
        "per_100kg": None,
        "missing_price_ingredients": ["Test unpriced"],
    }
    assert "The cost is incomplete: no price was recorded for Test unpriced." in doc["notes"]


# ---- specification ----


def test_specification_details(client: TestClient, source: int, body: dict[str, Any]) -> None:
    published = make_source(
        client,
        source_type="published_reference",
        title="Test handbook (invented)",
        publisher="Test press",
        publication_year=2020,
        edition="2nd",
    )["id"]
    spec = make_spec(client, published, publication_year=2020)
    client.patch(f"{API}/specifications/{spec['id']}", json={"status": "approved"})
    body["specification_id"] = spec["id"]
    del body["targets"]
    saved = save(client, body)
    doc = report(client, saved["id"])
    assert doc["feeding_stage"] == "Starter"
    assert doc["specification"] == {
        "id": spec["id"],
        "name": "Test starter",
        "version": "3",
        "saved_as": "Test starter (version 3)",
        "status": "approved",
        "feeding_stage": "Starter",
        "breed_or_strain": "Test breed",
        "source_title": "Test handbook (invented)",
        "source_type": "published_reference",
        "source_type_label": "Published reference",
        "publisher": "Test press",
        "publication_year": 2020,
        "edition": "2nd",
        "digestible_basis": None,
        "is_user_edited": False,
        "changed_since_saved": False,
    }
    cp = next(n for n in doc["nutrients"] if n["nutrient_code"] == "cp")
    assert (cp["minimum"], cp["status"]) == (20, "meets")
    assert doc["notes"] == [n for n in doc["notes"] if "specification" not in n]


def test_a_draft_specification_is_noted(
    client: TestClient, source: int, body: dict[str, Any]
) -> None:
    spec = make_spec(client, source)
    body["specification_id"] = spec["id"]
    doc = report(client, save(client, body)["id"])
    assert doc["specification"]["status"] == "draft"
    assert "The specification used is a draft, not an approved one." in doc["notes"]


def test_a_specification_changed_after_saving_is_flagged(
    client: TestClient, session: Session, source: int, body: dict[str, Any]
) -> None:
    spec = make_spec(client, source)
    body["specification_id"] = spec["id"]
    saved = save(client, body)
    # Tests share one transaction, so the "later edit" is dated explicitly.
    later = datetime.now(UTC) + timedelta(minutes=5)
    session.execute(
        update(NutritionalSpecification)
        .where(NutritionalSpecification.id == spec["id"])
        .values(updated_at=later)
    )
    session.expire_all()
    doc = report(client, saved["id"])
    assert doc["specification"]["changed_since_saved"] is True
    assert any(
        "specification was changed after this formulation was saved" in n for n in doc["notes"]
    )
    # The limits shown are the saved ones.
    cp = next(n for n in doc["nutrients"] if n["nutrient_code"] == "cp")
    assert cp["minimum"] == 20


def test_an_edited_approved_specification_is_noted(
    client: TestClient, source: int, body: dict[str, Any]
) -> None:
    spec = make_spec(client, source)
    client.patch(f"{API}/specifications/{spec['id']}", json={"status": "approved"})
    client.put(f"{API}/specifications/{spec['id']}/requirements/ca", json={"minimum": 0.5})
    body["specification_id"] = spec["id"]
    doc = report(client, save(client, body)["id"])
    assert doc["specification"]["is_user_edited"] is True
    assert "The specification used was edited after it was approved." in doc["notes"]


def test_no_specification_is_noted(client: TestClient, body: dict[str, Any]) -> None:
    doc = report(client, save(client, body)["id"])
    assert "This formulation is not linked to a nutritional specification." in doc["notes"]


# ---- data sources ----


def test_sources_are_listed_once_and_linked_to_values(
    client: TestClient, source: int, body: dict[str, Any]
) -> None:
    saved = save(client, body)
    doc = report(client, saved["id"])
    assert doc["data_sources"] == [
        {
            "id": source,
            "source_type": "user_estimate",
            "source_type_label": "User estimate",
            "title": "Test reference (invented)",
            "publisher": None,
            "publication_year": None,
            "edition": None,
            "url": None,
            "lab_name": None,
            "sample_reference": None,
        }
    ]
    assert [i["name"] for i in doc["ingredient_sources"]] == ["Test maize", "Test soya"]
    maize, soya = doc["ingredient_sources"]
    for entry, expected in ((maize, 9), (soya, 46)):
        assert len(entry["values"]) == 1
        value = entry["values"][0]
        assert (value["nutrient_code"], value["value"], value["source_id"]) == (
            "cp",
            expected,
            source,
        )
        assert value["unit_label"] == "%"
        assert value["verification_label"] == value["verification_status"].capitalize()
        assert value["changed_since_saved"] is False
    assert not any("changed after this formulation" in n for n in doc["notes"])


def test_each_value_shows_its_own_source_and_verification(
    client: TestClient, source: int, body: dict[str, Any]
) -> None:
    lab = make_source(
        client,
        source_type="laboratory",
        title="Test lab report (invented)",
        lab_name="Test lab",
        sample_reference="S-1",
    )["id"]
    maize = body["ingredients"][0]["ingredient_id"]
    r = add_value(
        client, maize, "fat", 4, lab, verification_status="verified", analysis_date="2026-01-01"
    )
    assert r.status_code == 201, r.text
    doc = report(client, save(client, body)["id"])
    assert [s["id"] for s in doc["data_sources"]] == sorted([source, lab])
    lab_source = next(s for s in doc["data_sources"] if s["id"] == lab)
    assert (lab_source["lab_name"], lab_source["sample_reference"]) == ("Test lab", "S-1")
    values = {v["nutrient_code"]: v for v in doc["ingredient_sources"][0]["values"]}
    assert (values["fat"]["source_id"], values["fat"]["verification_label"]) == (lab, "Verified")
    assert values["cp"]["source_id"] == source


def test_values_changed_after_saving_are_flagged(
    client: TestClient, session: Session, body: dict[str, Any]
) -> None:
    saved = save(client, body)
    soya = body["ingredients"][1]["ingredient_id"]
    later = datetime.now(UTC) + timedelta(minutes=5)
    session.execute(
        update(IngredientNutrientValue)
        .where(IngredientNutrientValue.ingredient_id == soya)
        .values(updated_at=later)
    )
    session.expire_all()
    doc = report(client, saved["id"])
    maize, soya_sources = doc["ingredient_sources"]
    assert [v["changed_since_saved"] for v in maize["values"]] == [False]
    assert [v["changed_since_saved"] for v in soya_sources["values"]] == [True]
    assert any("values or their sources were changed after" in n for n in doc["notes"])
    # The nutrient figures themselves are still the saved ones.
    cp = next(n for n in doc["nutrients"] if n["nutrient_code"] == "cp")
    assert cp["value"] == 20.1


def test_an_ingredient_without_values_is_listed_and_noted(
    client: TestClient, body: dict[str, Any]
) -> None:
    bare = make_ingredient(client, "Test bare")["id"]
    supplier = client.get(f"{API}/suppliers").json()["items"][0]["id"]
    price(client, bare, supplier, 100)
    body["ingredients"][1] = {"ingredient_id": bare, "quantity_kg": 30}
    saved = save(client, body)
    doc = report(client, saved["id"])
    bare_entry = next(i for i in doc["ingredient_sources"] if i["name"] == "Test bare")
    assert bare_entry["values"] == []
    assert "No sourced nutrient values are recorded for: Test bare." in doc["notes"]


def test_estimated_values_are_noted(client: TestClient, body: dict[str, Any]) -> None:
    saved = save(client, body)
    weakest = {n["lowest_verification"] for n in saved["nutrients"]} - {None}
    doc = report(client, saved["id"])
    notes = " ".join(doc["notes"])
    if "estimated" in weakest:
        assert "rest on estimated values" in notes
    elif "unverified" in weakest:
        assert "rest on unverified values" in notes
    else:
        assert "rest on" not in notes


# ---- errors ----


def test_unknown_formulation_is_404(client: TestClient) -> None:
    r = client.get(f"{FORMULATIONS}/999999/report")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize("bad", ["0", "-1", "abc", "2147483648", "99999999999999999999"])
def test_bad_ids_are_422(client: TestClient, bad: str) -> None:
    assert client.get(f"{FORMULATIONS}/{bad}/report").status_code == 422


def test_other_methods_are_refused(client: TestClient, body: dict[str, Any]) -> None:
    saved = save(client, body)
    url = f"{FORMULATIONS}/{saved['id']}/report"
    assert client.post(url).status_code == 405
    assert client.delete(url).status_code == 405
