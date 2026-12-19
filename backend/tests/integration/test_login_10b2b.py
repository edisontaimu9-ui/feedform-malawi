"""Phase 10B2b: login, logout, sessions, change password, throttling (docs/AUTHENTICATION.md)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core import passwords
from app.core.config import get_settings
from app.main import app
from app.services import auth_service
from tests.auth_helpers import CLIENT_HEADERS, PASSWORD, audit, make_user, sign_in
from tests.factories import API

ME = f"{API}/auth/me"
OTHER = "another long password"


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def client(anon_client: TestClient) -> TestClient:
    """These tests are about signing in, so nobody starts out signed in. The client header that
    every request which changes data needs is always sent; its absence is tested in
    test_access_10b2c.py."""
    anon_client.headers.update(CLIENT_HEADERS)
    return anon_client


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(auth_service, "utcnow", lambda: fake.now)
    return fake


@pytest.fixture
def settings_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[pytest.MonkeyPatch]:
    """Lets a test change the environment; the cached settings are rebuilt around it."""
    get_settings.cache_clear()
    yield monkeypatch
    monkeypatch.undo()
    get_settings.cache_clear()


def scalar(session: Session, sql: str, **params: object) -> object:
    return session.execute(text(sql), params).scalar_one()


def wrong_logins(client: TestClient, count: int, username: str = "amina") -> list[int]:
    return [sign_in(client, username, "wrong password!!").status_code for _ in range(count)]


# --- signing in ---------------------------------------------------------------------------------


def test_a_good_login_returns_the_person_and_sets_a_safe_cookie(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, role="admin")
    r = sign_in(client)
    assert r.status_code == 200
    assert r.json() == {
        "id": user.id,
        "username": "amina",
        "display_name": "Amina",
        "role": "admin",
        "must_change_password": False,
    }
    assert "password_hash" not in r.text and "scrypt" not in r.text
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("feedform_session=")
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/api" in cookie
    assert "Max-Age=604800" in cookie
    assert "Secure" not in cookie  # the test environment is not production
    assert r.headers["Cache-Control"] == "no-store"


def test_only_a_hash_of_the_token_is_stored(client: TestClient, session: Session) -> None:
    make_user(session)
    token = sign_in(client).cookies["feedform_session"]
    assert len(token) >= 43  # 256 bits
    stored = scalar(session, "SELECT token_hash FROM user_sessions")
    assert stored == auth_service.hash_token(token) != token
    assert scalar(session, "SELECT count(*) FROM user_sessions WHERE token_hash = :t", t=token) == 0


def test_the_cookie_signs_the_person_in_for_later_calls(
    client: TestClient, session: Session
) -> None:
    make_user(session)
    sign_in(client)
    me = client.get(ME)
    assert me.status_code == 200
    assert me.json()["username"] == "amina"


def test_login_records_the_time_the_session_and_the_audit_event(
    client: TestClient, session: Session
) -> None:
    user = make_user(session)
    sign_in(client)
    assert scalar(session, "SELECT last_login_at IS NOT NULL FROM users WHERE id = :i", i=user.id)
    row = session.execute(text("SELECT user_agent, ip_address FROM user_sessions")).one()
    assert row.user_agent == "testclient"
    assert row.ip_address == "testclient"
    events = audit(session, "login")
    assert len(events) == 1 and events[0]["username"] == "amina"


def test_the_name_is_trimmed_and_case_does_not_matter(client: TestClient, session: Session) -> None:
    make_user(session)
    assert sign_in(client, "  AMINA ").status_code == 200


def test_the_secure_flag_follows_the_setting(
    client: TestClient, session: Session, settings_env: pytest.MonkeyPatch
) -> None:
    make_user(session)
    settings_env.setenv("SESSION_COOKIE_SECURE", "true")
    get_settings.cache_clear()
    assert "Secure" in sign_in(client).headers["set-cookie"]


def test_a_password_with_control_characters_is_just_wrong(
    client: TestClient, session: Session
) -> None:
    make_user(session)
    assert sign_in(client, "amina", "has\x00nul in it!").status_code == 401


def test_a_login_body_must_be_complete_and_plain(client: TestClient, session: Session) -> None:
    make_user(session)
    for body in (
        {},
        {"username": "amina"},
        {"password": PASSWORD},
        {"username": "", "password": PASSWORD},
        {"username": "amina", "password": ""},
        {"username": "x" * 61, "password": PASSWORD},
        {"username": "amina", "password": "p" * 1025},
        {"username": "amina", "password": PASSWORD, "role": "admin"},
    ):
        r = client.post(f"{API}/auth/login", json=body)
        assert r.status_code == 422, body
        assert r.json()["error"]["code"] == "VALIDATION_ERROR"


# --- wrong passwords, unknown names, deactivated accounts ----------------------------------------


def test_a_wrong_password_and_an_unknown_name_get_the_same_answer(
    client: TestClient, session: Session
) -> None:
    make_user(session)
    wrong = sign_in(client, "amina", "wrong password!!")
    unknown = sign_in(client, "nobody", "wrong password!!")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]
    assert "set-cookie" not in wrong.headers and "set-cookie" not in unknown.headers
    assert scalar(session, "SELECT count(*) FROM user_sessions") == 0


def test_an_unknown_name_costs_the_same_work_as_a_wrong_password(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_user(session)
    calls: list[str] = []
    real = passwords.waste_time_like_a_login

    def counting() -> None:
        calls.append("dummy")
        real()

    monkeypatch.setattr(passwords, "waste_time_like_a_login", counting)
    sign_in(client, "amina", "wrong password!!")
    assert calls == []
    sign_in(client, "nobody", "wrong password!!")
    assert calls == ["dummy"]


def test_failures_are_written_down_with_the_reason(client: TestClient, session: Session) -> None:
    user = make_user(session)
    sign_in(client, "amina", "wrong password!!")
    sign_in(client, "nobody", "wrong password!!")
    first, second = audit(session, "login_failed")
    assert (first["user_id"], first["username"], first["detail"]) == (
        user.id,
        "amina",
        {"reason": "wrong_password"},
    )
    assert (second["user_id"], second["username"], second["detail"]) == (
        None,
        "nobody",
        {"reason": "unknown_user"},
    )


@pytest.mark.parametrize(
    "typed", ["my secret password 123", "has\x00nul", "a", "x" * 60, "with space", "ünïcode"]
)
def test_an_odd_name_is_refused_and_not_written_into_the_audit_trail(
    client: TestClient, session: Session, typed: str
) -> None:
    # A password pasted into the name box, or control characters, must not reach the log.
    r = sign_in(client, typed, "wrong password!!")
    assert r.status_code == 401
    (event,) = audit(session, "login_failed")
    assert event["username"] is None or event["username"] == typed.lower()
    assert "secret" not in str(event) and "\x00" not in str(event)


def test_a_deactivated_account_cannot_sign_in_and_is_not_counted(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, active=False)
    for _ in range(7):
        r = sign_in(client)
        assert r.status_code == 401
        assert r.json()["error"]["message"] == "Username or password is incorrect"
    assert scalar(session, "SELECT failed_login_count FROM users WHERE id = :i", i=user.id) == 0
    assert audit(session, "login_failed")[0]["detail"] == {"reason": "inactive"}


# --- lock after five wrong passwords -------------------------------------------------------------


def test_five_wrong_passwords_lock_the_account_for_fifteen_minutes(
    client: TestClient, session: Session, clock: Clock
) -> None:
    user = make_user(session)
    assert wrong_logins(client, 4) == [401, 401, 401, 401]
    locking = sign_in(client, "amina", "wrong password!!")
    assert locking.status_code == 423
    assert locking.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert locking.headers["Retry-After"] == "900"
    assert len(audit(session, "account_locked")) == 1
    # The counter starts again, so the next lock needs five more wrong passwords.
    assert scalar(session, "SELECT failed_login_count FROM users WHERE id = :i", i=user.id) == 0

    # Even the right password is refused while locked, and says how long is left.
    clock.advance(minutes=10)
    during = sign_in(client)
    assert during.status_code == 423
    assert during.headers["Retry-After"] == "300"
    assert "set-cookie" not in during.headers

    clock.advance(minutes=5, seconds=1)
    assert sign_in(client).status_code == 200


def test_a_right_password_resets_the_count(client: TestClient, session: Session) -> None:
    user = make_user(session)
    wrong_logins(client, 4)
    assert sign_in(client).status_code == 200
    assert scalar(session, "SELECT failed_login_count FROM users WHERE id = :i", i=user.id) == 0
    assert wrong_logins(client, 4) == [401, 401, 401, 401]  # four more is still not a lock


def test_after_the_lock_ends_a_wrong_password_counts_from_one(
    client: TestClient, session: Session, clock: Clock
) -> None:
    make_user(session)
    wrong_logins(client, 5)
    clock.advance(minutes=16)
    assert wrong_logins(client, 4) == [401, 401, 401, 401]


def test_locking_one_account_does_not_touch_another(client: TestClient, session: Session) -> None:
    make_user(session, "amina")
    make_user(session, "chikondi")
    wrong_logins(client, 5, "amina")
    assert sign_in(client, "chikondi").status_code == 200


# --- one address failing too often ---------------------------------------------------------------


def test_an_address_that_keeps_failing_is_refused_for_a_while(
    client: TestClient, session: Session, clock: Clock
) -> None:
    make_user(session)
    for i in range(auth_service.ADDRESS_FAILURE_LIMIT):
        assert sign_in(client, f"nobody{i}", "wrong password!!").status_code == 401
    blocked = sign_in(client)  # even the right name and password
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "TOO_MANY_ATTEMPTS"
    assert blocked.headers["Retry-After"] == "900"
    clock.advance(minutes=15, seconds=1)
    assert sign_in(client).status_code == 200


def test_a_caller_with_no_address_is_never_limited_by_address(session: Session) -> None:
    # No address is known (for example a unix socket): only the per-account lock applies.
    make_user(session)
    nobody = auth_service.ClientInfo()
    from app.core.errors import UnauthenticatedError

    for _ in range(auth_service.ADDRESS_FAILURE_LIMIT + 2):
        with pytest.raises(UnauthenticatedError):
            auth_service.login(session, "nobody", "wrong password!!", nobody)
    user, token = auth_service.login(session, "amina", PASSWORD, nobody)
    assert user.username == "amina" and token


def test_a_successful_login_is_not_a_failure(client: TestClient, session: Session) -> None:
    make_user(session)
    for _ in range(auth_service.ADDRESS_FAILURE_LIMIT + 3):
        assert sign_in(client).status_code == 200


def test_the_address_comes_from_the_proxy_header_when_one_is_named(
    client: TestClient, session: Session, settings_env: pytest.MonkeyPatch
) -> None:
    make_user(session)
    settings_env.setenv("CLIENT_IP_HEADER", "X-Forwarded-For")
    get_settings.cache_clear()

    # The last value is the one our own proxy added; earlier ones can be made up by the caller.
    def from_address(addr: str, name: str) -> int:
        return client.post(
            f"{API}/auth/login",
            json={"username": name, "password": "wrong password!!"},
            headers={"X-Forwarded-For": addr},
        ).status_code

    for i in range(auth_service.ADDRESS_FAILURE_LIMIT):
        assert from_address(f"6.6.6.{i}, 10.0.0.9", f"nobody{i}") == 401
    assert from_address("1.1.1.1, 10.0.0.9", "nobody") == 429  # same real address
    assert from_address("1.1.1.1, 10.0.0.8", "nobody") == 401  # another real address
    assert {e["ip_address"] for e in audit(session, "login_failed")} == {"10.0.0.9", "10.0.0.8"}


@pytest.mark.parametrize(
    ("header", "expected"),
    [("", "testclient"), ("not an address", "testclient"), ("2001:DB8::1", "2001:db8::1")],
)
def test_a_missing_or_bad_proxy_header_falls_back_safely(
    client: TestClient,
    session: Session,
    settings_env: pytest.MonkeyPatch,
    header: str,
    expected: str,
) -> None:
    settings_env.setenv("CLIENT_IP_HEADER", "X-Forwarded-For")
    get_settings.cache_clear()
    client.post(
        f"{API}/auth/login",
        json={"username": "nobody", "password": "wrong password!!"},
        headers={"X-Forwarded-For": header} if header else {},
    )
    assert audit(session, "login_failed")[0]["ip_address"] == expected


# --- sessions ------------------------------------------------------------------------------------


def test_nothing_signed_in_is_refused(client: TestClient, session: Session) -> None:
    r = client.get(ME)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert r.json()["error"]["request_id"]


def test_a_made_up_cookie_is_refused(client: TestClient, session: Session) -> None:
    client.cookies.set("feedform_session", "made-up-token", path="/api")
    assert client.get(ME).status_code == 401


def test_a_session_ends_after_seven_days_whatever_the_use(
    client: TestClient, session: Session, clock: Clock
) -> None:
    make_user(session)
    sign_in(client)
    for _ in range(23):  # in use every seven hours, so never idle, up to 161 hours
        clock.advance(hours=7)
        assert client.get(ME).status_code == 200
    clock.advance(hours=7)  # 168 hours: seven days since the login
    assert client.get(ME).status_code == 401


def test_a_session_ends_after_eight_idle_hours(
    client: TestClient, session: Session, clock: Clock
) -> None:
    make_user(session)
    sign_in(client)
    clock.advance(hours=7, minutes=59)
    assert client.get(ME).status_code == 200  # use pushes the idle deadline on
    clock.advance(hours=7, minutes=59)
    assert client.get(ME).status_code == 200
    clock.advance(hours=8)
    assert client.get(ME).status_code == 401


def test_use_is_noted_at_most_once_a_minute(
    client: TestClient, session: Session, clock: Clock
) -> None:
    make_user(session)
    sign_in(client)
    first = scalar(session, "SELECT last_seen_at FROM user_sessions")
    clock.advance(seconds=30)
    client.get(ME)
    assert scalar(session, "SELECT last_seen_at FROM user_sessions") == first
    clock.advance(seconds=31)
    client.get(ME)
    assert scalar(session, "SELECT last_seen_at FROM user_sessions") == clock.now


def test_deactivating_the_person_ends_their_session_at_once(
    client: TestClient, session: Session
) -> None:
    user = make_user(session)
    sign_in(client)
    session.execute(text("UPDATE users SET is_active = false WHERE id = :i"), {"i": user.id})
    session.commit()
    assert client.get(ME).status_code == 401


def test_a_revoked_session_is_refused(client: TestClient, session: Session) -> None:
    make_user(session)
    sign_in(client)
    session.execute(text("UPDATE user_sessions SET revoked_at = now()"))
    session.commit()
    assert client.get(ME).status_code == 401


def test_two_browsers_have_two_sessions(client: TestClient, session: Session) -> None:
    make_user(session)
    sign_in(client)
    other = TestClient(app, raise_server_exceptions=False)
    assert sign_in(other).status_code == 200
    assert scalar(session, "SELECT count(*) FROM user_sessions") == 2
    assert client.get(ME).status_code == other.get(ME).status_code == 200


def test_old_sessions_of_the_person_are_cleared_at_login(
    client: TestClient, session: Session, clock: Clock
) -> None:
    user = make_user(session)
    other_user = make_user(session, "chikondi")
    old = (clock.now - timedelta(days=60)).isoformat()
    recent = (clock.now - timedelta(days=2)).isoformat()
    for owner, token, expires, revoked in (
        (user.id, "a" * 64, old, None),  # expired long ago: cleared
        (user.id, "b" * 64, recent, None),  # expired recently: kept for the record
        (user.id, "c" * 64, "2099-01-01", old),  # revoked long ago: cleared
        (other_user.id, "d" * 64, old, None),  # somebody else's: left alone
    ):
        session.execute(
            text(
                "INSERT INTO user_sessions (user_id, token_hash, created_at, expires_at, "
                "revoked_at) VALUES (:u, :t, '2020-01-01', :e, :r)"
            ),
            {"u": owner, "t": token, "e": expires, "r": revoked},
        )
    session.commit()
    sign_in(client)
    left = {r[0] for r in session.execute(text("SELECT token_hash FROM user_sessions"))}
    assert "a" * 64 not in left and "c" * 64 not in left
    assert {"b" * 64, "d" * 64} <= left


def test_an_old_password_hash_is_upgraded_at_login(
    client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user(session)
    monkeypatch.setattr(passwords, "SCRYPT_N", 2**5)  # "today's" cost is now higher
    before = scalar(session, "SELECT password_hash FROM users WHERE id = :i", i=user.id)
    assert passwords.needs_rehash(str(before))
    assert sign_in(client).status_code == 200
    after = str(scalar(session, "SELECT password_hash FROM users WHERE id = :i", i=user.id))
    assert after.startswith("scrypt$32$") and not passwords.needs_rehash(after)
    assert sign_in(client).status_code == 200  # and it still works


# --- logout --------------------------------------------------------------------------------------


def test_logout_ends_the_session_and_clears_the_cookie(
    client: TestClient, session: Session
) -> None:
    make_user(session)
    sign_in(client)
    r = client.post(f"{API}/auth/logout")
    assert r.status_code == 204 and r.content == b""
    cleared = r.headers["set-cookie"]
    assert "feedform_session=" in cleared and "Max-Age=0" in cleared and "Path=/api" in cleared
    assert scalar(session, "SELECT revoked_at IS NOT NULL FROM user_sessions")
    assert client.get(ME).status_code == 401
    assert len(audit(session, "logout")) == 1


def test_logout_only_ends_the_session_that_asked(client: TestClient, session: Session) -> None:
    make_user(session)
    sign_in(client)
    other = TestClient(app, raise_server_exceptions=False)
    sign_in(other)
    client.post(f"{API}/auth/logout")
    assert other.get(ME).status_code == 200


def test_logout_without_a_session_is_refused(client: TestClient, session: Session) -> None:
    assert client.post(f"{API}/auth/logout").status_code == 401


# --- change password -----------------------------------------------------------------------------


def change(client: TestClient, current: str = PASSWORD, new: str = OTHER) -> int:
    return client.post(
        f"{API}/auth/change-password", json={"current_password": current, "new_password": new}
    ).status_code


def test_changing_the_password_works_and_ends_the_other_sessions(
    client: TestClient, session: Session
) -> None:
    user = make_user(session, must_change_password=True)
    sign_in(client)
    other = TestClient(app, raise_server_exceptions=False)
    sign_in(other)
    assert client.get(ME).json()["must_change_password"] is True

    r = client.post(
        f"{API}/auth/change-password",
        json={"current_password": PASSWORD, "new_password": OTHER},
    )
    assert r.status_code == 204 and r.content == b""
    assert client.get(ME).status_code == 200  # this session carries on
    assert client.get(ME).json()["must_change_password"] is False
    assert other.get(ME).status_code == 401  # the other one is ended
    assert sign_in(TestClient(app), "amina", PASSWORD).status_code == 401
    assert sign_in(TestClient(app), "amina", OTHER).status_code == 200
    changed_at = scalar(session, "SELECT password_changed_at FROM users WHERE id = :i", i=user.id)
    assert changed_at is not None
    (event,) = audit(session, "password_changed")
    assert event["user_id"] == user.id


def test_a_wrong_current_password_changes_nothing(client: TestClient, session: Session) -> None:
    make_user(session)
    sign_in(client)
    r = client.post(
        f"{API}/auth/change-password",
        json={"current_password": "not my password!", "new_password": OTHER},
    )
    assert r.status_code == 422
    assert r.json()["error"]["details"][0]["field"] == "current_password"
    assert sign_in(TestClient(app), "amina", PASSWORD).status_code == 200
    assert len(audit(session, "password_change_failed")) == 1


def test_wrong_current_passwords_count_towards_the_same_lock(
    client: TestClient, session: Session, clock: Clock
) -> None:
    make_user(session)
    sign_in(client)  # a stolen session
    statuses = [change(client, "guess number one!") for _ in range(4)]
    assert statuses == [422, 422, 422, 422]
    locking = client.post(
        f"{API}/auth/change-password",
        json={"current_password": "guess number five", "new_password": OTHER},
    )
    assert locking.status_code == 423
    assert change(client, PASSWORD) == 423  # even the right one, while locked
    assert sign_in(TestClient(app)).status_code == 423  # and the person cannot sign in either
    clock.advance(minutes=16)
    assert change(client, PASSWORD) == 204


@pytest.mark.parametrize(
    ("new", "word"),
    [
        ("short", "at least 12"),
        ("x" * 129, "at most 128"),
        ("amina", "at least 12"),
        ("password1234", "too common"),
        (PASSWORD, "different"),
    ],
)
def test_a_new_password_that_breaks_the_rules_is_refused(
    client: TestClient, session: Session, new: str, word: str
) -> None:
    user = make_user(session)
    sign_in(client)
    r = client.post(
        f"{API}/auth/change-password", json={"current_password": PASSWORD, "new_password": new}
    )
    assert r.status_code == 422
    assert word in r.json()["error"]["message"]
    assert r.json()["error"]["details"][0]["field"] == "new_password"
    # A rule breach is not a wrong guess, and nothing changed.
    assert scalar(session, "SELECT failed_login_count FROM users WHERE id = :i", i=user.id) == 0
    assert sign_in(TestClient(app), "amina", PASSWORD).status_code == 200


def test_the_username_is_not_accepted_as_a_new_password(
    client: TestClient, session: Session
) -> None:
    make_user(session, "chikondi-banda")
    sign_in(client, "chikondi-banda")
    assert change(client, new="Chikondi-Banda") == 422


def test_changing_the_password_needs_a_signed_in_person(
    client: TestClient, session: Session
) -> None:
    assert change(client) == 401


# --- creating accounts ---------------------------------------------------------------------------


def test_an_account_is_created_with_a_hashed_password_and_an_audit_event(
    session: Session,
) -> None:
    user = auth_service.create_user(
        session,
        username="  Chikondi.B ",
        display_name="  Chikondi Banda ",
        password=PASSWORD,
        role="viewer",
        must_change_password=True,
        created_by=None,
    )
    session.commit()
    assert (user.username, user.display_name, user.role) == (
        "chikondi.b",
        "Chikondi Banda",
        "viewer",
    )
    assert user.must_change_password and user.password_hash.startswith("scrypt$")
    assert PASSWORD not in user.password_hash
    (event,) = audit(session, "user_created")
    assert event["detail"] == {"role": "viewer", "created_by": None}


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"username": "ab"}, "username"),
        ({"username": "x" * 61}, "username"),
        ({"username": "has space"}, "username"),
        ({"username": "-leading"}, "username"),
        ({"username": "chikondi@example.com"}, "username"),
        ({"display_name": "   "}, "display_name"),
        ({"display_name": "n" * 101}, "display_name"),
        ({"role": "owner"}, "role"),
        ({"role": "Admin"}, "role"),
        ({"password": "short"}, "password"),
        ({"password": "chikondi-banda"}, "password"),
    ],
)
def test_a_bad_account_is_refused(session: Session, changes: dict[str, str], field: str) -> None:
    from app.core.errors import DomainRuleViolation

    values: dict[str, Any] = {
        "username": "chikondi-banda",
        "display_name": "Chikondi",
        "password": PASSWORD,
        "role": "viewer",
    } | changes
    with pytest.raises(DomainRuleViolation) as caught:
        auth_service.create_user(session, **values)
    assert caught.value.details[0]["field"] == field
    assert scalar(session, "SELECT count(*) FROM users") == 0


def test_a_name_cannot_be_used_twice_in_any_case(session: Session) -> None:
    from app.core.errors import ConflictError

    make_user(session, "amina")
    with pytest.raises(ConflictError):
        auth_service.create_user(
            session, username="AMINA", display_name="Other", password=PASSWORD, role="viewer"
        )
