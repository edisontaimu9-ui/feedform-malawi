"""Phase 10B: request ids, security headers, request-size limit and literal text search."""

import asyncio
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.security import (
    BodyLimitMiddleware,
    SecurityHeadersMiddleware,
    resolve_request_id,
)
from app.services.search import contains_pattern
from tests.factories import API, make_ingredient, make_source, make_supplier

LIMIT = 1_500_000  # the default of Settings.max_request_bytes


# --- request ids -------------------------------------------------------------------------------


@pytest.mark.parametrize("good", ["abc123", "req-1", "a.b_c-D", "x" * 64, "0"])
def test_a_plain_request_id_is_kept(good: str) -> None:
    assert resolve_request_id(good) == good


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "",
        "x" * 65,
        "x" * 10_000,
        "has space",
        "a\nb",
        "a\r\nSet-Cookie: x=1",
        "<b>",
        "é",
        "a/b",
        "ok\n",
    ],
)
def test_anything_else_is_replaced(bad: str | None) -> None:
    new = resolve_request_id(bad)
    assert new != bad
    assert len(new) == 32 and new.isalnum()


def test_a_long_request_id_is_not_echoed(client: TestClient) -> None:
    r = client.get(f"{API}/nope", headers={"X-Request-ID": "A" * 10_000})
    assert r.status_code == 404
    assert len(r.headers["X-Request-ID"]) == 32
    assert r.json()["error"]["request_id"] == r.headers["X-Request-ID"]
    assert len(r.text) < 400


# --- security headers --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"{API}/health"),  # success
        ("GET", f"{API}/nope"),  # 404 before any route
        ("DELETE", f"{API}/health"),  # 405
        ("GET", f"{API}/ingredients?page=0"),  # 422
    ],
)
def test_security_headers_on_every_kind_of_response(
    client: TestClient, method: str, path: str
) -> None:
    r = client.request(method, path)
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["Cache-Control"] == "no-store"


def test_security_headers_on_a_cors_preflight(client: TestClient) -> None:
    r = client.options(
        f"{API}/suppliers",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_a_route_that_sets_cache_control_keeps_its_own(client: TestClient) -> None:
    # The downloads already say no-store; the point is that one value is sent, not two.
    s = make_supplier(client, "S")
    r = client.get(f"{API}/suppliers/{s['id']}")
    assert r.headers.get_list("Cache-Control") == ["no-store"]


def test_headers_middleware_passes_other_scopes_through() -> None:
    seen: list[str] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        seen.append(scope["type"])

    asyncio.run(SecurityHeadersMiddleware(app)({"type": "lifespan"}, None, None))  # type: ignore[arg-type]
    assert seen == ["lifespan"]


# --- request-size limit ------------------------------------------------------------------------


def _error(r: Any) -> dict[str, Any]:
    body: dict[str, Any] = r.json()["error"]
    return body


def test_a_declared_body_over_the_limit_is_refused_with_the_error_envelope(
    client: TestClient,
) -> None:
    r = client.post(f"{API}/suppliers", content=b"x" * (LIMIT + 1))
    assert r.status_code == 413
    err = _error(r)
    assert err["code"] == "PAYLOAD_TOO_LARGE"
    assert err["request_id"] == r.headers["X-Request-ID"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"  # outer middleware still applies


def test_a_body_at_the_limit_is_not_refused(client: TestClient) -> None:
    r = client.post(f"{API}/suppliers", content=b"x" * LIMIT)
    assert r.status_code == 422  # read in full, then rejected as invalid JSON, not as too large


def test_a_chunked_body_over_the_limit_is_stopped(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(40):  # 40 x 100 kB, no Content-Length
            yield b"x" * 100_000

    r = client.post(f"{API}/suppliers", content=chunks())
    assert r.status_code == 413
    assert _error(r)["code"] == "PAYLOAD_TOO_LARGE"


def test_a_chunked_body_under_the_limit_is_read(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        yield b'{"name": "chunked supplier"}'

    r = client.post(
        f"{API}/suppliers", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert r.status_code == 201


def test_the_refusal_keeps_a_valid_client_request_id(client: TestClient) -> None:
    r = client.post(
        f"{API}/suppliers", content=b"x" * (LIMIT + 1), headers={"X-Request-ID": "mine-1"}
    )
    assert r.headers["X-Request-ID"] == "mine-1"


def test_nothing_is_stored_by_a_refused_request(client: TestClient) -> None:
    body = json.dumps({"name": "should not exist", "notes": "n" * (LIMIT + 10)})
    assert client.post(f"{API}/suppliers", content=body).status_code == 413
    assert client.get(f"{API}/suppliers?q=should+not+exist").json()["total"] == 0


def test_csv_import_keeps_its_own_message_between_its_limit_and_the_server_limit(
    client: TestClient,
) -> None:
    r = client.post(
        f"{API}/ingredients/import", content=b"a" * 1_200_000, headers={"Content-Type": "text/csv"}
    )
    assert r.status_code == 413
    assert "1 MB" in _error(r)["message"]  # the import's own, more helpful message


def test_csv_import_far_over_the_limit_is_refused_by_the_server(client: TestClient) -> None:
    r = client.post(
        f"{API}/ingredients/import", content=b"a" * 3_000_000, headers={"Content-Type": "text/csv"}
    )
    assert r.status_code == 413
    assert "1500 KB" in _error(r)["message"]


def test_body_limit_middleware_passes_other_scopes_through() -> None:
    seen: list[str] = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        seen.append(scope["type"])

    asyncio.run(BodyLimitMiddleware(app, 10)({"type": "lifespan"}, None, None))  # type: ignore[arg-type]
    assert seen == ["lifespan"]


def test_a_failure_that_is_not_a_refusal_is_not_hidden() -> None:
    async def broken(scope: Any, receive: Any, send: Any) -> None:
        raise RuntimeError("boom")

    scope = {"type": "http", "headers": []}
    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(BodyLimitMiddleware(broken, 10)(scope, None, None))  # type: ignore[arg-type]


# --- literal text search -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "pattern"),
    [
        ("maize", "%maize%"),
        ("  maize  ", "%maize%"),
        ("50%", "%50\\%%"),
        ("a_b", "%a\\_b%"),
        ("a\\b", "%a\\\\b%"),
        ("%", "%\\%%"),
    ],
)
def test_contains_pattern_escapes_wildcards(typed: str, pattern: str) -> None:
    assert contains_pattern(typed) == pattern


def _names(r: Any) -> set[str]:
    return {item["name"] for item in r.json()["items"]}


def test_supplier_search_treats_percent_and_underscore_literally(client: TestClient) -> None:
    for name in ("Agro_Lilongwe", "AgroXLilongwe", "100% Feeds", "100 Feeds"):
        make_supplier(client, name)
    assert _names(client.get(f"{API}/suppliers", params={"q": "Agro_L"})) == {"Agro_Lilongwe"}
    assert _names(client.get(f"{API}/suppliers", params={"q": "100%"})) == {"100% Feeds"}
    assert _names(client.get(f"{API}/suppliers", params={"q": "%"})) == {"100% Feeds"}
    assert _names(client.get(f"{API}/suppliers", params={"q": "_"})) == {"Agro_Lilongwe"}
    assert client.get(f"{API}/suppliers", params={"q": "agro_lilongwe"}).json()["total"] == 1


def test_ingredient_search_treats_percent_and_underscore_literally(client: TestClient) -> None:
    make_ingredient(client, "Soya 46% CP")
    make_ingredient(client, "Soya 46 CP")
    assert _names(client.get(f"{API}/ingredients", params={"q": "46%"})) == {"Soya 46% CP"}
    assert client.get(f"{API}/ingredients", params={"q": "%"}).json()["total"] == 1
    assert client.get(f"{API}/ingredients", params={"q": "_"}).json()["total"] == 0


def test_data_source_search_treats_percent_literally(client: TestClient) -> None:
    make_source(client, title="Table 50% moisture (invented)")
    make_source(client, title="Table 50 moisture (invented)")
    r = client.get(f"{API}/data-sources", params={"q": "50%"})
    assert [s["title"] for s in r.json()["items"]] == ["Table 50% moisture (invented)"]


def test_specification_search_treats_underscore_literally(client: TestClient) -> None:
    source = make_source(client)["id"]
    for name in ("Starter_A", "StarterXA"):
        body = {
            "name": name,
            "feeding_stage_code": "starter",
            "data_source_id": source,
            "requirements": {"cp": {"minimum": 20}},
        }
        assert client.post(f"{API}/specifications", json=body).status_code == 201
    r = client.get(f"{API}/specifications", params={"q": "Starter_A"})
    assert [s["name"] for s in r.json()["items"]] == ["Starter_A"]


def test_after_a_refusal_the_application_sees_a_closed_connection_and_cannot_answer() -> None:
    """The client gets one 413; whatever the application then tries to read or send is ignored."""
    sent: list[dict[str, Any]] = []
    later_reads: list[str] = []

    async def application(scope: Any, receive: Any, send: Any) -> None:
        await receive()  # the oversized chunk: refused here
        later_reads.append((await receive())["type"])  # asked again after the refusal
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"too late"})

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"x" * 11, "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {"type": "http", "headers": []}
    asyncio.run(BodyLimitMiddleware(application, 10)(scope, receive, send))  # type: ignore[arg-type]

    assert later_reads == ["http.disconnect"]
    assert [m["status"] for m in sent if m["type"] == "http.response.start"] == [413]
    assert b"too late" not in b"".join(m.get("body", b"") for m in sent)
