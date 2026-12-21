"""Phase 10D: saved work survives being committed and read back in a new session.

Every other API test shares one transaction that is rolled back at the end, so none of them
proves that what the API saves is really committed. The tests here give each request its own
database session, as in production, and clear the tables they touched afterwards.
All names, values and prices are invented test data.
"""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from tests.auth_helpers import CLIENT_HEADERS, make_user, sign_in
from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

FORMULATIONS = f"{API}/formulations"
RUNS = f"{API}/optimisations"

# Tables the tests write to. The reference tables (nutrients, currencies, stages ...) are seeded
# by the migrations and are never touched.
WRITTEN = (
    "audit_events, user_sessions, account_requests, users, optimisation_runs, formulation_nutrient_results, "
    "formulation_ingredients, formulations, specification_requirements, "
    "nutritional_specifications, supplier_ingredient_prices, ingredient_nutrient_values, "
    "ingredients, suppliers, data_sources"
)


@pytest.fixture
def committed(engine: Engine) -> Iterator[Callable[[], TestClient]]:
    """`committed()` is a signed-in administrator whose every request has its own session."""
    from app.db.session import get_db
    from app.main import app

    def fresh_session() -> Iterator[Session]:
        with Session(bind=engine, expire_on_commit=False) as s:
            yield s

    def clear() -> None:
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {WRITTEN} RESTART IDENTITY CASCADE"))

    with engine.connect() as conn:
        for table in WRITTEN.split(", "):
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table
    app.dependency_overrides[get_db] = fresh_session
    made: list[TestClient] = []

    def make() -> TestClient:
        c = TestClient(app, raise_server_exceptions=False)
        made.append(c)
        with Session(bind=engine) as s:
            if not s.execute(text("SELECT 1 FROM users WHERE username = 'test.admin'")).first():
                make_user(s, "test.admin", role="admin")
        assert sign_in(c, "test.admin").status_code == 200
        c.headers.update(CLIENT_HEADERS)
        return c

    try:
        yield make
    finally:
        for c in made:
            c.close()
        app.dependency_overrides.clear()
        clear()


def build(client: TestClient) -> dict[str, Any]:
    source = make_source(client)["id"]
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, price, quantity in [("Test maize", 9, 500, 70), ("Test soya", 46, 1200, 30)]:
        ingredient = make_ingredient(client, name)["id"]
        assert add_value(client, ingredient, "cp", cp, source).status_code == 201
        r = client.post(
            f"{API}/ingredients/{ingredient}/prices",
            json={
                "supplier_id": supplier,
                "price_per_kg": price,
                "currency_code": "MWK",
                "effective_from": "2026-01-01",
            },
        )
        assert r.status_code == 201, r.text
        lines.append({"ingredient_id": ingredient, "quantity_kg": quantity})
    return {
        "name": "Committed mix",
        "ingredients": lines,
        "batch_kg": 100,
        "targets": {"cp": {"minimum": 20}},
        "supplier": supplier,
    }


def save_body(built: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in built.items() if k != "supplier"}


def count(engine: Engine, table: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())


def test_a_saved_formulation_is_read_back_unchanged_by_another_session(
    committed: Callable[[], TestClient], engine: Engine
) -> None:
    writer = committed()
    built = build(writer)
    saved = writer.post(FORMULATIONS, json=save_body(built))
    assert saved.status_code == 201, saved.text

    reader = committed()  # a different client, different cookies, different sessions
    again = reader.get(f"{FORMULATIONS}/{saved.json()['id']}")
    assert again.status_code == 200
    assert again.json() == saved.json()
    listed = reader.get(FORMULATIONS).json()
    assert [(i["id"], i["name"]) for i in listed["items"]] == [
        (saved.json()["id"], "Committed mix")
    ]
    assert (
        count(engine, "formulations"),
        count(engine, "formulation_ingredients"),
        count(engine, "formulation_nutrient_results"),
    ) == (1, 2, 13)


def test_the_report_of_a_committed_formulation_matches_the_saved_record(
    committed: Callable[[], TestClient],
) -> None:
    writer = committed()
    saved = writer.post(FORMULATIONS, json=save_body(build(writer))).json()
    doc = committed().get(f"{FORMULATIONS}/{saved['id']}/report").json()
    assert doc["formulation_id"] == saved["id"]
    assert [i["quantity_kg"] for i in doc["ingredients"]] == [
        i["quantity_kg"] for i in saved["ingredients"]
    ]
    assert doc["cost"]["total"] == saved["total_cost"]
    assert doc["cost"]["per_kg"] == saved["cost_per_kg"]


def test_a_rejected_save_leaves_nothing_behind(
    committed: Callable[[], TestClient], engine: Engine
) -> None:
    client = committed()
    body = save_body(build(client))
    body["ingredients"].append({"ingredient_id": 2_000_000, "quantity_kg": 1})  # does not exist
    r = client.post(FORMULATIONS, json=body)
    assert 400 <= r.status_code < 500, r.text
    assert (
        count(engine, "formulations"),
        count(engine, "formulation_ingredients"),
        count(engine, "formulation_nutrient_results"),
    ) == (0, 0, 0)


def test_a_duplicate_name_is_refused_and_the_first_save_is_intact(
    committed: Callable[[], TestClient], engine: Engine
) -> None:
    client = committed()
    body = save_body(build(client))
    first = client.post(FORMULATIONS, json=body)
    assert first.status_code == 201
    second = client.post(FORMULATIONS, json=body | {"name": "COMMITTED MIX"})
    assert second.status_code == 409, second.text
    assert (count(engine, "formulations"), count(engine, "formulation_ingredients")) == (1, 2)
    assert client.get(f"{FORMULATIONS}/{first.json()['id']}").json() == first.json()


def test_deleting_a_formulation_removes_its_rows_but_keeps_the_run(
    committed: Callable[[], TestClient], engine: Engine
) -> None:
    client = committed()
    built = build(client)
    run = client.post(
        RUNS,
        json={
            "ingredients": [{"ingredient_id": i["ingredient_id"]} for i in built["ingredients"]],
            "batch_kg": 100,
            "targets": {"cp": {"minimum": 20}},
        },
    )
    assert run.status_code == 201, run.text
    assert run.json()["status"] == "optimal"
    saved = client.post(f"{RUNS}/{run.json()['id']}/save", json={"name": "Cheapest"}).json()

    other = committed()
    assert other.get(f"{RUNS}/{run.json()['id']}").json()["formulation_id"] == saved["id"]
    assert other.delete(f"{FORMULATIONS}/{saved['id']}").status_code == 204

    assert (
        count(engine, "formulations"),
        count(engine, "formulation_ingredients"),
        count(engine, "formulation_nutrient_results"),
    ) == (0, 0, 0)
    kept = committed().get(f"{RUNS}/{run.json()['id']}")
    assert kept.status_code == 200
    assert kept.json()["formulation_id"] is None
    assert kept.json()["result"] == run.json()["result"]


def test_deleting_a_supplier_keeps_the_saved_name_on_the_formulation(
    committed: Callable[[], TestClient],
) -> None:
    client = committed()
    built = build(client)
    saved = client.post(FORMULATIONS, json=save_body(built)).json()
    # A supplier that still has prices is refused; once they are gone the supplier can go.
    assert client.delete(f"{API}/suppliers/{built['supplier']}").status_code == 409
    for line in built["ingredients"]:
        for price in client.get(f"{API}/ingredients/{line['ingredient_id']}/prices").json():
            assert client.delete(f"{API}/prices/{price['id']}").status_code == 204
    assert client.delete(f"{API}/suppliers/{built['supplier']}").status_code == 204

    after = committed().get(f"{FORMULATIONS}/{saved['id']}").json()
    assert [(i["supplier_id"], i["supplier_name"]) for i in after["ingredients"]] == [
        (None, "Test supplier"),
        (None, "Test supplier"),
    ]
    assert after["total_cost"] == saved["total_cost"]


def test_paging_through_saved_formulations_shows_each_exactly_once(
    committed: Callable[[], TestClient],
) -> None:
    client = committed()
    body = save_body(build(client))
    ids = []
    for n in range(23):
        r = client.post(FORMULATIONS, json=body | {"name": f"Mix {n:02d}"})
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])

    seen: list[int] = []
    for page in (1, 2, 3):
        r = client.get(FORMULATIONS, params={"page": page, "page_size": 10})
        data = r.json()
        assert data["total"] == 23
        assert len(data["items"]) == (10 if page < 3 else 3)
        seen += [i["id"] for i in data["items"]]
    assert sorted(seen) == sorted(ids)
    assert len(set(seen)) == 23
    assert client.get(FORMULATIONS, params={"page": 4, "page_size": 10}).json()["items"] == []
