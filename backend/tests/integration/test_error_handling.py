from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import ConflictError, register_exception_handlers


@pytest.fixture
def mini_client() -> Iterator[TestClient]:
    """A tiny app exercising handlers that no real endpoint triggers yet."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/conflict")
    def conflict() -> None:
        raise ConflictError("In use", details=[{"field": "id", "issue": "referenced"}])

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def test_app_error_maps_to_envelope(mini_client: TestClient) -> None:
    r = mini_client.get("/conflict")
    assert r.status_code == 409
    err = r.json()["error"]
    assert err["code"] == "CONFLICT"
    assert err["details"] == [{"field": "id", "issue": "referenced"}]


def test_unhandled_error_does_not_leak_internals(mini_client: TestClient) -> None:
    r = mini_client.get("/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in r.text
