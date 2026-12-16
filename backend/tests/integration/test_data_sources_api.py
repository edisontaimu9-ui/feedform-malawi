import pytest
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_source


def test_create_each_type(client: TestClient) -> None:
    for body in (
        {"source_type": "laboratory", "title": "Lab", "lab_name": "Test Lab"},
        {"source_type": "published_reference", "title": "Book", "publication_year": 2018},
        {"source_type": "supplier_provided", "title": "Spec sheet"},
        {"source_type": "user_estimate", "title": "My estimate"},
    ):
        r = client.post(f"{API}/data-sources", json=body)
        assert r.status_code == 201
        assert r.headers["Location"].startswith("/data-sources/")


@pytest.mark.parametrize(
    "body",
    [
        {"source_type": "laboratory", "title": "Lab"},
        {"source_type": "published_reference", "title": "Book"},
    ],
)
def test_type_specific_requirements(client: TestClient, body: dict[str, str]) -> None:
    r = client.post(f"{API}/data-sources", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "DOMAIN_RULE_VIOLATION"


@pytest.mark.parametrize(
    "body",
    [
        {"source_type": "other", "title": "x"},
        {"source_type": "user_estimate", "title": ""},
        {"source_type": "published_reference", "title": "x", "publication_year": 1850},
    ],
)
def test_invalid_payloads(client: TestClient, body: dict[str, object]) -> None:
    assert client.post(f"{API}/data-sources", json=body).status_code == 422


def test_list_filters(client: TestClient) -> None:
    make_source(client, title="Aviagen thing", publisher="Someone")
    make_source(client, source_type="supplier_provided", title="Other")
    assert client.get(f"{API}/data-sources?q=aviagen").json()["total"] == 1
    assert client.get(f"{API}/data-sources?q=someone").json()["total"] == 1
    assert client.get(f"{API}/data-sources?source_type=supplier_provided").json()["total"] == 1


def test_update_and_type_rules(client: TestClient) -> None:
    s = make_source(client)
    r = client.patch(f"{API}/data-sources/{s['id']}", json={"title": "Renamed", "notes": "n"})
    assert r.status_code == 200 and r.json()["title"] == "Renamed"
    # changing to laboratory without lab_name is refused
    assert (
        client.patch(
            f"{API}/data-sources/{s['id']}", json={"source_type": "laboratory"}
        ).status_code
        == 422
    )
    r = client.patch(
        f"{API}/data-sources/{s['id']}", json={"source_type": "laboratory", "lab_name": "Lab X"}
    )
    assert r.status_code == 200


def test_type_change_blocked_when_in_use(client: TestClient) -> None:
    s = make_source(client)
    ing = make_ingredient(client)
    add_value(client, ing["id"], "cp", 10, s["id"])
    r = client.patch(f"{API}/data-sources/{s['id']}", json={"source_type": "supplier_provided"})
    assert r.status_code == 409
    assert client.patch(f"{API}/data-sources/{s['id']}", json={"title": "ok"}).status_code == 200


def test_delete_blocked_when_in_use_allowed_when_free(client: TestClient) -> None:
    used, free = make_source(client, title="Used"), make_source(client, title="Free")
    ing = make_ingredient(client)
    add_value(client, ing["id"], "cp", 10, used["id"])
    r = client.delete(f"{API}/data-sources/{used['id']}")
    assert r.status_code == 409 and r.json()["error"]["details"][0]["issue"] == "nutrient values: 1"
    assert client.delete(f"{API}/data-sources/{free['id']}").status_code == 204
    assert client.get(f"{API}/data-sources/{free['id']}").status_code == 404
