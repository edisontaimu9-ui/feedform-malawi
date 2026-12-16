import pytest
from fastapi.testclient import TestClient

from app.services.usage import register_ingredient_usage, unregister_ingredient_usage
from tests.factories import (
    API,
    CORE_TEST_VALUES,
    add_value,
    category_id,
    make_ingredient,
    make_source,
    make_supplier,
)


def test_create_returns_detail_with_all_core_nutrients_missing(client: TestClient) -> None:
    ing = make_ingredient(client, "Test grain A", description="d")
    assert ing["name"] == "Test grain A"
    assert ing["is_active"] is True
    assert ing["core_complete"] is False
    assert len(ing["missing_core_nutrients"]) == 13
    assert {e["status"] for e in ing["nutrients"]} == {"missing"}
    assert all(e["selected"] is None for e in ing["nutrients"])  # never a zero


def test_name_whitespace_is_normalised(client: TestClient) -> None:
    assert make_ingredient(client, "  Test   grain  B ")["name"] == "Test grain B"


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": "x" * 151},
        {"default_min_inclusion_pct": -1},
        {"default_max_inclusion_pct": 100.5},
        {"availability_status": "plenty"},
        {"unexpected": 1},
    ],
)
def test_create_validation_errors(client: TestClient, overrides: dict[str, object]) -> None:
    body = {"name": "Valid", "category_id": category_id(client), **overrides}
    r = client.post(f"{API}/ingredients", json=body)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_category_is_domain_error(client: TestClient) -> None:
    r = client.post(f"{API}/ingredients", json={"name": "X", "category_id": 999999})
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "category_id"


def test_min_above_max_rejected(client: TestClient) -> None:
    r = client.post(
        f"{API}/ingredients",
        json={
            "name": "X",
            "category_id": category_id(client),
            "default_min_inclusion_pct": 10,
            "default_max_inclusion_pct": 5,
        },
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "DOMAIN_RULE_VIOLATION"


def test_unset_limits_stay_null(client: TestClient) -> None:
    ing = make_ingredient(client)
    assert ing["default_min_inclusion_pct"] is None
    assert ing["default_max_inclusion_pct"] is None


def test_duplicate_active_name_is_case_insensitive_conflict(client: TestClient) -> None:
    make_ingredient(client, "Test Maize")
    r = client.post(
        f"{API}/ingredients", json={"name": "test maize", "category_id": category_id(client)}
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "CONFLICT"


def test_name_reusable_after_deactivation_but_reactivation_then_conflicts(
    client: TestClient,
) -> None:
    first = make_ingredient(client, "Test Soya")
    assert client.post(f"{API}/ingredients/{first['id']}/deactivate").json()["is_active"] is False
    second = make_ingredient(client, "Test Soya")
    r = client.post(f"{API}/ingredients/{first['id']}/reactivate")
    assert r.status_code == 409
    client.post(f"{API}/ingredients/{second['id']}/deactivate")
    assert client.post(f"{API}/ingredients/{first['id']}/reactivate").json()["is_active"] is True


def test_patch_is_partial_and_validates_merged_limits(client: TestClient) -> None:
    ing = make_ingredient(client, default_min_inclusion_pct=5, default_max_inclusion_pct=20)
    r = client.patch(f"{API}/ingredients/{ing['id']}", json={"description": "new"})
    assert r.status_code == 200 and r.json()["description"] == "new"
    assert r.json()["default_max_inclusion_pct"] == 20
    r = client.patch(f"{API}/ingredients/{ing['id']}", json={"default_max_inclusion_pct": 2})
    assert r.status_code == 422
    r = client.patch(f"{API}/ingredients/{ing['id']}", json={"name": None})
    assert r.status_code == 422


def test_patch_rename_conflict(client: TestClient) -> None:
    make_ingredient(client, "Test A")
    b = make_ingredient(client, "Test B")
    assert client.patch(f"{API}/ingredients/{b['id']}", json={"name": "test a"}).status_code == 409


def test_not_found(client: TestClient) -> None:
    for call in (
        client.get(f"{API}/ingredients/999999"),
        client.patch(f"{API}/ingredients/999999", json={"description": "x"}),
        client.post(f"{API}/ingredients/999999/deactivate"),
        client.delete(f"{API}/ingredients/999999?confirm=true"),
    ):
        assert call.status_code == 404
        assert call.json()["error"]["code"] == "NOT_FOUND"


# ---- list / search / filter ----


def _seed_list(client: TestClient) -> None:
    make_ingredient(client, "Test Maize bran", availability_status="available")
    make_ingredient(
        client,
        "Test Soya meal",
        availability_status="limited",
        category_id=category_id(client, "protein_source"),
    )
    make_ingredient(
        client,
        "Test Lime",
        availability_status="unavailable",
        category_id=category_id(client, "mineral_source"),
    )


def test_list_search_filter_sort(client: TestClient) -> None:
    _seed_list(client)
    body = client.get(f"{API}/ingredients").json()
    assert body["total"] == 3 and [i["name"] for i in body["items"]] == [
        "Test Lime",
        "Test Maize bran",
        "Test Soya meal",
    ]
    assert [i["name"] for i in client.get(f"{API}/ingredients?q=SOYA").json()["items"]] == [
        "Test Soya meal"
    ]
    assert client.get(f"{API}/ingredients?availability_status=limited").json()["total"] == 1
    pid = category_id(client, "protein_source")
    assert client.get(f"{API}/ingredients?category_id={pid}").json()["total"] == 1
    desc = client.get(f"{API}/ingredients?sort=-name").json()["items"]
    assert desc[0]["name"] == "Test Soya meal"
    by_cat = [
        i["category"]["code"]
        for i in client.get(f"{API}/ingredients?sort=category").json()["items"]
    ]
    assert by_cat == ["energy_source", "mineral_source", "protein_source"]  # by category name


def test_list_invalid_sort_rejected(client: TestClient) -> None:
    r = client.get(f"{API}/ingredients?sort=price")
    assert r.status_code == 422


def test_list_pagination(client: TestClient) -> None:
    for i in range(5):
        make_ingredient(client, f"Test item {i}")
    page = client.get(f"{API}/ingredients?page=2&page_size=2").json()
    assert page["total"] == 5 and page["page"] == 2 and len(page["items"]) == 2
    assert client.get(f"{API}/ingredients?page_size=500").status_code == 422
    assert client.get(f"{API}/ingredients?page=0").status_code == 422


def test_list_status_filter(client: TestClient) -> None:
    a = make_ingredient(client, "Test Active")
    b = make_ingredient(client, "Test Inactive")
    client.post(f"{API}/ingredients/{b['id']}/deactivate")
    assert [i["id"] for i in client.get(f"{API}/ingredients").json()["items"]] == [a["id"]]
    assert [i["id"] for i in client.get(f"{API}/ingredients?status=inactive").json()["items"]] == [
        b["id"]
    ]
    assert client.get(f"{API}/ingredients?status=all").json()["total"] == 2


def test_list_shows_selected_cp_me_and_completeness(client: TestClient) -> None:
    ing = make_ingredient(client, "Test Complete")
    partial = make_ingredient(client, "Test Partial")
    src = make_source(client)
    for code, v in CORE_TEST_VALUES.items():
        assert add_value(client, ing["id"], code, v, src["id"]).status_code == 201
    assert add_value(client, partial["id"], "cp", 12.5, src["id"]).status_code == 201

    items = {i["name"]: i for i in client.get(f"{API}/ingredients").json()["items"]}
    assert items["Test Complete"]["missing_core_count"] == 0
    assert items["Test Complete"]["cp"] == 20 and items["Test Complete"]["me_poultry"] == 3000
    assert items["Test Partial"]["missing_core_count"] == 12
    assert items["Test Partial"]["cp"] == 12.5 and items["Test Partial"]["me_poultry"] is None

    inc = client.get(f"{API}/ingredients?incomplete=true").json()["items"]
    assert [i["name"] for i in inc] == ["Test Partial"]
    comp = client.get(f"{API}/ingredients?incomplete=false").json()["items"]
    assert [i["name"] for i in comp] == ["Test Complete"]
    detail = client.get(f"{API}/ingredients/{ing['id']}").json()
    assert detail["core_complete"] is True and detail["missing_core_nutrients"] == []


# ---- deletion safeguards ----


def test_permanent_delete_needs_confirmation(client: TestClient) -> None:
    ing = make_ingredient(client)
    r = client.delete(f"{API}/ingredients/{ing['id']}")
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "confirm"
    assert client.get(f"{API}/ingredients/{ing['id']}").status_code == 200


def test_confirmed_delete_removes_ingredient_values_and_prices(client: TestClient) -> None:
    ing = make_ingredient(client)
    src = make_source(client)
    sup = make_supplier(client)
    add_value(client, ing["id"], "cp", 10, src["id"])
    client.post(
        f"{API}/ingredients/{ing['id']}/prices",
        json={"supplier_id": sup["id"], "price_per_kg": "100"},
    )
    assert client.delete(f"{API}/ingredients/{ing['id']}?confirm=true").status_code == 204
    assert client.get(f"{API}/ingredients/{ing['id']}").status_code == 404
    # source and supplier survive and are now unused
    assert client.delete(f"{API}/data-sources/{src['id']}").status_code == 204
    assert client.delete(f"{API}/suppliers/{sup['id']}").status_code == 204


def test_delete_blocked_when_registered_usage_exists(client: TestClient) -> None:
    ing = make_ingredient(client)
    register_ingredient_usage("formulations", lambda _s, _i: 2)
    try:
        r = client.delete(f"{API}/ingredients/{ing['id']}?confirm=true")
    finally:
        unregister_ingredient_usage("formulations")
    assert r.status_code == 409
    assert r.json()["error"]["details"] == [{"field": "usage", "issue": "formulations: 2"}]
    assert client.get(f"{API}/ingredients/{ing['id']}").status_code == 200
