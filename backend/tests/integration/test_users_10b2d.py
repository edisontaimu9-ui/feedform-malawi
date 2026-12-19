"""Phase 10B2d: user administration and the audit API. Design: docs/AUTHENTICATION.md.

Who may call these routes is checked for every route in test_access_10b2c.py; this file checks
what they do. The `client` fixture is the signed-in administrator "test.admin".
"""

from collections.abc import Callable, Iterator
from contextlib import ExitStack
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models.auth import AuditEvent, User
from app.main import app
from tests.auth_helpers import CLIENT_HEADERS, PASSWORD, audit, make_user, sign_in
from tests.factories import API

NEW_PASSWORD = "a temporary password"
N, A = "nutritionist", "admin"


@pytest.fixture
def browser(client: TestClient) -> Iterator[Callable[[], TestClient]]:
    """Another person's browser: its own cookie jar, the same application and database."""
    with ExitStack() as stack:

        def make() -> TestClient:
            other = stack.enter_context(TestClient(app, raise_server_exceptions=False))
            other.headers.update(CLIENT_HEADERS)
            return other

        yield make


def _id(session: Session, username: str) -> int:
    return session.execute(select(User.id).where(User.username == username)).scalar_one()


def _assert_no_secrets(body: dict, text: str) -> None:
    """No password, no hash, no hash parameters: only the flags and dates about passwords."""
    assert not {"password", "password_hash", "hash"} & set(body)
    assert NEW_PASSWORD not in text and "scrypt" not in text


def _create(client: TestClient, username: str = "newbie", **overrides: object) -> dict:
    body = {
        "username": username,
        "display_name": username.title(),
        "password": NEW_PASSWORD,
        "role": N,
    } | overrides
    response = client.post(f"{API}/users", json=body)
    assert response.status_code == 201, response.text
    return response.json()


# ------------------------------------------------------------------------------ creating


def test_an_administrator_creates_an_account_with_a_temporary_password(
    client: TestClient, session: Session
) -> None:
    response = client.post(
        f"{API}/users",
        json={
            "username": "  Amina ",
            "display_name": " Amina Banda ",
            "password": NEW_PASSWORD,
            "role": "viewer",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "amina"
    assert body["display_name"] == "Amina Banda"
    assert body["role"] == "viewer"
    assert body["is_active"] is True
    assert body["must_change_password"] is True
    assert body["is_locked"] is False
    assert response.headers["Location"] == f"/users/{body['id']}"
    _assert_no_secrets(body, response.text)

    created = audit(session, "user_created")
    assert created[-1]["username"] == "amina"
    assert created[-1]["detail"] == {
        "role": "viewer",
        "created_by": _id(session, "test.admin"),
    }


def test_a_new_person_must_change_the_temporary_password_before_anything_else(
    client: TestClient, browser: Callable[[], TestClient]
) -> None:
    _create(client, "amina")
    amina = browser()
    assert sign_in(amina, "amina", NEW_PASSWORD).status_code == 200
    blocked = amina.get(f"{API}/ingredients")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"
    changed = amina.post(
        f"{API}/auth/change-password",
        json={"current_password": NEW_PASSWORD, "new_password": "my very own password"},
    )
    assert changed.status_code == 204
    assert amina.get(f"{API}/ingredients").status_code == 200


def test_the_temporary_password_is_never_written_to_the_audit_trail(
    client: TestClient, session: Session
) -> None:
    made = _create(client, "amina", password="never to be logged 1")
    assert (
        client.post(
            f"{API}/users/{made['id']}/reset-password", json={"password": "never to be logged 2"}
        ).status_code
        == 200
    )
    dump = str(session.execute(text("SELECT * FROM audit_events")).all())
    assert "never to be logged" not in dump


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"username": "ab"}, "username"),
        ({"username": "has space"}, "username"),
        ({"username": "Ünïcode"}, "username"),
        ({"display_name": "   "}, "display_name"),
        ({"password": "short"}, "password"),
        ({"password": "newbie"}, "password"),
        ({"password": "password1234"}, "password"),
        ({"role": "owner"}, "role"),
    ],
)
def test_a_bad_new_account_is_refused_and_nothing_is_created(
    overrides: dict, field: str, client: TestClient, session: Session
) -> None:
    before = session.execute(text("SELECT count(*) FROM users")).scalar_one()
    body = {
        "username": "newbie",
        "display_name": "Newbie",
        "password": NEW_PASSWORD,
        "role": N,
    } | overrides
    response = client.post(f"{API}/users", json=body)
    assert response.status_code == 422
    assert any(field in str(d["field"]) for d in response.json()["error"]["details"])
    assert session.execute(text("SELECT count(*) FROM users")).scalar_one() == before


def test_a_username_can_only_be_used_once_whatever_its_case(client: TestClient) -> None:
    _create(client, "amina")
    again = client.post(
        f"{API}/users",
        json={"username": "AMINA", "display_name": "x", "password": NEW_PASSWORD, "role": N},
    )
    assert again.status_code == 409


def test_unknown_fields_are_refused(client: TestClient) -> None:
    response = client.post(
        f"{API}/users",
        json={
            "username": "amina",
            "display_name": "Amina",
            "password": NEW_PASSWORD,
            "role": N,
            "must_change_password": False,
        },
    )
    assert response.status_code == 422


# -------------------------------------------------------------------------------- reading


def test_the_list_pages_and_never_shows_a_password_hash(
    client: TestClient, session: Session
) -> None:
    for name in ("amina", "binti", "chikondi", "dalitso", "esther"):
        make_user(session, name, role="viewer")
    page = client.get(f"{API}/users", params={"page_size": 2, "page": 2}).json()
    assert page["total"] == 6 and page["page"] == 2 and page["page_size"] == 2
    assert [u["username"] for u in page["items"]] == ["chikondi", "dalitso"]
    everyone = client.get(f"{API}/users", params={"page_size": 50}).json()
    names = [u["username"] for u in everyone["items"]]
    assert names == sorted(names)
    assert all("password_hash" not in u and "password" not in u for u in everyone["items"])
    assert "scrypt" not in str(everyone)


def test_the_list_can_be_filtered_by_search_role_and_status(
    client: TestClient, session: Session
) -> None:
    make_user(session, "amina", role="viewer")
    make_user(session, "binti", role=N)
    make_user(session, "chikondi", role=N, active=False)

    def names(**params: object) -> list[str]:
        body = client.get(f"{API}/users", params=params).json()
        return sorted(u["username"] for u in body["items"])

    assert names(q="AMIN") == ["amina"]
    assert names(role=N) == ["binti", "chikondi"]
    assert names(status="inactive") == ["chikondi"]
    assert names(status="active", role=N) == ["binti"]
    assert names(status="all", role=N) == ["binti", "chikondi"]
    assert client.get(f"{API}/users", params={"role": "owner"}).status_code == 422
    assert client.get(f"{API}/users", params={"status": "gone"}).status_code == 422


def test_searching_takes_percent_and_underscore_literally(
    client: TestClient, session: Session
) -> None:
    _create(client, "amina", display_name="Fifty % Feeds")
    _create(client, "binti", display_name="Fifty Feeds")
    _create(client, "a_b.user")
    _create(client, "axb.user")

    def found(q: str) -> list[str]:
        return sorted(
            u["username"] for u in client.get(f"{API}/users", params={"q": q}).json()["items"]
        )

    assert found("%") == ["amina"]
    assert found("a_b") == ["a_b.user"]


def test_one_account_can_be_read_and_a_missing_one_is_a_404(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, "amina", role="viewer")
    body = client.get(f"{API}/users/{user.id}").json()
    assert body["username"] == "amina" and body["role"] == "viewer"
    assert client.get(f"{API}/users/987654321").status_code == 404
    assert client.get(f"{API}/users/0").status_code == 422
    assert client.get(f"{API}/users/99999999999").status_code == 422


# ------------------------------------------------------------------------------- updating


def test_changing_a_name_and_a_role_is_audited_with_before_and_after(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, "amina", role="viewer")
    response = client.patch(
        f"{API}/users/{user.id}", json={"display_name": "  Amina B.  ", "role": N}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["display_name"] == "Amina B." and body["role"] == N
    event = audit(session, "user_updated")[-1]
    assert event["username"] == "amina"
    assert event["detail"]["by"] == _id(session, "test.admin")
    assert event["detail"]["changes"] == {
        "display_name": {"from": "Amina", "to": "Amina B."},
        "role": {"from": "viewer", "to": N},
    }


def test_a_change_that_changes_nothing_writes_nothing(client: TestClient, session: Session) -> None:
    user = make_user(session, "amina", role="viewer")
    response = client.patch(f"{API}/users/{user.id}", json={"role": "viewer"})
    assert response.status_code == 200
    assert audit(session, "user_updated") == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"role": None},
        {"display_name": None},
        {"is_active": None},
        {"username": "someone.else"},
        {"role": "owner"},
        {"is_active": "maybe"},
        {"display_name": ""},
    ],
)
def test_a_bad_update_is_refused(body: dict, client: TestClient, session: Session) -> None:
    user = make_user(session, "amina", role="viewer")
    assert client.patch(f"{API}/users/{user.id}", json=body).status_code == 422


def test_a_blank_display_name_is_refused(client: TestClient, session: Session) -> None:
    user = make_user(session, "amina", role="viewer")
    response = client.patch(f"{API}/users/{user.id}", json={"display_name": "   "})
    assert response.status_code == 422
    assert client.get(f"{API}/users/{user.id}").json()["display_name"] == "Amina"


def test_updating_a_missing_account_is_a_404(client: TestClient) -> None:
    assert client.patch(f"{API}/users/987654321", json={"role": N}).status_code == 404


def test_a_new_role_applies_at_once_without_signing_in_again(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    amina = browser()
    assert sign_in(amina, "amina").status_code == 200
    assert amina.get(f"{API}/users").status_code == 403
    assert client.patch(f"{API}/users/{user.id}", json={"role": A}).status_code == 200
    assert amina.get(f"{API}/users").status_code == 200
    assert client.patch(f"{API}/users/{user.id}", json={"role": "viewer"}).status_code == 200
    assert amina.post(f"{API}/suppliers", json={"name": "Now Refused"}).status_code == 403
    assert amina.get(f"{API}/suppliers").status_code == 200


def test_deactivating_ends_every_sign_in_and_stops_new_ones(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    phone, laptop = browser(), browser()
    assert sign_in(phone, "amina").status_code == 200
    assert sign_in(laptop, "amina").status_code == 200

    assert client.patch(f"{API}/users/{user.id}", json={"is_active": False}).status_code == 200
    assert phone.get(f"{API}/suppliers").status_code == 401
    assert laptop.get(f"{API}/suppliers").status_code == 401
    assert sign_in(browser(), "amina").status_code == 401
    live = session.execute(
        text("SELECT count(*) FROM user_sessions WHERE user_id = :u AND revoked_at IS NULL"),
        {"u": user.id},
    ).scalar_one()
    assert live == 0
    assert audit(session, "user_updated")[-1]["detail"]["sessions_revoked"] == 2

    assert client.patch(f"{API}/users/{user.id}", json={"is_active": True}).status_code == 200
    assert sign_in(browser(), "amina").status_code == 200


def test_the_change_is_also_listed_as_a_data_change_with_the_route_not_the_body(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, "amina", role="viewer")
    client.patch(f"{API}/users/{user.id}", json={"role": N})
    changed = audit(session, "data_changed")[-1]
    assert changed["username"] == "test.admin"
    assert changed["detail"] == {"route": "/users/{user_id}"}


# ----------------------------------------------------------------- the last administrator


def test_the_only_administrator_cannot_be_demoted_or_deactivated(
    client: TestClient, session: Session
) -> None:
    me = _id(session, "test.admin")
    for body in ({"role": N}, {"is_active": False}, {"role": "viewer", "is_active": False}):
        response = client.patch(f"{API}/users/{me}", json=body)
        assert response.status_code == 409, body
        assert "last active administrator" in response.json()["error"]["message"]
    assert client.get(f"{API}/auth/me").json()["role"] == A
    assert client.patch(f"{API}/users/{me}", json={"display_name": "Chief"}).status_code == 200


def test_with_a_second_administrator_one_may_step_down_but_not_the_last(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    second = make_user(session, "second", role=A)
    me = _id(session, "test.admin")
    assert client.patch(f"{API}/users/{me}", json={"role": N}).status_code == 200
    # "test.admin" is a nutritionist now, so only "second" can still run the accounts ...
    assert client.get(f"{API}/users").status_code == 403
    successor = browser()
    assert sign_in(successor, "second").status_code == 200
    assert successor.get(f"{API}/users").status_code == 200
    # ... and "second" is now the last one, so cannot step down.
    assert successor.patch(f"{API}/users/{second.id}", json={"role": N}).status_code == 409


def test_an_inactive_administrator_does_not_count(client: TestClient, session: Session) -> None:
    make_user(session, "second", role=A, active=False)
    me = _id(session, "test.admin")
    assert client.patch(f"{API}/users/{me}", json={"role": N}).status_code == 409


def test_two_administrators_cannot_both_be_removed(client: TestClient, session: Session) -> None:
    second = make_user(session, "second", role=A)
    me = _id(session, "test.admin")
    assert client.patch(f"{API}/users/{second.id}", json={"is_active": False}).status_code == 200
    assert client.patch(f"{API}/users/{me}", json={"is_active": False}).status_code == 409
    assert client.patch(f"{API}/users/{second.id}", json={"is_active": True}).status_code == 200
    assert client.patch(f"{API}/users/{me}", json={"is_active": False}).status_code == 200


# ------------------------------------------------------------------------ password reset


def test_a_reset_gives_a_temporary_password_and_ends_old_sign_ins(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    amina = browser()
    assert sign_in(amina, "amina").status_code == 200

    response = client.post(f"{API}/users/{user.id}/reset-password", json={"password": NEW_PASSWORD})
    assert response.status_code == 200
    assert response.json()["must_change_password"] is True
    _assert_no_secrets(response.json(), response.text)

    assert amina.get(f"{API}/suppliers").status_code == 401
    assert sign_in(browser(), "amina", PASSWORD).status_code == 401
    fresh = browser()
    assert sign_in(fresh, "amina", NEW_PASSWORD).status_code == 200
    assert fresh.get(f"{API}/suppliers").json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    event = audit(session, "password_reset")[-1]
    assert event["username"] == "amina"
    assert event["detail"] == {"by": _id(session, "test.admin"), "sessions_revoked": 1}


def test_a_reset_lifts_a_lock(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    for _ in range(5):
        sign_in(browser(), "amina", "wrong password here")
    assert sign_in(browser(), "amina").status_code == 423
    assert client.get(f"{API}/users/{user.id}").json()["is_locked"] is True

    client.post(f"{API}/users/{user.id}/reset-password", json={"password": NEW_PASSWORD})
    body = client.get(f"{API}/users/{user.id}").json()
    assert body["is_locked"] is False and body["locked_until"] is None
    assert sign_in(browser(), "amina", NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize("password", ["short", "amina", "password1234", ""])
def test_a_reset_must_meet_the_password_rules(
    password: str,
    client: TestClient,
    session: Session,
    browser: Callable[[], TestClient],
) -> None:
    user = make_user(session, "amina", role=N)
    response = client.post(f"{API}/users/{user.id}/reset-password", json={"password": password})
    assert response.status_code == 422
    # Nothing changed: the old password still works, and no event was written.
    assert audit(session, "password_reset") == []
    assert sign_in(browser(), "amina", PASSWORD).status_code == 200


def test_an_administrator_cannot_reset_their_own_password_this_way(
    client: TestClient, session: Session
) -> None:
    me = _id(session, "test.admin")
    response = client.post(f"{API}/users/{me}/reset-password", json={"password": NEW_PASSWORD})
    assert response.status_code == 422
    assert client.get(f"{API}/auth/me").status_code == 200


def test_resetting_a_missing_account_is_a_404(client: TestClient) -> None:
    response = client.post(f"{API}/users/987654321/reset-password", json={"password": NEW_PASSWORD})
    assert response.status_code == 404


# ----------------------------------------------------------------------------- unlocking


def test_an_administrator_can_unlock_a_locked_account(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    for _ in range(5):
        sign_in(browser(), "amina", "wrong password here")
    assert sign_in(browser(), "amina").status_code == 423

    response = client.post(f"{API}/users/{user.id}/unlock")
    assert response.status_code == 200
    assert response.json()["is_locked"] is False
    assert sign_in(browser(), "amina").status_code == 200
    event = audit(session, "account_unlocked")[-1]
    assert event["username"] == "amina"
    assert event["detail"] == {"by": _id(session, "test.admin"), "was_locked": True}


def test_unlocking_clears_a_partial_count_of_wrong_passwords(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    for _ in range(4):
        sign_in(browser(), "amina", "wrong password here")
    client.post(f"{API}/users/{user.id}/unlock")
    # Four more wrong ones would have locked it had the first four still counted.
    for _ in range(4):
        sign_in(browser(), "amina", "wrong password here")
    assert sign_in(browser(), "amina").status_code == 200
    assert audit(session, "account_unlocked")[-1]["detail"]["was_locked"] is False


def test_unlocking_an_account_that_is_not_locked_changes_and_writes_nothing(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, "amina", role=N)
    assert client.post(f"{API}/users/{user.id}/unlock").status_code == 200
    assert audit(session, "account_unlocked") == []
    assert client.post(f"{API}/users/987654321/unlock").status_code == 404


# ------------------------------------------------------------------------------- sessions


def test_the_sign_ins_of_a_person_are_listed_without_any_token(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    for _ in range(2):
        assert sign_in(browser(), "amina").status_code == 200
    rows = client.get(f"{API}/users/{user.id}/sessions").json()
    assert len(rows) == 2
    assert [r["id"] for r in rows] == sorted((r["id"] for r in rows), reverse=True)
    assert all(r["is_active"] and r["revoked_at"] is None for r in rows)
    assert all(r["ip_address"] for r in rows)
    assert not ({"token", "token_hash"} & set(rows[0]))
    assert "token" not in client.get(f"{API}/users/{user.id}/sessions").text
    assert client.get(f"{API}/users/987654321/sessions").status_code == 404


def test_a_session_that_has_gone_idle_is_listed_as_not_active(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    sign_in(browser(), "amina")
    session.execute(
        text(
            "UPDATE user_sessions SET last_seen_at = now() - interval '9 hours' WHERE user_id = :u"
        ),
        {"u": user.id},
    )
    rows = client.get(f"{API}/users/{user.id}/sessions").json()
    assert [r["is_active"] for r in rows] == [False]


def test_signing_a_person_out_everywhere(
    client: TestClient, session: Session, browser: Callable[[], TestClient]
) -> None:
    user = make_user(session, "amina", role=N)
    phone, laptop = browser(), browser()
    sign_in(phone, "amina")
    sign_in(laptop, "amina")

    assert client.delete(f"{API}/users/{user.id}/sessions").status_code == 204
    assert phone.get(f"{API}/suppliers").status_code == 401
    assert laptop.get(f"{API}/suppliers").status_code == 401
    rows = client.get(f"{API}/users/{user.id}/sessions").json()
    assert all(r["revoked_at"] and not r["is_active"] for r in rows)
    assert audit(session, "sessions_revoked")[-1]["detail"] == {
        "by": _id(session, "test.admin"),
        "count": 2,
    }
    # The person may sign in again: this ends sign-ins, it does not lock the account.
    assert sign_in(browser(), "amina").status_code == 200


def test_signing_out_a_person_with_no_sign_ins_writes_nothing(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, "amina", role=N)
    assert client.delete(f"{API}/users/{user.id}/sessions").status_code == 204
    assert audit(session, "sessions_revoked") == []
    assert client.delete(f"{API}/users/987654321/sessions").status_code == 404


# ------------------------------------------------------------------------------ audit trail


def _add_event(
    session: Session, when: str, event: str = "probe", user_id: int | None = None
) -> None:
    session.add(
        AuditEvent(
            created_at=datetime.fromisoformat(when).replace(tzinfo=UTC),
            event=event,
            user_id=user_id,
            username=None,
        )
    )
    session.commit()


def test_the_audit_trail_is_newest_first_and_pages(client: TestClient, session: Session) -> None:
    for day in ("2026-01-01T10:00:00", "2026-01-02T10:00:00", "2026-01-03T10:00:00"):
        _add_event(session, day)
    body = client.get(f"{API}/audit-events", params={"event": "probe", "page_size": 2}).json()
    assert body["total"] == 3 and body["page_size"] == 2
    assert [e["created_at"][:10] for e in body["items"]] == ["2026-01-03", "2026-01-02"]
    second = client.get(
        f"{API}/audit-events", params={"event": "probe", "page_size": 2, "page": 2}
    ).json()
    assert [e["created_at"][:10] for e in second["items"]] == ["2026-01-01"]
    everything = client.get(f"{API}/audit-events", params={"page_size": 200}).json()["items"]
    stamps = [e["created_at"] for e in everything]
    assert stamps == sorted(stamps, reverse=True)


def test_the_audit_trail_shows_what_each_event_holds(client: TestClient, session: Session) -> None:
    _create(client, "amina")
    item = client.get(f"{API}/audit-events", params={"event": "user_created"}).json()["items"][0]
    assert set(item) == {
        "id", "created_at", "user_id", "username", "event", "method", "path",
        "status_code", "request_id", "ip_address", "detail",
    }  # fmt: skip
    assert item["username"] == "amina"
    assert item["detail"]["role"] == N


def test_the_audit_trail_can_be_filtered_by_person_event_and_day(
    client: TestClient, session: Session
) -> None:
    amina = make_user(session, "amina", role=N)
    binti = make_user(session, "binti", role=N)
    _add_event(session, "2026-03-09T23:59:59", "probe", amina.id)
    _add_event(session, "2026-03-10T00:00:00", "probe", amina.id)
    _add_event(session, "2026-03-10T12:00:00", "other", binti.id)
    _add_event(session, "2026-03-11T23:59:59", "probe", binti.id)
    _add_event(session, "2026-03-12T00:00:00", "probe", binti.id)

    def days(**params: object) -> list[str]:
        items = client.get(f"{API}/audit-events", params=params | {"page_size": 200}).json()
        return [e["created_at"][:19] for e in items["items"] if e["event"] in ("probe", "other")]

    assert days(user_id=binti.id) == [
        "2026-03-12T00:00:00",
        "2026-03-11T23:59:59",
        "2026-03-10T12:00:00",
    ]
    assert days(event="other") == ["2026-03-10T12:00:00"]
    # Both ends of the range are whole days and both are included.
    assert days(date_from="2026-03-10", date_to="2026-03-11") == [
        "2026-03-11T23:59:59",
        "2026-03-10T12:00:00",
        "2026-03-10T00:00:00",
    ]
    assert days(date_from="2026-03-12") == ["2026-03-12T00:00:00"]
    assert days(date_to="2026-03-09") == ["2026-03-09T23:59:59"]
    assert days(user_id=amina.id, event="probe", date_from="2026-03-10") == ["2026-03-10T00:00:00"]


def test_a_backwards_date_range_and_odd_filters_are_refused(client: TestClient) -> None:
    backwards = client.get(
        f"{API}/audit-events", params={"date_from": "2026-03-11", "date_to": "2026-03-10"}
    )
    assert backwards.status_code == 422
    assert client.get(f"{API}/audit-events", params={"date_from": "yesterday"}).status_code == 422
    assert client.get(f"{API}/audit-events", params={"user_id": 0}).status_code == 422
    assert client.get(f"{API}/audit-events", params={"event": "x" * 41}).status_code == 422
    assert client.get(f"{API}/audit-events", params={"page_size": 201}).status_code == 422


def test_the_audit_trail_cannot_be_changed_through_the_api(
    client: TestClient, session: Session
) -> None:
    _add_event(session, "2026-01-01T10:00:00")
    before = session.execute(text("SELECT count(*) FROM audit_events")).scalar_one()
    for method in ("post", "put", "patch", "delete"):
        response = getattr(client, method)(f"{API}/audit-events")
        assert response.status_code == 405, method
    assert client.delete(f"{API}/audit-events/1").status_code in (404, 405)
    assert session.execute(text("SELECT count(*) FROM audit_events")).scalar_one() == before


def test_everything_an_administrator_does_to_an_account_can_be_found_by_person(
    client: TestClient, session: Session
) -> None:
    made = _create(client, "amina")
    client.patch(f"{API}/users/{made['id']}", json={"role": "viewer"})
    client.post(f"{API}/users/{made['id']}/reset-password", json={"password": "another temp one"})
    events = client.get(
        f"{API}/audit-events", params={"user_id": made["id"], "page_size": 200}
    ).json()["items"]
    assert [e["event"] for e in events] == ["password_reset", "user_updated", "user_created"]
