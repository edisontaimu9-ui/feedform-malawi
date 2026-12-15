from fastapi.testclient import TestClient


def test_defaults_when_nothing_stored(client: TestClient) -> None:
    r = client.get("/api/v1/settings")
    assert r.status_code == 200
    assert r.json() == {
        "default_currency": "MWK",
        "default_batch_size_kg": 100,
        "decimal_places": 2,
        "include_transport_in_price": False,
    }


def test_patch_updates_and_persists(client: TestClient) -> None:
    r = client.patch(
        "/api/v1/settings",
        json={
            "default_batch_size_kg": 250.5,
            "decimal_places": 3,
            "include_transport_in_price": True,
        },
    )
    assert r.status_code == 200
    expected = {
        "default_currency": "MWK",
        "default_batch_size_kg": 250.5,
        "decimal_places": 3,
        "include_transport_in_price": True,
    }
    assert r.json() == expected
    assert client.get("/api/v1/settings").json() == expected


def test_patch_is_partial_and_repeatable(client: TestClient) -> None:
    client.patch("/api/v1/settings", json={"decimal_places": 4})
    r = client.patch("/api/v1/settings", json={"decimal_places": 1})
    assert r.json()["decimal_places"] == 1
    assert r.json()["default_batch_size_kg"] == 100


def test_unknown_currency_is_domain_error(client: TestClient) -> None:
    r = client.patch("/api/v1/settings", json={"default_currency": "ZZZ"})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "DOMAIN_RULE_VIOLATION"
    assert err["details"][0]["field"] == "default_currency"


def test_currency_is_case_insensitive(client: TestClient) -> None:
    r = client.patch("/api/v1/settings", json={"default_currency": "mwk"})
    assert r.status_code == 200
    assert r.json()["default_currency"] == "MWK"


def test_validation_errors_use_envelope(client: TestClient) -> None:
    r = client.patch("/api/v1/settings", json={"decimal_places": 99, "extra": 1})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    fields = {d["field"] for d in err["details"]}
    assert {"decimal_places", "extra"} <= fields


def test_zero_batch_size_rejected(client: TestClient) -> None:
    r = client.patch("/api/v1/settings", json={"default_batch_size_kg": 0})
    assert r.status_code == 422
