"""Nutritional specifications. Every limit, source and name here is invented test data."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

URL = f"{API}/specifications"
EVAL = f"{API}/calculations/evaluate"


def make_spec(client: TestClient, source: int, **overrides: Any) -> dict[str, Any]:
    body = {
        "name": "Test starter",
        "feeding_stage_code": "starter",
        "data_source_id": source,
        "requirements": {"cp": {"minimum": 20}, "ca": {"minimum": 0.9, "maximum": 1.1}},
    }
    body.update(overrides)
    r = client.post(URL, json=body)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def source(client: TestClient) -> int:
    return int(make_source(client, title="Test reference (invented)")["id"])


def codes(r: Any) -> set[str]:
    return {d["field"] for d in r.json()["error"]["details"]}


# ---- create and read ----


def test_nothing_is_seeded_and_stages_are_listed(client: TestClient) -> None:
    assert client.get(URL).json()["total"] == 0
    stages = client.get(f"{API}/feeding-stages").json()
    assert [s["code"] for s in stages] == ["starter", "grower", "finisher"]


def test_create_and_read(client: TestClient, source: int) -> None:
    r = client.post(
        URL,
        json={
            "name": "  Test   starter ",
            "version": "2",
            "feeding_stage_code": "starter",
            "breed_or_strain": "Test strain",
            "data_source_id": source,
            "publication_year": 2022,
            "notes": "Invented",
            "requirements": {
                "ca": {"minimum": 0.9, "maximum": 1.1, "target": 1.0, "notes": "range"},
                "me_poultry": {"minimum": 3000},
                "cp": {"minimum": 20},
            },
        },
    )
    assert r.status_code == 201, r.text
    spec = r.json()
    assert r.headers["Location"] == f"/specifications/{spec['id']}"
    assert (spec["name"], spec["version"], spec["status"]) == ("Test starter", "2", "draft")
    assert (spec["breed_or_strain"], spec["publication_year"]) == ("Test strain", 2022)
    assert spec["feeding_stage"]["code"] == "starter"
    assert spec["source"]["title"] == "Test reference (invented)"
    assert (spec["is_user_edited"], spec["requirement_count"]) == (False, 3)
    # Requirements come back in the application's nutrient order.
    assert [q["nutrient_code"] for q in spec["requirements"]] == ["me_poultry", "cp", "ca"]
    ca = spec["requirements"][2]
    assert (ca["minimum"], ca["target"], ca["maximum"], ca["notes"]) == (0.9, 1.0, 1.1, "range")
    assert client.get(f"{URL}/{spec['id']}").json() == spec


def test_a_nutrient_without_a_requirement_has_none(client: TestClient, source: int) -> None:
    spec = make_spec(client, source, requirements={"cp": {"minimum": 20}})
    assert [q["nutrient_code"] for q in spec["requirements"]] == ["cp"]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"data_source_id": 999_999}, "data_source_id"),
        ({"feeding_stage_code": "layer"}, "feeding_stage_code"),
        ({"requirements": {"zzz": {"minimum": 1}}}, "requirements.zzz"),
        ({"requirements": {"cp": {"minimum": 101}}}, "requirements.cp.minimum"),
        ({"requirements": {"me_poultry": {"maximum": 10001}}}, "requirements.me_poultry.maximum"),
    ],
)
def test_domain_rejections(client: TestClient, source: int, change: dict, field: str) -> None:
    r = client.post(
        URL,
        json={
            "name": "x",
            "feeding_stage_code": "starter",
            "data_source_id": source,
            **change,
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "DOMAIN_RULE_VIOLATION"
    assert field in codes(r)
    assert client.get(URL).json()["total"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"data_source_id": None},
        {"name": ""},
        {"name": "a\x00b"},
        {"name": "x" * 151},
        {"version": ""},
        {"publication_year": 1899},
        {"publication_year": 2101},
        {"extra": 1},
        {"requirements": {"cp": {}}},
        {"requirements": {"cp": {"minimum": -1}}},
        {"requirements": {"cp": {"minimum": 30, "maximum": 20}}},
        {"requirements": {"cp": {"minimum": 30, "target": 20}}},
        {"requirements": {"cp": {"target": 30, "maximum": 20}}},
        {"requirements": {"cp bad": {"minimum": 1}}},
    ],
)
def test_validation_rejections(client: TestClient, source: int, change: dict) -> None:
    body = {"name": "x", "feeding_stage_code": "starter", "data_source_id": source, **change}
    assert client.post(URL, json=body).status_code == 422


def test_a_source_is_required(client: TestClient) -> None:
    r = client.post(URL, json={"name": "x", "feeding_stage_code": "starter"})
    assert r.status_code == 422
    assert "data_source_id" in codes(r)


# ---- bases are never mixed ----


def test_digestible_bases_cannot_be_mixed(client: TestClient, source: int) -> None:
    mixed = {"lys_dig_sid": {"minimum": 1.1}, "met_dig_aid": {"minimum": 0.4}}
    r = client.post(
        URL,
        json={
            "name": "x",
            "feeding_stage_code": "starter",
            "data_source_id": source,
            "requirements": mixed,
        },
    )
    assert r.status_code == 422
    assert "different bases" in r.json()["error"]["details"][0]["issue"]


def test_one_digestible_basis_is_fine_and_reported(client: TestClient, source: int) -> None:
    spec = make_spec(
        client,
        source,
        requirements={
            "lys_dig_sid": {"minimum": 1.1},
            "met_dig_sid": {"minimum": 0.4},
            "lys_total": {"minimum": 1.2},
        },
    )
    assert spec["digestible_basis"] == "digestible_standardised_ileal"
    plain = make_spec(client, source, name="Plain", requirements={"cp": {"minimum": 20}})
    assert plain["digestible_basis"] is None


def test_adding_a_second_basis_later_is_refused(client: TestClient, source: int) -> None:
    spec = make_spec(client, source, requirements={"lys_dig_sid": {"minimum": 1.1}})
    r = client.put(f"{URL}/{spec['id']}/requirements/thr_dig_tid", json={"minimum": 0.7})
    assert r.status_code == 422
    assert client.get(f"{URL}/{spec['id']}").json()["requirement_count"] == 1


# ---- names, versions, listing ----


def test_name_and_version_are_unique_ignoring_case(client: TestClient, source: int) -> None:
    make_spec(client, source, name="Broiler A", version="1")
    again = {"name": "BROILER  a", "feeding_stage_code": "starter", "data_source_id": source}
    assert client.post(URL, json=again).status_code == 409
    assert client.post(URL, json={**again, "version": "2"}).status_code == 201


def test_concurrent_name_clash_is_a_conflict(
    client: TestClient, source: int, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    flush = session.flush

    def clash(*args: Any) -> None:
        if session.new:
            raise IntegrityError("insert", {}, Exception("duplicate"))
        flush(*args)

    monkeypatch.setattr(session, "flush", clash)
    body = {"name": "x", "feeding_stage_code": "starter", "data_source_id": source}
    assert client.post(URL, json=body).status_code == 409


def test_list_filters_and_order(client: TestClient, source: int) -> None:
    make_spec(client, source, name="B grower", feeding_stage_code="grower", breed_or_strain="Zed")
    make_spec(client, source, name="A starter")
    third = make_spec(client, source, name="C finisher", feeding_stage_code="finisher")
    client.patch(f"{URL}/{third['id']}", json={"status": "approved"})

    def names(query: str = "") -> list[str]:
        return [s["name"] for s in client.get(f"{URL}?{query}").json()["items"]]

    assert names() == ["A starter", "B grower", "C finisher"]
    assert names("feeding_stage=grower") == ["B grower"]
    assert names("status=approved") == ["C finisher"]
    assert names("q=zed") == ["B grower"]
    assert names("q=starter&status=draft") == ["A starter"]
    assert client.get(f"{URL}?status=bogus").status_code == 422
    assert client.get(f"{URL}?q=a%00b").status_code == 422
    assert client.get(f"{URL}?page=3000000000").status_code == 422


# ---- editing ----


def test_edit_metadata(client: TestClient, source: int) -> None:
    other = make_source(client, title="Other reference")["id"]
    spec = make_spec(client, source, breed_or_strain="Old", notes="old")
    r = client.patch(
        f"{URL}/{spec['id']}",
        json={
            "name": " New   name ",
            "version": "3",
            "feeding_stage_code": "finisher",
            "data_source_id": other,
            "breed_or_strain": "",
            "notes": None,
            "publication_year": 2020,
        },
    )
    assert r.status_code == 200, r.text
    new = r.json()
    assert (new["name"], new["version"], new["feeding_stage"]["code"]) == (
        "New name",
        "3",
        "finisher",
    )
    assert (new["source"]["title"], new["breed_or_strain"], new["notes"]) == (
        "Other reference",
        None,
        None,
    )
    assert new["publication_year"] == 2020
    assert new["is_user_edited"] is False  # still a draft


@pytest.mark.parametrize(
    "change",
    [{"name": None}, {"data_source_id": None}, {"status": None}, {"status": "bogus"}, {"extra": 1}],
)
def test_required_fields_cannot_be_removed(client: TestClient, source: int, change: dict) -> None:
    spec = make_spec(client, source)
    assert client.patch(f"{URL}/{spec['id']}", json=change).status_code == 422


def test_edit_rejections(client: TestClient, source: int) -> None:
    make_spec(client, source, name="Taken", version="1")
    spec = make_spec(client, source, name="Mine")
    path = f"{URL}/{spec['id']}"
    assert client.patch(path, json={"name": "taken"}).status_code == 409
    assert client.patch(path, json={"data_source_id": 999_999}).status_code == 422
    assert client.patch(path, json={"feeding_stage_code": "layer"}).status_code == 422
    assert client.patch(f"{URL}/999999", json={"name": "x"}).status_code == 404
    # Renaming to itself is not a clash.
    assert client.patch(path, json={"name": "MINE"}).status_code == 200


def test_requirement_upsert_and_delete(client: TestClient, source: int) -> None:
    spec = make_spec(client, source, requirements={"cp": {"minimum": 20}})
    path = f"{URL}/{spec['id']}/requirements"
    added = client.put(f"{path}/na", json={"minimum": 0.15, "maximum": 0.25, "notes": "n"})
    assert added.status_code == 200
    assert (added.json()["nutrient_code"], added.json()["unit"]) == ("na", "pct")
    changed = client.put(f"{path}/na", json={"minimum": 0.16})
    assert (changed.json()["minimum"], changed.json()["maximum"], changed.json()["notes"]) == (
        0.16,
        None,
        None,
    )
    assert client.get(f"{URL}/{spec['id']}").json()["requirement_count"] == 2
    assert client.put(f"{path}/zzz", json={"minimum": 1}).status_code == 422
    assert client.put(f"{path}/cp", json={"minimum": 101}).status_code == 422
    assert client.put(f"{path}/cp", json={}).status_code == 422
    assert client.delete(f"{path}/na").status_code == 204
    assert client.delete(f"{path}/na").status_code == 404
    assert client.delete(f"{URL}/999999/requirements/na").status_code == 404
    assert client.get(f"{URL}/{spec['id']}").json()["requirement_count"] == 1


# ---- status, edits after approval, archive ----


def test_approval_needs_a_requirement(client: TestClient, source: int) -> None:
    spec = make_spec(client, source, requirements={})
    r = client.patch(f"{URL}/{spec['id']}", json={"status": "approved"})
    assert r.status_code == 422
    assert "status" in codes(r)
    client.put(f"{URL}/{spec['id']}/requirements/cp", json={"minimum": 20})
    ok = client.patch(f"{URL}/{spec['id']}", json={"status": "approved"})
    assert (ok.json()["status"], ok.json()["is_user_edited"]) == ("approved", False)


def test_editing_after_approval_is_flagged(client: TestClient, source: int) -> None:
    spec = make_spec(client, source)
    path = f"{URL}/{spec['id']}"
    client.patch(path, json={"status": "approved"})
    assert client.put(f"{path}/requirements/na", json={"minimum": 0.15}).status_code == 200
    assert client.get(path).json()["is_user_edited"] is True


@pytest.mark.parametrize("edit", ["metadata", "delete_requirement"])
def test_other_edits_after_approval_are_flagged(client: TestClient, source: int, edit: str) -> None:
    spec = make_spec(client, source)
    path = f"{URL}/{spec['id']}"
    client.patch(path, json={"status": "approved"})
    if edit == "metadata":
        client.patch(path, json={"notes": "changed"})
    else:
        client.delete(f"{path}/requirements/ca")
    assert client.get(path).json()["is_user_edited"] is True


def test_last_requirement_of_an_approved_specification_stays(
    client: TestClient, source: int
) -> None:
    spec = make_spec(client, source, requirements={"cp": {"minimum": 20}})
    path = f"{URL}/{spec['id']}"
    client.patch(path, json={"status": "approved"})
    assert client.delete(f"{path}/requirements/cp").status_code == 422
    assert client.get(path).json()["requirement_count"] == 1


def test_archived_is_read_only_until_restored(client: TestClient, source: int) -> None:
    spec = make_spec(client, source)
    path = f"{URL}/{spec['id']}"
    assert client.patch(path, json={"status": "archived"}).json()["status"] == "archived"
    assert client.patch(path, json={"name": "other"}).status_code == 409
    assert client.put(f"{path}/requirements/na", json={"minimum": 1}).status_code == 409
    assert client.delete(f"{path}/requirements/cp").status_code == 409
    assert client.patch(path, json={"status": "draft"}).json()["status"] == "draft"
    assert client.patch(path, json={"name": "other"}).status_code == 200


# ---- copy and delete ----


def test_copy_is_an_independent_flagged_draft(client: TestClient, source: int) -> None:
    spec = make_spec(client, source, breed_or_strain="Test strain", publication_year=2021)
    client.patch(f"{URL}/{spec['id']}", json={"status": "approved"})
    r = client.post(f"{URL}/{spec['id']}/copy", json={"name": "My version"})
    assert r.status_code == 201, r.text
    copy = r.json()
    assert (copy["status"], copy["is_user_edited"], copy["version"]) == ("draft", True, "1")
    assert (copy["breed_or_strain"], copy["publication_year"]) == ("Test strain", 2021)
    assert copy["source"]["id"] == source and copy["id"] != spec["id"]
    assert copy["requirements"] == spec["requirements"]
    client.put(f"{URL}/{copy['id']}/requirements/cp", json={"minimum": 22})
    assert client.get(f"{URL}/{spec['id']}").json()["requirements"] == spec["requirements"]
    assert client.post(f"{URL}/{spec['id']}/copy", json={"name": "my VERSION"}).status_code == 409
    assert client.post(f"{URL}/999999/copy", json={"name": "z"}).status_code == 404


def test_delete(client: TestClient, source: int) -> None:
    spec = make_spec(client, source)
    assert client.delete(f"{URL}/{spec['id']}").status_code == 204
    assert client.get(f"{URL}/{spec['id']}").status_code == 404
    assert client.delete(f"{URL}/{spec['id']}").status_code == 404


def test_a_source_in_use_cannot_be_deleted_or_retyped(client: TestClient, source: int) -> None:
    spec = make_spec(client, source)
    r = client.delete(f"{API}/data-sources/{source}")
    assert r.status_code == 409
    assert r.json()["error"]["details"] == [{"field": "usage", "issue": "specifications: 1"}]
    retype = client.patch(f"{API}/data-sources/{source}", json={"source_type": "supplier_provided"})
    assert retype.status_code == 409
    client.delete(f"{URL}/{spec['id']}")
    assert client.delete(f"{API}/data-sources/{source}").status_code == 204


@pytest.mark.parametrize("path", ["0", "-1", "abc", "2147483648"])
def test_bad_ids(client: TestClient, path: str) -> None:
    assert client.get(f"{URL}/{path}").status_code == 422
    assert client.delete(f"{URL}/{path}").status_code == 422
    assert client.get(f"{URL}/1/requirements/bad%20code").status_code == 405


# ---- database constraints, tested directly ----


def _row(session: Session, spec_id: int, values: str) -> None:
    session.execute(
        text(
            "INSERT INTO specification_requirements "
            "(specification_id, nutrient_id, min_value, target_value, max_value) "
            f"SELECT {spec_id}, id, {values} FROM nutrients WHERE code = 'na'"
        )
    )
    session.flush()


@pytest.mark.parametrize(
    "values",
    ["NULL, NULL, NULL", "-1, NULL, NULL", "5, 4, NULL", "NULL, 5, 4", "5, NULL, 4"],
)
def test_database_rejects_bad_requirement_rows(
    client: TestClient, source: int, session: Session, values: str
) -> None:
    spec = make_spec(client, source)
    with pytest.raises(IntegrityError):
        _row(session, spec["id"], values)


def test_database_allows_target_only_and_one_row_per_nutrient(
    client: TestClient, source: int, session: Session
) -> None:
    spec = make_spec(client, source)
    _row(session, spec["id"], "NULL, 5, NULL")
    with pytest.raises(IntegrityError):
        _row(session, spec["id"], "1, NULL, NULL")


# ---- using a specification ----


@pytest.fixture
def ingredients(client: TestClient, source: int) -> list[dict[str, Any]]:
    """Maize (CP 9) and soya (CP 46), each with a price and a total lysine value."""
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, price, quantity in [("Test maize", 9, 500, 70), ("Test soya", 46, 1200, 30)]:
        ingredient = make_ingredient(client, name)["id"]
        assert add_value(client, ingredient, "cp", cp, source).status_code == 201
        assert add_value(client, ingredient, "lys_total", 0.3, source).status_code == 201
        price_body = {
            "supplier_id": supplier,
            "price_per_kg": price,
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        }
        client.post(f"{API}/ingredients/{ingredient}/prices", json=price_body)
        lines.append({"ingredient_id": ingredient, "quantity_kg": quantity})
    return lines


def evaluate(client: TestClient, lines: list[dict[str, Any]], **extra: Any) -> Any:
    return client.post(EVAL, json={"ingredients": lines, "batch_kg": 100, **extra})


def test_evaluate_uses_the_specification_limits(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    spec = make_spec(client, source, requirements={"cp": {"minimum": 20}, "ca": {"minimum": 0.9}})
    client.patch(f"{URL}/{spec['id']}", json={"status": "approved"})
    r = evaluate(client, ingredients, specification_id=spec["id"])
    assert r.status_code == 200, r.text
    body = r.json()
    checks = {c["nutrient_code"]: c for c in body["evaluation"]["checks"]}
    # Only what the specification states is checked, nothing else is added.
    assert set(checks) == {"cp", "ca"}
    assert (checks["cp"]["status"], checks["cp"]["value"], checks["cp"]["minimum"]) == (
        "meets",
        20.1,
        20,
    )
    assert checks["ca"]["status"] == "missing_data"
    assert body["evaluation"]["status"] == "incomplete_data"
    ref = body["specification"]
    assert (ref["name"], ref["status"], ref["feeding_stage"]["code"]) == (
        "Test starter",
        "approved",
        "starter",
    )
    assert ref["source_title"] == "Test reference (invented)"
    assert body["warnings"] == [w for w in body["warnings"] if "draft" not in w]
    assert "nutritionally complete" in body["notice"]


def test_explicit_targets_override_the_specification(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    spec = make_spec(client, source, requirements={"cp": {"minimum": 20}})
    r = evaluate(client, ingredients, specification_id=spec["id"], targets={"cp": {"minimum": 25}})
    check = r.json()["evaluation"]["checks"][0]
    assert (check["minimum"], check["status"]) == (25, "below_min")
    assert r.json()["evaluation"]["status"] == "fails"


def test_digestible_requirement_is_never_met_from_a_total_value(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    """The ingredients have total lysine, but the specification asks for digestible lysine."""
    spec = make_spec(client, source, requirements={"lys_dig_sid": {"minimum": 0.1}})
    check = evaluate(client, ingredients, specification_id=spec["id"]).json()["evaluation"][
        "checks"
    ][0]
    assert (check["nutrient_code"], check["status"], check["value"]) == (
        "lys_dig_sid",
        "missing_data",
        None,
    )
    # A value on another digestible basis does not stand in for it either.
    first = ingredients[0]["ingredient_id"]
    assert add_value(client, first, "lys_dig_aid", 0.9, source).status_code == 201
    again = evaluate(client, ingredients, specification_id=spec["id"]).json()
    assert again["evaluation"]["checks"][0]["status"] == "missing_data"


def test_matching_digestible_values_are_used(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    spec = make_spec(client, source, requirements={"lys_dig_sid": {"minimum": 0.5}})
    for line, value in zip(ingredients, (0.3, 1.0), strict=True):
        assert (
            add_value(client, line["ingredient_id"], "lys_dig_sid", value, source).status_code
            == 201
        )
    check = evaluate(client, ingredients, specification_id=spec["id"]).json()["evaluation"][
        "checks"
    ][0]
    assert (check["status"], check["value"]) == ("meets", 0.51)


def test_warnings_for_drafts_estimates_and_target_only(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    spec = make_spec(client, source, requirements={"cp": {"target": 20}, "ca": {"minimum": 0.5}})
    r = evaluate(client, ingredients, specification_id=spec["id"]).json()
    text_ = " ".join(r["warnings"])
    assert "draft" in text_ and "user estimate" in text_
    assert "Only a target value is stored" in text_ and "Crude protein" in text_
    assert {c["nutrient_code"] for c in r["evaluation"]["checks"]} == {"ca"}


def test_unusable_specifications_are_rejected(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    spec = make_spec(client, source)
    client.patch(f"{URL}/{spec['id']}", json={"status": "archived"})
    for spec_id in (spec["id"], 999_999):
        r = evaluate(client, ingredients, specification_id=spec_id)
        assert r.status_code == 422
        assert "specification_id" in codes(r)


def test_published_source_has_no_estimate_warning(
    client: TestClient, ingredients: list[dict[str, Any]]
) -> None:
    published = make_source(
        client, source_type="published_reference", title="Pub", publication_year=2022
    )["id"]
    spec = make_spec(client, published)
    client.patch(f"{URL}/{spec['id']}", json={"status": "approved"})
    warnings = evaluate(client, ingredients, specification_id=spec["id"]).json()["warnings"]
    assert not any("estimate" in w or "draft" in w for w in warnings)


def test_saving_records_the_specification(
    client: TestClient, source: int, ingredients: list[dict[str, Any]]
) -> None:
    spec = make_spec(
        client, source, name="Starter A", version="4", requirements={"cp": {"minimum": 20}}
    )
    body = {
        "name": "Mix 1",
        "ingredients": ingredients,
        "batch_kg": 100,
        "specification_id": spec["id"],
    }
    saved = client.post(f"{API}/formulations", json=body)
    assert saved.status_code == 201, saved.text
    record = saved.json()
    assert record["specification_id"] == spec["id"]
    assert record["specification_name"] == "Starter A (version 4)"
    assert record["feeding_stage"] == "Starter"
    cp = next(n for n in record["nutrients"] if n["nutrient_code"] == "cp")
    assert (cp["status"], cp["minimum"]) == ("meets", 20)
    assert record["adequacy_status"] == "meets"

    # Renaming the specification leaves what was saved alone, and it cannot be deleted.
    client.patch(f"{URL}/{spec['id']}", json={"name": "Renamed"})
    assert (
        client.get(f"{API}/formulations/{record['id']}").json()["specification_name"]
        == "Starter A (version 4)"
    )
    assert client.get(f"{API}/formulations").json()["items"][0]["feeding_stage"] == "Starter"
    r = client.delete(f"{URL}/{spec['id']}")
    assert r.status_code == 409
    assert r.json()["error"]["details"] == [{"field": "usage", "issue": "saved formulations: 1"}]

    # Saving again without a specification clears the link.
    without = {k: v for k, v in body.items() if k != "specification_id"}
    again = client.put(f"{API}/formulations/{record['id']}", json=without).json()
    assert (again["specification_id"], again["specification_name"], again["feeding_stage"]) == (
        None,
        None,
        None,
    )
    assert client.delete(f"{URL}/{spec['id']}").status_code == 204


def test_saving_without_a_specification_has_no_link(
    client: TestClient, ingredients: list[dict[str, Any]]
) -> None:
    body = {"name": "Plain", "ingredients": ingredients, "batch_kg": 100}
    record = client.post(f"{API}/formulations", json=body).json()
    assert (record["specification_id"], record["specification_name"], record["feeding_stage"]) == (
        None,
        None,
        None,
    )
