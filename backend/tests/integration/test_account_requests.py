"""Asking for an account and an administrator deciding. Design: docs/AUTHENTICATION.md.

Who may call which route is checked for every route in test_access_10b2c.py; this file checks what
they do. The `client` fixture is the signed-in administrator "test.admin"; `anon` is a stranger.
All names and passwords are invented.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models.auth import AccountRequest, User
from app.services import account_request_service
from tests.auth_helpers import CLIENT_HEADERS, PASSWORD, audit, make_user, sign_in
from tests.factories import API

CHOSEN = "my own long password"


@pytest.fixture
def anon(anon_client: TestClient) -> Iterator[TestClient]:
    anon_client.headers.update(CLIENT_HEADERS)
    yield anon_client


def _ask(anon: TestClient, username: str = "zuza", **overrides: object):  # type: ignore[no-untyped-def]
    body = {"username": username, "display_name": "Zuza Phiri", "password": CHOSEN} | overrides
    return anon.post(f"{API}/auth/register", json=body)


def _request_id(session: Session, username: str) -> int:
    return session.execute(
        select(AccountRequest.id).where(AccountRequest.username == username)
    ).scalar_one()


def _count_users(session: Session, username: str) -> int:
    return len(session.execute(select(User.id).where(User.username == username)).all())


# ------------------------------------------------------------------------------ asking


def test_asking_records_a_request_and_creates_no_account(
    anon: TestClient, session: Session
) -> None:
    response = _ask(anon, "  Zuza ")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert "administrator must approve" in body["message"]
    assert CHOSEN not in response.text

    row = session.execute(select(AccountRequest)).scalar_one()
    assert (row.username, row.display_name, row.status) == ("zuza", "Zuza Phiri", "pending")
    assert row.password_hash is not None and CHOSEN not in row.password_hash
    assert row.decided_at is None and row.decided_role is None
    assert _count_users(session, "zuza") == 0
    # Nothing can sign in while the request waits, and the refusal says nothing about the request.
    refused = sign_in(anon, "zuza", CHOSEN)
    assert refused.status_code == 401
    assert refused.json()["error"]["message"] == "Username or password is incorrect"
    events = audit(session, "account_requested")
    assert [e["username"] for e in events] == ["zuza"]
    assert CHOSEN not in str(events)


def test_asking_needs_the_client_header(anon_client: TestClient, session: Session) -> None:
    response = anon_client.post(
        f"{API}/auth/register",
        json={"username": "zuza", "display_name": "Zuza", "password": CHOSEN},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CLIENT_HEADER_MISSING"
    assert session.execute(select(AccountRequest.id)).first() is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"username": "ab"},
        {"username": "bad name!"},
        {"username": "x" * 61},
        {"display_name": "   "},
        {"password": "short"},
        {"username": "a-long-username", "password": "a-long-username"},
        {"password": "malawimalawi"},
    ],
)
def test_a_bad_request_is_refused_and_stores_nothing(
    anon: TestClient, session: Session, overrides: dict[str, object]
) -> None:
    body = {"username": "zuza", "display_name": "Zuza Phiri", "password": CHOSEN} | overrides
    response = anon.post(f"{API}/auth/register", json=body)
    assert response.status_code == 422, response.text
    assert session.execute(select(AccountRequest.id)).first() is None


def test_nobody_can_ask_for_a_role(anon: TestClient, session: Session) -> None:
    response = _ask(anon, "zuza", role="admin")
    assert response.status_code == 422
    assert session.execute(select(AccountRequest.id)).first() is None


def test_a_name_that_is_taken_or_waiting_is_refused(anon: TestClient, session: Session) -> None:
    make_user(session, "amina")
    taken = _ask(anon, "Amina")
    assert taken.status_code == 409
    assert taken.json()["error"]["details"][0]["field"] == "username"
    assert _ask(anon, "zuza").status_code == 201
    waiting = _ask(anon, "ZUZA")
    assert waiting.status_code == 409
    assert session.execute(select(AccountRequest.id)).all().__len__() == 1
    assert [e["detail"]["reason"] for e in audit(session, "account_request_refused")] == [
        "username_taken",
        "username_taken",
    ]


def test_one_address_may_ask_only_a_few_times_an_hour(anon: TestClient, session: Session) -> None:
    for n in range(account_request_service.ADDRESS_LIMIT):
        assert _ask(anon, f"person{n}").status_code == 201
    blocked = _ask(anon, "onemore")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    assert blocked.headers["Retry-After"] == "3600"
    assert _count_requests(session) == account_request_service.ADDRESS_LIMIT


def test_probing_names_counts_against_the_same_limit(anon: TestClient, session: Session) -> None:
    make_user(session, "amina")
    for _ in range(account_request_service.ADDRESS_LIMIT):
        assert _ask(anon, "amina").status_code == 409
    assert _ask(anon, "amina").status_code == 429


def test_the_waiting_list_has_a_ceiling(
    anon: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(account_request_service, "MAX_PENDING", 1)
    assert _ask(anon, "first").status_code == 201
    refused = _ask(anon, "second")
    assert refused.status_code == 429
    assert "not being accepted" in refused.json()["error"]["message"]


def _count_requests(session: Session) -> int:
    return len(session.execute(select(AccountRequest.id)).all())


# ------------------------------------------------------------------------------ listing


def test_an_administrator_sees_waiting_requests_without_passwords(
    anon: TestClient, client: TestClient
) -> None:
    _ask(anon, "zuza")
    response = client.get(f"{API}/account-requests")
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 1
    item = page["items"][0]
    assert (item["username"], item["display_name"], item["status"]) == (
        "zuza",
        "Zuza Phiri",
        "pending",
    )
    assert not {"password", "password_hash"} & set(item)
    assert CHOSEN not in response.text and "scrypt" not in response.text
    assert client.get(f"{API}/account-requests?status=approved").json()["total"] == 0
    assert client.get(f"{API}/account-requests?status=all").json()["total"] == 1
    assert client.get(f"{API}/account-requests?status=bogus").status_code == 422


def test_the_longest_wait_is_listed_first(anon: TestClient, client: TestClient) -> None:
    _ask(anon, "first")
    _ask(anon, "second")
    names = [i["username"] for i in client.get(f"{API}/account-requests").json()["items"]]
    assert names == ["first", "second"]


# ------------------------------------------------------------------------------ approving


def test_approving_creates_the_account_with_the_chosen_role_and_the_persons_password(
    anon: TestClient, client: TestClient, session: Session
) -> None:
    _ask(anon, "zuza")
    rid = _request_id(session, "zuza")
    response = client.post(f"{API}/account-requests/{rid}/approve", json={"role": "viewer"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["decided_role"]) == ("approved", "viewer")
    assert body["decided_at"] is not None and body["decided_by_id"] is not None

    user = session.execute(select(User).where(User.username == "zuza")).scalar_one()
    assert (user.role, user.is_active, user.must_change_password) == ("viewer", True, False)
    assert user.display_name == "Zuza Phiri"
    decided = session.get(AccountRequest, rid)
    assert decided is not None and decided.password_hash is None

    signed_in = sign_in(anon, "zuza", CHOSEN)
    assert signed_in.status_code == 200
    assert signed_in.json()["role"] == "viewer"
    assert signed_in.json()["must_change_password"] is False
    event = audit(session, "account_approved")[0]
    assert event["username"] == "zuza" and event["detail"]["role"] == "viewer"
    assert CHOSEN not in str(audit(session))


def test_an_administrator_chooses_the_role_not_the_applicant(
    anon: TestClient, client: TestClient, session: Session
) -> None:
    _ask(anon, "zuza")
    rid = _request_id(session, "zuza")
    assert client.post(f"{API}/account-requests/{rid}/approve", json={}).status_code == 422
    assert (
        client.post(f"{API}/account-requests/{rid}/approve", json={"role": "owner"}).status_code
        == 422
    )
    assert _count_users(session, "zuza") == 0
    ok = client.post(f"{API}/account-requests/{rid}/approve", json={"role": "nutritionist"})
    assert ok.json()["decided_role"] == "nutritionist"


def test_a_request_is_decided_once(anon: TestClient, client: TestClient, session: Session) -> None:
    _ask(anon, "zuza")
    rid = _request_id(session, "zuza")
    assert client.post(f"{API}/account-requests/{rid}/approve", json={"role": "viewer"}).is_success
    again = client.post(f"{API}/account-requests/{rid}/approve", json={"role": "admin"})
    assert again.status_code == 409
    assert client.post(f"{API}/account-requests/{rid}/reject").status_code == 409
    assert (
        session.execute(select(User.role).where(User.username == "zuza")).scalar_one() == "viewer"
    )


def test_an_unknown_request_is_404(client: TestClient) -> None:
    assert (
        client.post(f"{API}/account-requests/999999/approve", json={"role": "viewer"}).status_code
        == 404
    )
    assert client.post(f"{API}/account-requests/999999/reject").status_code == 404


def test_approving_is_refused_if_the_name_was_taken_in_the_meantime(
    anon: TestClient, client: TestClient, session: Session
) -> None:
    _ask(anon, "zuza")
    rid = _request_id(session, "zuza")
    make_user(session, "zuza", password=PASSWORD)
    response = client.post(f"{API}/account-requests/{rid}/approve", json={"role": "viewer"})
    assert response.status_code == 409
    assert session.get(AccountRequest, rid).status == "pending"  # type: ignore[union-attr]


# ------------------------------------------------------------------------------ rejecting


def test_rejecting_creates_nothing_and_forgets_the_password(
    anon: TestClient, client: TestClient, session: Session
) -> None:
    _ask(anon, "zuza")
    rid = _request_id(session, "zuza")
    response = client.post(f"{API}/account-requests/{rid}/reject")
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert _count_users(session, "zuza") == 0
    row = session.get(AccountRequest, rid)
    assert row is not None and row.password_hash is None and row.decided_at is not None
    assert sign_in(anon, "zuza", CHOSEN).status_code == 401
    assert [e["username"] for e in audit(session, "account_rejected")] == ["zuza"]
    assert client.get(f"{API}/account-requests").json()["total"] == 0
    assert client.get(f"{API}/account-requests?status=rejected").json()["total"] == 1


def test_a_rejected_name_may_ask_again(
    anon: TestClient, client: TestClient, session: Session
) -> None:
    _ask(anon, "zuza")
    client.post(f"{API}/account-requests/{_request_id_first(session)}/reject")
    assert _ask(anon, "zuza").status_code == 201
    assert client.get(f"{API}/account-requests").json()["total"] == 1


def _request_id_first(session: Session) -> int:
    return (
        session.execute(select(AccountRequest.id).order_by(AccountRequest.id)).scalars().first()
        or 0
    )


# ------------------------------------------------------------------------------ the audit trail


def test_the_decision_is_in_the_audit_trail(
    anon: TestClient, client: TestClient, session: Session
) -> None:
    _ask(anon, "zuza")
    client.post(
        f"{API}/account-requests/{_request_id(session, 'zuza')}/approve", json={"role": "viewer"}
    )
    events = client.get(f"{API}/audit-events?event=account_approved").json()
    assert events["total"] == 1
    assert events["items"][0]["detail"]["by"] is not None


# ------------------------------------------------------------------------------ the table


def test_the_table_allows_one_waiting_request_per_name(session: Session) -> None:
    insert = text(
        "INSERT INTO account_requests (username, display_name, password_hash, status, decided_at) "
        "VALUES ('zuza', 'Zuza', :h, :s, :d)"
    )
    session.execute(insert, {"h": "x", "s": "pending", "d": None})
    session.execute(insert, {"h": None, "s": "rejected", "d": "2026-01-01"})
    session.execute(insert, {"h": None, "s": "rejected", "d": "2026-01-02"})
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.execute(insert, {"h": "y", "s": "pending", "d": None})


@pytest.mark.parametrize(
    ("h", "s", "d"),
    [
        (None, "pending", None),  # waiting but no password
        ("x", "approved", "2026-01-01"),  # decided but still holding the password
        ("x", "pending", "2026-01-01"),  # waiting but already dated
        (None, "approved", None),  # decided but no date
    ],
)
def test_the_table_keeps_the_password_only_while_waiting(
    session: Session, h: str | None, s: str, d: str | None
) -> None:
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.execute(
                text(
                    "INSERT INTO account_requests (username, display_name, password_hash, status, "
                    "decided_at) VALUES ('zuza', 'Zuza', :h, :s, :d)"
                ),
                {"h": h, "s": s, "d": d},
            )
