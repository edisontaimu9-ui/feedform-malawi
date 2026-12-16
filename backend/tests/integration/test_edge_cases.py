"""Edge and failure paths: limits, unexpected errors, races."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.services import csv_service, ingredient_service, nutrient_value_service
from tests.factories import API, category_id, make_ingredient, make_supplier

HDR = "name,category_code,min_inclusion_pct,max_inclusion_pct,data_source_year,cp,data_source_type,data_source_title\n"


def _import(client: TestClient, text: str):  # type: ignore[no-untyped-def]
    return client.post(
        f"{API}/ingredients/import", content=text.encode(), headers={"content-type": "text/csv"}
    )


def test_currencies_endpoint(client: TestClient) -> None:
    assert [c["code"] for c in client.get(f"{API}/currencies").json()] == ["MWK"]


def test_csv_limit_and_structure_errors(client: TestClient) -> None:
    body = _import(client, "name,category_code,cp,cp\nA,energy_source,1,2\n").json()
    assert "Duplicate column names" in body["errors"][0]["issue"]
    rows = "".join(f"Test row {i},energy_source\n" for i in range(2001))
    body = _import(client, "name,category_code\n" + rows).json()
    assert body["committed"] is False and "More than 2000 rows" in body["errors"][0]["issue"]


def test_csv_blank_lines_skipped_and_name_required(client: TestClient) -> None:
    body = _import(client, "name,category_code\n,\nTest ok,energy_source\n,energy_source\n").json()
    assert [(e["row"], e["column"]) for e in body["errors"]] == [(4, "name")]
    assert body["rows_total"] == 2


def test_csv_bad_limits_and_year(client: TestClient) -> None:
    text = (
        HDR + "Test a,energy_source,abc,,,,,\n" + "Test b,energy_source,,,20x,5,user_estimate,T\n"
    )
    errs = {(e["row"], e["column"]) for e in _import(client, text).json()["errors"]}
    assert errs == {(2, "min_inclusion_pct"), (3, "data_source_year")}


def test_csv_min_above_max_reported(client: TestClient) -> None:
    body = _import(client, HDR + "Test a,energy_source,10,5,,,,\n").json()
    assert body["errors"][0]["column"] == "default_min_inclusion_pct"


def test_oversize_file_rejected_by_service(session: Session) -> None:
    result = csv_service.import_csv(session, b"x" * (csv_service.MAX_BYTES + 1), False)
    assert result.committed is False and "larger than" in result.errors[0].issue


def test_error_without_details_is_reported_with_message(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise NotFoundError("plain failure")

    monkeypatch.setattr(ingredient_service, "create_ingredient", boom)
    body = _import(client, "name,category_code\nTest a,energy_source\n").json()
    assert body["errors"] == [{"row": 2, "column": None, "issue": "plain failure"}]


def test_unexpected_error_mid_import_commits_nothing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(nutrient_value_service, "add_value", boom)
    r = _import(client, HDR + "Test a,energy_source,,,,5,user_estimate,T\n")
    assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "disk" not in r.text
    monkeypatch.undo()
    assert client.get(f"{API}/ingredients?status=all").json()["total"] == 0
    assert client.get(f"{API}/data-sources").json()["total"] == 0


def test_ingredient_category_can_change(client: TestClient) -> None:
    ing = make_ingredient(client)
    new_cat = category_id(client, "oil_fat")
    r = client.patch(f"{API}/ingredients/{ing['id']}", json={"category_id": new_cat})
    assert r.json()["category"]["code"] == "oil_fat"
    assert (
        client.patch(f"{API}/ingredients/{ing['id']}", json={"category_id": 999999}).status_code
        == 422
    )


def test_concurrent_duplicate_name_becomes_conflict(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_ingredient(client, "Test race")
    # Simulate losing a race: the pre-check passes but the database unique index objects.
    monkeypatch.setattr(ingredient_service, "_ensure_name_free", lambda *_a, **_k: None)
    r = client.post(
        f"{API}/ingredients", json={"name": "test race", "category_id": category_id(client)}
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"


def test_supplier_update_paths(client: TestClient) -> None:
    s = make_supplier(client, "Test sup", email="a@b.mw")
    url = f"{API}/suppliers/{s['id']}"
    assert client.patch(url, json={"name": None, "notes": "n"}).json()["name"] == "Test sup"
    assert client.patch(url, json={"email": ""}).json()["email"] is None
    assert client.patch(url, json={"email": "bad"}).status_code == 422
    assert client.patch(url, json={"email": "c@d.org"}).json()["email"] == "c@d.org"
    other = make_supplier(client, "Test other")
    assert (
        client.patch(f"{API}/suppliers/{other['id']}", json={"name": "TEST SUP"}).status_code == 409
    )
    client.post(f"{url}/deactivate")
    make_supplier(client, "Test sup")
    assert client.post(f"{url}/reactivate").status_code == 409
