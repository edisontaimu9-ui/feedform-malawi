"""Login, sessions and password change (Phase 10B2b). Design: docs/AUTHENTICATION.md."""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core import passwords
from app.core.errors import (
    AccountLockedError,
    ConflictError,
    DomainRuleViolation,
    TooManyAttemptsError,
    UnauthenticatedError,
)
from app.db.models.auth import ROLES, AuditEvent, User, UserSession
from app.services import audit_service

SESSION_COOKIE = "feedform_session"

MAX_FAILED_LOGINS = 5
LOCK_FOR = timedelta(minutes=15)
# One address that fails this often inside the window is refused for the rest of the window.
ADDRESS_FAILURE_LIMIT = 20
ADDRESS_WINDOW = timedelta(minutes=15)
SESSION_IDLE = timedelta(hours=8)
SESSION_MAX = timedelta(days=7)
# last_seen_at is only rewritten when it is older than this, so a busy screen is not a write
# on every request.
TOUCH_EVERY = timedelta(minutes=1)
KEEP_OLD_SESSIONS = timedelta(days=30)

# Letters and digits first, then letters, digits, '.', '_' or '-'. Lower case, 3 to 60 characters.
USERNAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{2,59}")


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class ClientInfo:
    """What is known about the caller, for the session row and the audit trail."""

    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class AuthContext:
    user: User
    session_id: int


def normalise_username(username: str) -> str:
    return username.strip().lower()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _seconds(delta: timedelta) -> str:
    return str(max(1, int(delta.total_seconds())))


def _bad_credentials() -> UnauthenticatedError:
    # One message for a wrong password, an unknown name and a deactivated account.
    return UnauthenticatedError("Username or password is incorrect")


def _locked(user: User, now: datetime) -> AccountLockedError:
    # Only called for an account that has just been locked or is still locked.
    assert user.locked_until is not None
    return AccountLockedError(
        "This account is locked after too many wrong passwords; try again later or ask an "
        "administrator to unlock it",
        headers={"Retry-After": _seconds(user.locked_until - now)},
    )


def _is_locked(user: User, now: datetime) -> bool:
    return user.locked_until is not None and user.locked_until > now


def _address_is_limited(session: Session, ip_address: str | None, now: datetime) -> bool:
    if ip_address is None:
        return False
    failures = session.execute(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.event == audit_service.LOGIN_FAILED,
            AuditEvent.ip_address == ip_address,
            AuditEvent.created_at > now - ADDRESS_WINDOW,
        )
    ).scalar_one()
    return failures >= ADDRESS_FAILURE_LIMIT


def _count_failure(
    session: Session, user: User, now: datetime, client: ClientInfo, event: str, reason: str
) -> bool:
    """Record a wrong password for this account. True when this one locked it."""
    user.failed_login_count += 1
    audit_service.record(
        session,
        event,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"reason": reason},
    )
    if user.failed_login_count < MAX_FAILED_LOGINS:
        return False
    user.locked_until = now + LOCK_FOR
    user.failed_login_count = 0
    audit_service.record(
        session,
        audit_service.ACCOUNT_LOCKED,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"minutes": int(LOCK_FOR.total_seconds() // 60)},
    )
    return True


def login(session: Session, username: str, password: str, client: ClientInfo) -> tuple[User, str]:
    """Check the password and open a session. Returns the user and the new cookie token.

    A wrong password, an unknown name and a deactivated account all get the same 401. The
    attempt that makes the fifth wrong password gets 423, as does every later attempt until the
    lock ends (the lock is the one thing this endpoint admits to).
    """
    now = utcnow()
    if _address_is_limited(session, client.ip_address, now):
        raise TooManyAttemptsError(
            "Too many failed sign-in attempts from this address; try again later",
            headers={"Retry-After": _seconds(ADDRESS_WINDOW)},
        )

    name = normalise_username(username)
    # Every real account has a well-formed name (create_user sees to that), so anything else is
    # an unknown name without asking the database. That also keeps control characters, which
    # PostgreSQL refuses in text, out of the query.
    user = (
        session.execute(
            select(User).where(User.username == name).with_for_update()
        ).scalar_one_or_none()
        if USERNAME_PATTERN.fullmatch(name)
        else None
    )

    if user is None:
        passwords.waste_time_like_a_login()
        # Only a well-formed name is written down: a password pasted into the name box, or
        # text with control characters, must not end up in the audit trail.
        audit_service.record(
            session,
            audit_service.LOGIN_FAILED,
            now=now,
            username=name if USERNAME_PATTERN.fullmatch(name) else None,
            ip_address=client.ip_address,
            request_id=client.request_id,
            detail={"reason": "unknown_user"},
        )
        session.commit()
        raise _bad_credentials()

    if _is_locked(user, now):
        session.rollback()
        raise _locked(user, now)

    if not passwords.verify_password(password, user.password_hash):
        locked = _count_failure(
            session, user, now, client, audit_service.LOGIN_FAILED, "wrong_password"
        )
        session.commit()
        if locked:
            raise _locked(user, now)
        raise _bad_credentials()

    if not user.is_active:
        audit_service.record(
            session,
            audit_service.LOGIN_FAILED,
            now=now,
            user_id=user.id,
            username=user.username,
            ip_address=client.ip_address,
            request_id=client.request_id,
            detail={"reason": "inactive"},
        )
        session.commit()
        raise _bad_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = passwords.hash_password(password)

    session.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id,
            (UserSession.expires_at < now - KEEP_OLD_SESSIONS)
            | (UserSession.revoked_at < now - KEEP_OLD_SESSIONS),
        )
    )
    token = secrets.token_urlsafe(32)  # 256 bits
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + SESSION_MAX,
            user_agent=client.user_agent[:200] if client.user_agent else None,
            ip_address=client.ip_address,
        )
    )
    audit_service.record(
        session,
        audit_service.LOGIN,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
    )
    session.commit()
    return user, token


def authenticate(session: Session, token: str) -> AuthContext | None:
    """The user and session for a cookie token, or None when it is not (or no longer) valid."""
    now = utcnow()
    row = session.execute(
        select(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.token_hash == hash_token(token))
    ).first()
    if row is None:
        return None
    user_session, user = row
    if (
        user_session.revoked_at is not None
        or now >= user_session.expires_at
        or now - user_session.last_seen_at >= SESSION_IDLE
        or not user.is_active
    ):
        return None
    if now - user_session.last_seen_at >= TOUCH_EVERY:
        user_session.last_seen_at = now
        session.commit()
    return AuthContext(user=user, session_id=user_session.id)


def logout(session: Session, context: AuthContext, client: ClientInfo) -> None:
    now = utcnow()
    session.execute(
        update(UserSession).where(UserSession.id == context.session_id).values(revoked_at=now)
    )
    audit_service.record(
        session,
        audit_service.LOGOUT,
        now=now,
        user_id=context.user.id,
        username=context.user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
    )
    session.commit()


def clean_display_name(display_name: str) -> str:
    """The name as stored: trimmed, 1 to 100 characters."""
    shown = display_name.strip()
    if not 1 <= len(shown) <= 100:
        raise DomainRuleViolation(
            "Display name must be 1 to 100 characters",
            details=[{"field": "display_name", "issue": "Wrong length"}],
        )
    return shown


def _refuse_password(field: str, message: str) -> DomainRuleViolation:
    return DomainRuleViolation(message, details=[{"field": field, "issue": message}])


def check_password_rules(password: str, *, username: str, field: str) -> None:
    try:
        passwords.check_new_password(password, username=username)
    except passwords.PasswordPolicyError as exc:
        raise _refuse_password(field, str(exc)) from exc


def change_password(
    session: Session,
    context: AuthContext,
    current_password: str,
    new_password: str,
    client: ClientInfo,
) -> None:
    """Change the signed-in person's own password and end all their other sessions.

    A wrong current password counts towards the same five-attempt lock as a wrong login, so a
    stolen session cannot be used to guess the password.
    """
    now = utcnow()
    user = session.execute(
        select(User).where(User.id == context.user.id).with_for_update()
    ).scalar_one()
    if _is_locked(user, now):
        session.rollback()
        raise _locked(user, now)

    if not passwords.verify_password(current_password, user.password_hash):
        locked = _count_failure(
            session, user, now, client, audit_service.PASSWORD_CHANGE_FAILED, "wrong_password"
        )
        session.commit()
        if locked:
            raise _locked(user, now)
        raise _refuse_password("current_password", "Current password is incorrect")

    check_password_rules(new_password, username=user.username, field="new_password")
    if passwords.verify_password(new_password, user.password_hash):
        raise _refuse_password(
            "new_password", "New password must be different from the current one"
        )

    user.password_hash = passwords.hash_password(new_password)
    user.must_change_password = False
    user.password_changed_at = now
    user.failed_login_count = 0
    user.locked_until = None
    session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.id != context.session_id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    audit_service.record(
        session,
        audit_service.PASSWORD_CHANGED,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
    )
    session.commit()


def create_user(
    session: Session,
    *,
    username: str,
    display_name: str,
    password: str,
    role: str,
    must_change_password: bool = False,
    created_by: int | None = None,
    client: ClientInfo | None = None,
) -> User:
    """Add an account (the caller commits). Used by the first-administrator command and by
    `POST /users` (10B2d)."""
    name = normalise_username(username)
    if not USERNAME_PATTERN.fullmatch(name):
        raise DomainRuleViolation(
            "Username must be 3 to 60 characters: letters, digits, '.', '_' or '-', "
            "starting with a letter or digit",
            details=[{"field": "username", "issue": "Not a valid username"}],
        )
    shown = clean_display_name(display_name)
    if role not in ROLES:
        raise DomainRuleViolation(
            f"Role must be one of: {', '.join(ROLES)}",
            details=[{"field": "role", "issue": "Unknown role"}],
        )
    check_password_rules(password, username=name, field="password")
    if session.execute(select(User.id).where(User.username == name)).first() is not None:
        raise ConflictError("A user with this username already exists")

    user = User(
        username=name,
        display_name=shown,
        password_hash=passwords.hash_password(password),
        role=role,
        must_change_password=must_change_password,
        password_changed_at=utcnow(),
    )
    session.add(user)
    session.flush()
    info = client or ClientInfo()
    audit_service.record(
        session,
        audit_service.USER_CREATED,
        now=utcnow(),
        user_id=user.id,
        username=user.username,
        ip_address=info.ip_address,
        request_id=info.request_id,
        detail={"role": role, "created_by": created_by},
    )
    return user
