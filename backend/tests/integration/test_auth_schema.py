"""Phase 10B2a: users, sessions and audit events, exercised directly in SQL."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

HASH = "a" * 64
FUTURE = "now() + interval '1 day'"


def make_user(session: Session, username: str = "amina", role: str = "viewer") -> int:
    return int(
        session.execute(
            text(
                "INSERT INTO users (username, display_name, password_hash, role) "
                "VALUES (:u, 'Test user', 'not-a-real-hash', :r) RETURNING id"
            ),
            {"u": username, "r": role},
        ).scalar_one()
    )


def make_session_row(session: Session, user_id: int, token_hash: str = HASH) -> int:
    return int(
        session.execute(
            text(
                "INSERT INTO user_sessions (user_id, token_hash, expires_at) "
                f"VALUES (:uid, :h, {FUTURE}) RETURNING id"
            ),
            {"uid": user_id, "h": token_hash},
        ).scalar_one()
    )


def rejected(session: Session, sql: str, **params: object) -> None:
    # IntegrityError: a CHECK, UNIQUE, FK or NOT NULL. DataError: a value longer than its column.
    with pytest.raises((IntegrityError, DataError)):
        session.execute(text(sql), params)
        session.flush()


def test_nobody_is_created_by_the_migration(session: Session) -> None:
    for table in ("users", "user_sessions", "audit_events"):
        assert session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0


def test_a_new_user_gets_safe_defaults(session: Session) -> None:
    uid = make_user(session)
    row = session.execute(
        text(
            "SELECT is_active, must_change_password, failed_login_count, locked_until, "
            "last_login_at, created_at IS NOT NULL FROM users WHERE id = :i"
        ),
        {"i": uid},
    ).one()
    assert tuple(row) == (True, False, 0, None, None, True)


@pytest.mark.parametrize("role", ["viewer", "nutritionist", "admin"])
def test_each_role_is_accepted(session: Session, role: str) -> None:
    make_user(session, f"user-{role}", role)


@pytest.mark.parametrize("role", ["", "root", "Admin", "ADMIN", "owner", "guest"])
def test_an_unknown_role_is_rejected(session: Session, role: str) -> None:
    rejected(
        session,
        "INSERT INTO users (username, display_name, password_hash, role) "
        "VALUES ('someone', 'x', 'h', :r)",
        r=role,
    )


@pytest.mark.parametrize("name", ["", "ab", "x" * 61])
def test_username_length_is_enforced(session: Session, name: str) -> None:
    rejected(
        session,
        "INSERT INTO users (username, display_name, password_hash, role) "
        "VALUES (:n, 'x', 'h', 'viewer')",
        n=name,
    )


def test_username_must_be_lower_case(session: Session) -> None:
    rejected(
        session,
        "INSERT INTO users (username, display_name, password_hash, role) "
        "VALUES ('Amina', 'x', 'h', 'viewer')",
    )


def test_usernames_are_unique(session: Session) -> None:
    make_user(session, "amina")
    rejected(
        session,
        "INSERT INTO users (username, display_name, password_hash, role) "
        "VALUES ('amina', 'other', 'h', 'viewer')",
    )


@pytest.mark.parametrize("name", ["", "x" * 101])
def test_display_name_length_is_enforced(session: Session, name: str) -> None:
    rejected(
        session,
        "INSERT INTO users (username, display_name, password_hash, role) "
        "VALUES ('someone', :n, 'h', 'viewer')",
        n=name,
    )


def test_failed_login_count_cannot_be_negative(session: Session) -> None:
    uid = make_user(session)
    rejected(session, "UPDATE users SET failed_login_count = -1 WHERE id = :i", i=uid)


def test_a_user_must_have_a_password_hash(session: Session) -> None:
    rejected(
        session, "INSERT INTO users (username, display_name, role) VALUES ('abc','x','viewer')"
    )


def test_a_user_must_have_a_role(session: Session) -> None:
    rejected(
        session, "INSERT INTO users (username, display_name, password_hash) VALUES ('abc','x','h')"
    )


def test_a_session_is_stored_by_token_hash_only(session: Session) -> None:
    columns = set(
        session.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'user_sessions'"
            )
        ).scalars()
    )
    assert "token_hash" in columns
    assert not {"token", "session_token", "secret"} & columns


@pytest.mark.parametrize(
    "bad", ["", "a" * 63, "a" * 65, "A" * 64, "g" * 64, " " + "a" * 63, "a" * 63 + "\n"]
)
def test_token_hash_must_be_64_lower_case_hex_characters(session: Session, bad: str) -> None:
    uid = make_user(session)
    rejected(
        session,
        f"INSERT INTO user_sessions (user_id, token_hash, expires_at) VALUES (:u, :h, {FUTURE})",
        u=uid,
        h=bad,
    )


def test_token_hashes_are_unique(session: Session) -> None:
    uid = make_user(session)
    make_session_row(session, uid)
    rejected(
        session,
        f"INSERT INTO user_sessions (user_id, token_hash, expires_at) VALUES (:u, :h, {FUTURE})",
        u=uid,
        h=HASH,
    )


def test_a_session_cannot_expire_before_it_starts(session: Session) -> None:
    uid = make_user(session)
    rejected(
        session,
        "INSERT INTO user_sessions (user_id, token_hash, expires_at) "
        "VALUES (:u, :h, now() - interval '1 minute')",
        u=uid,
        h=HASH,
    )


def test_a_session_needs_an_existing_user(session: Session) -> None:
    rejected(
        session,
        f"INSERT INTO user_sessions (user_id, token_hash, expires_at) VALUES (999999, :h, {FUTURE})",
        h=HASH,
    )


def test_deleting_a_user_deletes_their_sessions(session: Session) -> None:
    uid = make_user(session)
    other = make_user(session, "other")
    make_session_row(session, uid, "a" * 64)
    make_session_row(session, other, "b" * 64)
    session.execute(text("DELETE FROM users WHERE id = :i"), {"i": uid})
    remaining = session.execute(text("SELECT token_hash FROM user_sessions")).scalars().all()
    assert remaining == ["b" * 64]


def test_audit_events_survive_the_deletion_of_their_user(session: Session) -> None:
    uid = make_user(session)
    session.execute(
        text(
            "INSERT INTO audit_events (user_id, username, event, detail) "
            "VALUES (:i, 'amina', 'login', '{\"ok\": true}')"
        ),
        {"i": uid},
    )
    session.execute(text("DELETE FROM users WHERE id = :i"), {"i": uid})
    row = session.execute(text("SELECT user_id, username, event, detail FROM audit_events")).one()
    assert tuple(row) == (None, "amina", "login", {"ok": True})


def test_an_audit_event_needs_an_event_name(session: Session) -> None:
    rejected(session, "INSERT INTO audit_events (username) VALUES ('amina')")


def test_audit_events_can_describe_a_request_without_a_user(session: Session) -> None:
    session.execute(
        text(
            "INSERT INTO audit_events (event, method, path, status_code, request_id, ip_address) "
            "VALUES ('login_failed', 'POST', '/api/v1/auth/login', 401, 'req-1', '203.0.113.7')"
        )
    )
    assert session.execute(text("SELECT count(*) FROM audit_events")).scalar_one() == 1


def test_indexes_exist(session: Session) -> None:
    names = set(
        session.execute(
            text(
                "SELECT indexname FROM pg_indexes WHERE tablename IN "
                "('users', 'user_sessions', 'audit_events')"
            )
        ).scalars()
    )
    assert {
        "ix_user_sessions_user_id",
        "ix_user_sessions_expires_at",
        "ix_audit_events_created_at",
        "ix_audit_events_user_id",
        "uq_users_username",
        "uq_user_sessions_token_hash",
    } <= names
