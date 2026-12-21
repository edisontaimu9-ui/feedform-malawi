"""Phase 10B2c: role checks on every route, the client header, the audit of changes.

Design: docs/AUTHENTICATION.md. The first half reads the whole API and checks, route by route,
that nobody is let in who should not be; a new route that is not in ROUTE_ROLES fails
`test_every_route_has_a_declared_role` until its lowest role is named here.
"""

import logging
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import access
from app.core.config import Settings
from app.db.session import open_session
from app.main import app
from app.services import audit_service
from tests.auth_helpers import CLIENT_HEADERS, PASSWORD, audit, make_user, sign_in
from tests.factories import API

PUBLIC = "public"  # no login
SIGNED_IN = "signed_in"  # any signed-in person, even one who must still change the password
V, N, A = "viewer", "nutritionist", "admin"

# The lowest role each route needs. Paths are relative to /api/v1.
ROUTE_ROLES: dict[tuple[str, str], str] = {
    ("GET", "/health"): PUBLIC,
    ("GET", "/health/ready"): PUBLIC,
    ("GET", "/meta/version"): PUBLIC,
    ("POST", "/auth/login"): PUBLIC,
    ("POST", "/auth/register"): PUBLIC,
    ("POST", "/auth/logout"): SIGNED_IN,
    ("GET", "/auth/me"): SIGNED_IN,
    ("POST", "/auth/change-password"): SIGNED_IN,
    ("GET", "/assistant/health"): V,
    ("POST", "/assistant/chat"): V,
    ("GET", "/audit-events"): A,
    ("GET", "/currencies"): V,
    ("GET", "/feeding-stages"): V,
    ("GET", "/ingredient-categories"): V,
    ("GET", "/nutrients"): V,
    ("GET", "/settings"): V,
    ("PATCH", "/settings"): A,
    ("POST", "/calculations/analyse"): V,
    ("POST", "/calculations/evaluate"): V,
    ("POST", "/calculations/pearson-square"): V,
    ("POST", "/comparisons"): V,
    ("POST", "/comparisons/export"): V,
    ("POST", "/sensitivity-analyses"): V,
    ("POST", "/sensitivity-analyses/export"): V,
    ("GET", "/data-sources"): V,
    ("POST", "/data-sources"): N,
    ("GET", "/data-sources/{source_id}"): V,
    ("PATCH", "/data-sources/{source_id}"): N,
    ("DELETE", "/data-sources/{source_id}"): N,
    ("GET", "/formulations"): V,
    ("POST", "/formulations"): N,
    ("GET", "/formulations/{formulation_id}"): V,
    ("PUT", "/formulations/{formulation_id}"): N,
    ("DELETE", "/formulations/{formulation_id}"): N,
    ("GET", "/formulations/{formulation_id}/export"): V,
    ("GET", "/formulations/{formulation_id}/report"): V,
    ("GET", "/formulations/{formulation_id}/report.pdf"): V,
    ("GET", "/ingredients"): V,
    ("POST", "/ingredients"): N,
    ("GET", "/ingredients/export"): V,
    ("POST", "/ingredients/import"): N,
    ("GET", "/ingredients/import-template"): V,
    ("GET", "/ingredients/{ingredient_id}"): V,
    ("PATCH", "/ingredients/{ingredient_id}"): N,
    ("DELETE", "/ingredients/{ingredient_id}"): N,
    ("POST", "/ingredients/{ingredient_id}/deactivate"): N,
    ("POST", "/ingredients/{ingredient_id}/reactivate"): N,
    ("GET", "/ingredients/{ingredient_id}/nutrient-values"): V,
    ("POST", "/ingredients/{ingredient_id}/nutrient-values"): N,
    ("PATCH", "/ingredients/{ingredient_id}/nutrient-values/{value_id}"): N,
    ("DELETE", "/ingredients/{ingredient_id}/nutrient-values/{value_id}"): N,
    ("POST", "/ingredients/{ingredient_id}/nutrient-values/{value_id}/select"): N,
    ("GET", "/ingredients/{ingredient_id}/price-comparison"): V,
    ("GET", "/ingredients/{ingredient_id}/prices"): V,
    ("POST", "/ingredients/{ingredient_id}/prices"): N,
    ("GET", "/optimisations"): V,
    ("POST", "/optimisations"): N,
    ("GET", "/optimisations/{run_id}"): V,
    ("GET", "/optimisations/{run_id}/export"): V,
    ("POST", "/optimisations/{run_id}/save"): N,
    ("PATCH", "/prices/{price_id}"): N,
    ("DELETE", "/prices/{price_id}"): N,
    ("GET", "/specifications"): V,
    ("POST", "/specifications"): N,
    ("GET", "/specifications/{spec_id}"): V,
    ("PATCH", "/specifications/{spec_id}"): N,
    ("DELETE", "/specifications/{spec_id}"): N,
    ("POST", "/specifications/{spec_id}/copy"): N,
    ("PUT", "/specifications/{spec_id}/requirements/{nutrient_code}"): N,
    ("DELETE", "/specifications/{spec_id}/requirements/{nutrient_code}"): N,
    ("GET", "/suppliers"): V,
    ("POST", "/suppliers"): N,
    ("GET", "/suppliers/{supplier_id}"): V,
    ("PATCH", "/suppliers/{supplier_id}"): N,
    ("DELETE", "/suppliers/{supplier_id}"): N,
    ("POST", "/suppliers/{supplier_id}/deactivate"): N,
    ("GET", "/suppliers/{supplier_id}/prices"): V,
    ("POST", "/suppliers/{supplier_id}/reactivate"): N,
    ("GET", "/users"): A,
    ("POST", "/users"): A,
    ("GET", "/users/{user_id}"): A,
    ("PATCH", "/users/{user_id}"): A,
    ("POST", "/users/{user_id}/reset-password"): A,
    ("POST", "/users/{user_id}/unlock"): A,
    ("GET", "/users/{user_id}/sessions"): A,
    ("DELETE", "/users/{user_id}/sessions"): A,
    ("GET", "/account-requests"): A,
    ("POST", "/account-requests/{request_id}/approve"): A,
    ("POST", "/account-requests/{request_id}/reject"): A,
}
ROLES = (V, N, A)
SAFE = {"GET", "HEAD", "OPTIONS"}
ALL_ROUTES = sorted(ROUTE_ROLES)
CHANGING = [key for key, role in sorted(ROUTE_ROLES.items()) if role in (N, A)]


def _api_operations() -> set[tuple[str, str]]:
    """Every (method, path) the application really serves, from its own OpenAPI document."""
    prefix = "/api/v1"
    schema = app.openapi()
    return {
        (method.upper(), path.removeprefix(prefix))
        for path, operations in schema["paths"].items()
        for method in operations
    }


def _url(path: str) -> str:
    # Large enough never to exist, small enough to pass the id limit. Role checks come first.
    for name in ("source_id", "formulation_id", "ingredient_id", "value_id", "run_id"):
        path = path.replace("{" + name + "}", "987654321")
    for name in ("price_id", "spec_id", "supplier_id", "user_id"):
        path = path.replace("{" + name + "}", "987654321")
    return f"{API}{path.replace('{nutrient_code}', 'CP')}"


def _call(client: TestClient, method: str, path: str, **kwargs: Any) -> Any:
    if method in SAFE:
        return client.request(method, _url(path), **kwargs)
    return client.request(method, _url(path), json={}, **kwargs)


def _code(response: Any) -> str | None:
    body = response.json()
    return body["error"]["code"] if isinstance(body, dict) and "error" in body else None


@pytest.fixture
def anon(anon_client: TestClient) -> TestClient:
    anon_client.headers.update(CLIENT_HEADERS)
    return anon_client


# ---------------------------------------------------------------- every route has a role


def test_every_route_has_a_declared_role() -> None:
    served = _api_operations()
    declared = set(ROUTE_ROLES)
    assert served - declared == set(), "routes with no role named in ROUTE_ROLES"
    assert declared - served == set(), "ROUTE_ROLES names routes that no longer exist"


def test_the_public_lists_in_code_match_this_table() -> None:
    assert {k for k, v in ROUTE_ROLES.items() if v == PUBLIC} == access.PUBLIC_ROUTES
    assert {k for k, v in ROUTE_ROLES.items() if v == SIGNED_IN} == access.SIGNED_IN_ROUTES


def test_no_route_is_open_to_a_stranger_unless_it_is_public(anon: TestClient) -> None:
    open_routes = []
    for method, path in ALL_ROUTES:
        if ROUTE_ROLES[(method, path)] == PUBLIC:
            continue
        response = _call(anon, method, path)
        if response.status_code != 401 or _code(response) != "NOT_AUTHENTICATED":
            open_routes.append((method, path, response.status_code))
    assert open_routes == []


@pytest.mark.parametrize(("method", "path"), ALL_ROUTES, ids=[f"{m} {p}" for m, p in ALL_ROUTES])
def test_each_route_lets_in_exactly_the_roles_it_names(
    method: str,
    path: str,
    client_for_role: Callable[[str], TestClient],
) -> None:
    needed = ROUTE_ROLES[(method, path)]
    for role in ROLES:
        response = _call(client_for_role(role), method, path)
        if needed in (PUBLIC, SIGNED_IN) or ROLES.index(role) >= ROLES.index(needed):
            assert response.status_code not in (401, 403), (role, response.status_code)
        else:
            assert response.status_code == 403, (role, response.status_code)
            assert _code(response) == "FORBIDDEN"


# ------------------------------------------------------------------ what the roles may do


def _count(session: Session, table: str) -> int:
    return session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()


def test_a_viewer_reads_and_calculates_but_changes_nothing(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    viewer = client_for_role(V)
    assert viewer.get(f"{API}/ingredients").status_code == 200
    assert viewer.get(f"{API}/suppliers").status_code == 200
    assert viewer.get(f"{API}/settings").status_code == 200
    assert viewer.get(f"{API}/auth/me").json()["role"] == V
    # Calculators store nothing, so a viewer may use them (an empty request is a 422, not a 403).
    assert viewer.post(f"{API}/calculations/evaluate", json={}).status_code == 422

    before = _count(session, "suppliers")
    refused = viewer.post(f"{API}/suppliers", json={"name": "Nope Feeds"})
    assert refused.status_code == 403
    assert _count(session, "suppliers") == before


def test_a_nutritionist_changes_data_but_not_settings_or_people(
    client_for_role: Callable[[str], TestClient],
) -> None:
    nutritionist = client_for_role(N)
    created = nutritionist.post(f"{API}/suppliers", json={"name": "Zomba Feeds"})
    assert created.status_code == 201
    supplier = created.json()["id"]
    assert (
        nutritionist.patch(f"{API}/suppliers/{supplier}", json={"district": "Zomba"}).status_code
        == 200
    )
    assert nutritionist.delete(f"{API}/suppliers/{supplier}").status_code == 204
    refused = nutritionist.patch(f"{API}/settings", json={"decimal_places": 3})
    assert refused.status_code == 403


def test_an_administrator_may_change_the_settings(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    admin = client_for_role(A)
    assert admin.patch(f"{API}/settings", json={"decimal_places": 3}).status_code == 200
    assert admin.get(f"{API}/settings").json()["decimal_places"] == 3
    assert admin.post(f"{API}/suppliers", json={"name": "Admin Feeds"}).status_code == 201


def test_the_message_says_which_role_is_needed(
    client_for_role: Callable[[str], TestClient],
) -> None:
    body = client_for_role(V).post(f"{API}/suppliers", json={"name": "x"}).json()["error"]
    assert body["code"] == "FORBIDDEN"
    assert "nutritionist" in body["message"] and "viewer" in body["message"]
    assert body["request_id"]


def test_an_unknown_role_gets_nothing() -> None:
    assert access.has_role("admin", "viewer")
    assert access.has_role("viewer", "viewer")
    assert not access.has_role("viewer", "nutritionist")
    assert not access.has_role("superuser", "viewer")
    assert not access.has_role("admin", "superuser")
    with pytest.raises(ValueError, match="Unknown role"):
        access.require_role("superuser")


# ---------------------------------------------------------------- sessions and the checks


def test_a_deactivated_person_loses_access_at_once(anon: TestClient, session: Session) -> None:
    user = make_user(session, "gone", role=N)
    assert sign_in(anon, "gone").status_code == 200
    assert anon.get(f"{API}/suppliers").status_code == 200
    user.is_active = False
    session.commit()
    assert anon.get(f"{API}/suppliers").status_code == 401


def test_after_signing_out_the_old_cookie_opens_nothing(anon: TestClient, session: Session) -> None:
    make_user(session, "amina", role=N)
    cookie = sign_in(anon, "amina").cookies["feedform_session"]
    assert anon.post(f"{API}/auth/logout").status_code == 204
    anon.cookies.set("feedform_session", cookie, path="/api")
    assert anon.get(f"{API}/suppliers").status_code == 401
    assert anon.post(f"{API}/suppliers", json={"name": "x"}).status_code == 401


def test_a_forged_cookie_opens_nothing(anon: TestClient) -> None:
    anon.cookies.set("feedform_session", "not-a-real-token", path="/api")
    assert anon.get(f"{API}/ingredients").status_code == 401


def test_a_stranger_is_asked_to_sign_in_before_a_bad_body_is_looked_at(anon: TestClient) -> None:
    # A well-formed request with nonsense fields is a 401, not a 422 that would describe the form.
    response = anon.post(f"{API}/suppliers", json={"not": "a supplier"})
    assert response.status_code == 401
    assert "name" not in response.text


# -------------------------------------------------------------- temporary password (must change)


@pytest.fixture
def temporary(anon: TestClient, session: Session) -> TestClient:
    make_user(session, "newbie", role=A, must_change_password=True)
    assert sign_in(anon, "newbie").status_code == 200
    return anon


@pytest.mark.parametrize(
    ("method", "path"), CHANGING[:6] + [("GET", "/ingredients"), ("GET", "/settings")]
)
def test_a_temporary_password_blocks_everything_but_changing_it(
    method: str, path: str, temporary: TestClient
) -> None:
    response = _call(temporary, method, path)
    assert response.status_code == 403
    assert _code(response) == "PASSWORD_CHANGE_REQUIRED"


def test_a_person_with_a_temporary_password_can_still_see_who_they_are_and_sign_out(
    temporary: TestClient,
) -> None:
    me = temporary.get(f"{API}/auth/me")
    assert me.status_code == 200 and me.json()["must_change_password"] is True
    assert temporary.post(f"{API}/auth/logout").status_code == 204


def test_changing_the_temporary_password_opens_the_application(temporary: TestClient) -> None:
    done = temporary.post(
        f"{API}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": "a brand new password"},
    )
    assert done.status_code == 204
    assert temporary.get(f"{API}/ingredients").status_code == 200


# ----------------------------------------------------------------------- the client header


@pytest.mark.parametrize(
    ("method", "path"), [k for k in CHANGING if k[0] != "GET"][:12], ids=lambda v: str(v)
)
def test_a_change_without_the_client_header_is_refused_even_when_signed_in(
    method: str, path: str, client: TestClient, session: Session
) -> None:
    del client.headers["X-FeedForm-Client"]
    response = _call(client, method, path)
    assert response.status_code == 403
    assert _code(response) == "CLIENT_HEADER_MISSING"


def test_a_wrong_header_value_does_not_count(client: TestClient, session: Session) -> None:
    before = _count(session, "suppliers")
    for value in ("0", "true", "", "1 "):
        response = client.post(
            f"{API}/suppliers", json={"name": "Forged"}, headers={"X-FeedForm-Client": value}
        )
        assert response.status_code == 403, value
    assert _count(session, "suppliers") == before


def test_the_header_is_checked_before_the_login(anon_client: TestClient) -> None:
    response = anon_client.post(f"{API}/auth/login", json={"username": "a", "password": "b"})
    assert response.status_code == 403 and _code(response) == "CLIENT_HEADER_MISSING"
    response = anon_client.post(f"{API}/suppliers", json={"name": "x"})
    assert response.status_code == 403 and _code(response) == "CLIENT_HEADER_MISSING"


def test_reading_needs_no_header(client: TestClient) -> None:
    del client.headers["X-FeedForm-Client"]
    assert client.get(f"{API}/ingredients").status_code == 200
    assert client.get(f"{API}/health").status_code == 200


def test_a_refused_request_changed_nothing_and_left_no_audit_event(
    client: TestClient, session: Session
) -> None:
    del client.headers["X-FeedForm-Client"]
    client.post(f"{API}/suppliers", json={"name": "Never"})
    assert _count(session, "suppliers") == 0
    assert audit(session, "data_changed") == []


def test_the_browser_may_send_the_header_and_cookies_from_the_development_server(
    anon_client: TestClient,
) -> None:
    origin = Settings().cors_origin_list[0]
    preflight = anon_client.options(
        f"{API}/suppliers",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-feedform-client",
        },
    )
    assert preflight.status_code == 200
    assert "x-feedform-client" in preflight.headers["access-control-allow-headers"].lower()
    assert preflight.headers["access-control-allow-credentials"] == "true"
    assert preflight.headers["access-control-allow-origin"] == origin


def test_cookies_are_not_allowed_from_any_origin() -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(cors_origins="http://localhost:5173, *")


# ------------------------------------------------------------------------------- the audit


def _events(session: Session) -> list[dict[str, Any]]:
    rows = session.execute(
        text(
            "SELECT user_id, username, method, path, status_code, request_id, ip_address, detail "
            "FROM audit_events WHERE event = 'data_changed' ORDER BY id"
        )
    ).mappings()
    return [dict(r) for r in rows]


def test_a_successful_change_is_recorded_with_who_how_and_where(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    nutritionist = client_for_role(N)
    user_id = session.execute(
        text("SELECT id FROM users WHERE username='test.nutritionist'")
    ).scalar_one()
    response = nutritionist.post(
        f"{API}/suppliers", json={"name": "Audited"}, headers={"X-Request-ID": "trace-me-1"}
    )
    assert response.status_code == 201
    supplier = response.json()["id"]
    assert response.headers["x-request-id"] == "trace-me-1"

    (event,) = _events(session)
    assert event["user_id"] == user_id
    assert event["username"] == "test.nutritionist"
    assert (event["method"], event["path"], event["status_code"]) == (
        "POST",
        f"{API}/suppliers",
        201,
    )
    assert event["request_id"] == "trace-me-1"
    assert event["ip_address"] == "testclient"
    assert event["detail"] == {"route": "/suppliers"}

    nutritionist.delete(f"{API}/suppliers/{supplier}")
    deleted = _events(session)[-1]
    assert (deleted["method"], deleted["path"], deleted["status_code"]) == (
        "DELETE",
        f"{API}/suppliers/{supplier}",
        204,
    )
    assert deleted["detail"] == {"route": "/suppliers/{supplier_id}"}


def test_an_administrator_changing_settings_is_recorded(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    client_for_role(A).patch(f"{API}/settings", json={"decimal_places": 4})
    (event,) = _events(session)
    assert (event["username"], event["method"], event["status_code"]) == (
        "test.admin",
        "PATCH",
        200,
    )


def test_only_successful_changes_are_recorded(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    nutritionist = client_for_role(N)
    viewer = client_for_role(V)
    assert nutritionist.post(f"{API}/suppliers", json={}).status_code == 422  # invalid
    assert nutritionist.delete(f"{API}/suppliers/987654321").status_code == 404  # missing
    assert viewer.post(f"{API}/suppliers", json={"name": "x"}).status_code == 403  # not allowed
    assert nutritionist.get(f"{API}/suppliers").status_code == 200  # a read
    assert viewer.post(f"{API}/calculations/evaluate", json={}).status_code == 422
    assert _events(session) == []


def test_a_calculator_run_by_a_viewer_is_not_a_change_of_data(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    client_for_role(V).post(f"{API}/calculations/pearson-square", json={})
    assert _events(session) == []


def test_logins_and_changes_are_told_apart(
    client_for_role: Callable[[str], TestClient], session: Session
) -> None:
    client_for_role(N).post(f"{API}/suppliers", json={"name": "Both"})
    assert [e["event"] for e in audit(session)] == ["user_created", "login", "data_changed"]


def test_a_failure_to_write_the_audit_does_not_undo_or_hide_the_change(
    client_for_role: Callable[[str], TestClient],
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("audit table unavailable")

    nutritionist = client_for_role(N)
    monkeypatch.setattr(audit_service, "record_data_change", broken)
    with caplog.at_level(logging.ERROR, logger="feedform.request"):
        response = nutritionist.post(f"{API}/suppliers", json={"name": "Saved anyway"})
    assert response.status_code == 201
    assert _count(session, "suppliers") == 1
    assert any("Audit trail write failed" in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------------------- open_session


def test_open_session_uses_an_override_and_closes_a_generator_one() -> None:
    from app.db.session import get_db

    closed: list[bool] = []

    def generator() -> Iterator[str]:
        try:
            yield "a session"
        finally:
            closed.append(True)

    opened: Any
    with open_session({get_db: generator}) as opened:
        assert opened == "a session"
        assert closed == []
    assert closed == [True]

    shared: Any
    with open_session({get_db: lambda: "the shared one"}) as shared:
        assert shared == "the shared one"
