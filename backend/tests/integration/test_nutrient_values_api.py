import pytest
from fastapi.testclient import TestClient

from tests.factories import API, CORE_TEST_VALUES, add_value, make_ingredient, make_source


def _values(client: TestClient, ingredient_id: int) -> list[dict]:
    return client.get(f"{API}/ingredients/{ingredient_id}/nutrient-values").json()


def _entry(client: TestClient, ingredient_id: int, code: str) -> dict:
    detail = client.get(f"{API}/ingredients/{ingredient_id}").json()
    return next(e for e in detail["nutrients"] if e["nutrient"]["code"] == code)


def test_first_value_is_selected_second_is_not(client: TestClient) -> None:
    ing = make_ingredient(client)
    s1 = make_source(client, title="Source one")
    s2 = make_source(client, title="Source two")
    a = add_value(client, ing["id"], "cp", 10, s1["id"]).json()
    b = add_value(client, ing["id"], "cp", 11, s2["id"]).json()
    assert a["is_selected"] is True and b["is_selected"] is False
    entry = _entry(client, ing["id"], "cp")
    assert entry["status"] == "ok" and entry["selected"]["value"] == 10
    assert [x["value"] for x in entry["alternatives"]] == [11]


def test_select_switches_exclusively(client: TestClient) -> None:
    ing = make_ingredient(client)
    s1, s2 = make_source(client, title="S1"), make_source(client, title="S2")
    add_value(client, ing["id"], "cp", 10, s1["id"])
    b = add_value(client, ing["id"], "cp", 11, s2["id"]).json()
    r = client.post(f"{API}/ingredients/{ing['id']}/nutrient-values/{b['id']}/select")
    assert r.status_code == 200 and r.json()["is_selected"] is True
    selected = [v for v in _values(client, ing["id"]) if v["is_selected"]]
    assert [v["value"] for v in selected] == [11]


def test_explicit_select_true_replaces_current(client: TestClient) -> None:
    ing = make_ingredient(client)
    s1, s2 = make_source(client, title="S1"), make_source(client, title="S2")
    add_value(client, ing["id"], "cp", 10, s1["id"])
    add_value(client, ing["id"], "cp", 11, s2["id"], select=True)
    assert [v["value"] for v in _values(client, ing["id"]) if v["is_selected"]] == [11]


def test_explicit_select_false_leaves_nutrient_flagged_not_zero(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    add_value(client, ing["id"], "cp", 10, src["id"], select=False)
    entry = _entry(client, ing["id"], "cp")
    assert entry["status"] == "no_selected_value" and entry["selected"] is None
    detail = client.get(f"{API}/ingredients/{ing['id']}").json()
    assert "cp" in detail["missing_core_nutrients"]


def test_deleting_selected_value_does_not_promote_alternative(client: TestClient) -> None:
    ing = make_ingredient(client)
    s1, s2 = make_source(client, title="S1"), make_source(client, title="S2")
    a = add_value(client, ing["id"], "cp", 10, s1["id"]).json()
    add_value(client, ing["id"], "cp", 11, s2["id"])
    assert (
        client.delete(f"{API}/ingredients/{ing['id']}/nutrient-values/{a['id']}").status_code == 204
    )
    assert _entry(client, ing["id"], "cp")["status"] == "no_selected_value"


def test_zero_is_a_real_value_distinct_from_missing(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    assert add_value(client, ing["id"], "fibre_crude", 0, src["id"]).status_code == 201
    assert _entry(client, ing["id"], "fibre_crude")["selected"]["value"] == 0
    assert _entry(client, ing["id"], "fat")["status"] == "missing"


# ---- provenance rules ----


def test_user_estimate_defaults_to_estimated_and_cannot_be_verified(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client, source_type="user_estimate")
    ok = add_value(client, ing["id"], "cp", 10, src["id"]).json()
    assert ok["verification_status"] == "estimated"
    r = add_value(client, ing["id"], "ca", 1, src["id"], verification_status="verified")
    assert (
        r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "verification_status"
    )
    r = add_value(client, ing["id"], "ca", 1, src["id"], verification_status="unverified")
    assert r.status_code == 422


def test_supplier_provided_cannot_be_verified_or_estimated(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client, source_type="supplier_provided", title="Supplier sheet")
    for status in ("verified", "estimated"):
        assert (
            add_value(
                client, ing["id"], "cp", 10, src["id"], verification_status=status
            ).status_code
            == 422
        )
    r = add_value(client, ing["id"], "cp", 10, src["id"])
    assert r.json()["verification_status"] == "unverified"


def test_published_reference_may_be_verified(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(
        client, source_type="published_reference", title="Table", publication_year=2020
    )
    r = add_value(client, ing["id"], "cp", 10, src["id"], verification_status="verified")
    assert r.status_code == 201 and r.json()["verification_status"] == "verified"
    assert r.json()["data_source"]["source_type"] == "published_reference"


def test_laboratory_value_needs_analysis_date(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client, source_type="laboratory", title="Lab report", lab_name="Test Lab")
    r = add_value(client, ing["id"], "cp", 10, src["id"])
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "analysis_date"
    r = add_value(
        client,
        ing["id"],
        "cp",
        10,
        src["id"],
        analysis_date="2025-03-01",
        verification_status="verified",
    )
    assert r.status_code == 201 and r.json()["analysis_date"] == "2025-03-01"


def test_unknown_nutrient_and_source(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    r = add_value(client, ing["id"], "nope", 1, src["id"])
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "nutrient_code"
    r = add_value(client, ing["id"], "cp", 1, 999999)
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "data_source_id"


@pytest.mark.parametrize(
    ("code", "value"),
    [("cp", 100.01), ("moisture", 101), ("me_poultry", 10001), ("cp", -1)],
)
def test_physical_range_limits(client: TestClient, code: str, value: float) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    assert add_value(client, ing["id"], code, value, src["id"]).status_code == 422


def test_boundary_values_accepted(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    assert add_value(client, ing["id"], "fat", 100, src["id"]).status_code == 201
    assert add_value(client, ing["id"], "me_poultry", 10000, src["id"]).status_code == 201


def test_species_specific_nutrient_gets_poultry_scope(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    me = add_value(client, ing["id"], "me_poultry", 3000, src["id"]).json()
    cp = add_value(client, ing["id"], "cp", 20, src["id"]).json()
    assert me["species_id"] is not None and cp["species_id"] is None
    r = add_value(client, ing["id"], "cp", 21, src["id"], species_code="poultry")
    assert r.status_code == 422 and "not species-specific" in r.text
    other = make_source(client, title="Other")
    r = add_value(client, ing["id"], "me_poultry", 3100, other["id"], species_code="goat")
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "species_code"


def test_same_source_cannot_hold_two_values_for_one_nutrient(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    assert add_value(client, ing["id"], "cp", 10, src["id"]).status_code == 201
    r = add_value(client, ing["id"], "cp", 12, src["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"


def test_update_value_and_rules_revalidated(client: TestClient) -> None:
    ing = make_ingredient(client)
    est = make_source(client, title="Estimate")
    lab = make_source(client, source_type="laboratory", title="Lab", lab_name="Test Lab")
    v = add_value(client, ing["id"], "cp", 10, est["id"]).json()
    url = f"{API}/ingredients/{ing['id']}/nutrient-values/{v['id']}"
    r = client.patch(url, json={"value": 12.5, "notes": "recheck"})
    assert r.status_code == 200 and r.json()["value"] == 12.5 and r.json()["notes"] == "recheck"
    assert client.patch(url, json={"value": 150}).status_code == 422
    # moving to a laboratory source requires an analysis date
    assert client.patch(url, json={"data_source_id": lab["id"]}).status_code == 422
    r = client.patch(url, json={"data_source_id": lab["id"], "analysis_date": "2025-01-02"})
    assert r.status_code == 200 and r.json()["verification_status"] == "unverified"


def test_update_to_duplicate_source_conflicts(client: TestClient) -> None:
    ing = make_ingredient(client)
    s1, s2 = make_source(client, title="S1"), make_source(client, title="S2")
    add_value(client, ing["id"], "cp", 10, s1["id"])
    b = add_value(client, ing["id"], "cp", 11, s2["id"]).json()
    r = client.patch(
        f"{API}/ingredients/{ing['id']}/nutrient-values/{b['id']}",
        json={"data_source_id": s1["id"]},
    )
    assert r.status_code == 409


def test_value_belongs_to_its_ingredient(client: TestClient) -> None:
    a, b = make_ingredient(client, "Test A"), make_ingredient(client, "Test B")
    src = make_source(client)
    v = add_value(client, a["id"], "cp", 10, src["id"]).json()
    assert (
        client.post(f"{API}/ingredients/{b['id']}/nutrient-values/{v['id']}/select").status_code
        == 404
    )
    assert (
        client.delete(f"{API}/ingredients/{b['id']}/nutrient-values/{v['id']}").status_code == 404
    )


def test_all_core_values_make_ingredient_complete(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    for code, value in CORE_TEST_VALUES.items():
        assert add_value(client, ing["id"], code, value, src["id"]).status_code == 201
    detail = client.get(f"{API}/ingredients/{ing['id']}").json()
    assert detail["core_complete"] is True
    assert {e["status"] for e in detail["nutrients"]} == {"ok"}
