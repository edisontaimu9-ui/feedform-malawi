"""User administration and reading the audit trail (Phase 10B2d).

Design: docs/AUTHENTICATION.md. Everything here is for administrators; the routes say so.
Each change an administrator makes to an account writes its own audit event, naming who did it.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.core import passwords
from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models.auth import AuditEvent, User, UserSession
from app.schemas.common import PageParams
from app.schemas.user import SessionOut, UserCreate, UserUpdate
from app.services import audit_service, auth_service
from app.services.auth_service import AuthContext, ClientInfo
from app.services.search import contains_pattern

# A person rarely has more than a handful of live sign-ins; sessions are tidied at each login.
SESSION_LIST_LIMIT = 100


def get_user(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    return user


def _get_for_update(session: Session, user_id: int) -> User:
    user = session.execute(
        select(User).where(User.id == user_id).with_for_update()
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found")
    return user


def list_users(
    session: Session, params: PageParams, q: str | None, role: str | None, status: str
) -> tuple[list[User], int]:
    stmt = select(User)
    if q and q.strip():
        like = contains_pattern(q)
        stmt = stmt.where(
            User.username.ilike(like, escape="\\") | User.display_name.ilike(like, escape="\\")
        )
    if role:
        stmt = stmt.where(User.role == role)
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(User.is_active.is_(False))
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(User.username, User.id).offset(params.offset).limit(params.page_size)
    ).all()
    return list(rows), total


def create_user(session: Session, data: UserCreate, actor: AuthContext, client: ClientInfo) -> User:
    """A new account with a temporary password: the person must choose their own at sign-in."""
    return auth_service.create_user(
        session,
        username=data.username,
        display_name=data.display_name,
        password=data.password,
        role=data.role,
        must_change_password=True,
        created_by=actor.user.id,
        client=client,
    )


def _revoke_sessions(session: Session, user_id: int, now: datetime) -> int:
    """End every live sign-in of a person. Returns how many there were."""
    result = session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


def update_user(
    session: Session, user_id: int, data: UserUpdate, actor: AuthContext, client: ClientInfo
) -> User:
    """Change a display name, a role or whether the account is active.

    The last active administrator can be neither deactivated nor demoted, or nobody could manage
    the accounts again. The person and every active administrator are locked together, in a fixed
    order, so two administrators cannot each remove the other at the same moment.
    """
    rows = session.scalars(
        select(User)
        .where(or_(User.id == user_id, and_(User.role == "admin", User.is_active.is_(True))))
        .order_by(User.id)
        .with_for_update()
    ).all()
    user = next((row for row in rows if row.id == user_id), None)
    if user is None:
        raise NotFoundError("User not found")
    active_admins = [row for row in rows if row.role == "admin" and row.is_active]

    new_name = (
        auth_service.clean_display_name(data.display_name)
        if data.display_name is not None
        else user.display_name
    )
    new_role = data.role if data.role is not None else user.role
    new_active = data.is_active if data.is_active is not None else user.is_active

    stays_administrator = new_role == "admin" and new_active
    if user in active_admins and not stays_administrator and len(active_admins) == 1:
        raise ConflictError(
            "This is the last active administrator; make another person an administrator first"
        )

    changes: dict[str, dict[str, Any]] = {}
    if new_name != user.display_name:
        changes["display_name"] = {"from": user.display_name, "to": new_name}
    if new_role != user.role:
        changes["role"] = {"from": user.role, "to": new_role}
    if new_active != user.is_active:
        changes["is_active"] = {"from": user.is_active, "to": new_active}
    if not changes:
        return user

    now = auth_service.utcnow()
    user.display_name = new_name
    user.role = new_role
    user.is_active = new_active
    revoked = 0
    if "is_active" in changes and not new_active:
        # Deactivating ends the person's sign-ins at once (design decision 5).
        revoked = _revoke_sessions(session, user.id, now)
    detail: dict[str, Any] = {"changes": changes, "by": actor.user.id}
    if revoked:
        detail["sessions_revoked"] = revoked
    audit_service.record(
        session,
        audit_service.USER_UPDATED,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail=detail,
    )
    session.flush()
    return user


def reset_password(
    session: Session, user_id: int, password: str, actor: AuthContext, client: ClientInfo
) -> User:
    """Give a person a new temporary password and end all their sign-ins.

    An administrator uses "change password" for their own account, which asks for the current
    password, so this refuses to be pointed at oneself.
    """
    if user_id == actor.user.id:
        raise DomainRuleViolation(
            "Use change password for your own account",
            details=[{"field": "user_id", "issue": "Cannot reset your own password"}],
        )
    user = _get_for_update(session, user_id)
    auth_service.check_password_rules(password, username=user.username, field="password")

    now = auth_service.utcnow()
    user.password_hash = passwords.hash_password(password)
    user.must_change_password = True
    user.password_changed_at = now
    user.failed_login_count = 0
    user.locked_until = None
    revoked = _revoke_sessions(session, user.id, now)
    audit_service.record(
        session,
        audit_service.PASSWORD_RESET,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"by": actor.user.id, "sessions_revoked": revoked},
    )
    session.flush()
    return user


def unlock_user(session: Session, user_id: int, actor: AuthContext, client: ClientInfo) -> User:
    """Lift a lock after too many wrong passwords, and forget the wrong attempts so far."""
    user = _get_for_update(session, user_id)
    if user.locked_until is None and user.failed_login_count == 0:
        return user
    now = auth_service.utcnow()
    was_locked = user.locked_until is not None and user.locked_until > now
    user.locked_until = None
    user.failed_login_count = 0
    audit_service.record(
        session,
        audit_service.ACCOUNT_UNLOCKED,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"by": actor.user.id, "was_locked": was_locked},
    )
    session.flush()
    return user


def _session_is_live(row: UserSession, now: datetime) -> bool:
    return (
        row.revoked_at is None
        and now < row.expires_at
        and now - row.last_seen_at < auth_service.SESSION_IDLE
    )


def list_sessions(session: Session, user_id: int) -> list[SessionOut]:
    get_user(session, user_id)
    now = auth_service.utcnow()
    rows = session.scalars(
        select(UserSession)
        .where(UserSession.user_id == user_id)
        .order_by(UserSession.created_at.desc(), UserSession.id.desc())
        .limit(SESSION_LIST_LIMIT)
    ).all()
    return [
        SessionOut(
            id=row.id,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            expires_at=row.expires_at,
            revoked_at=row.revoked_at,
            user_agent=row.user_agent,
            ip_address=row.ip_address,
            is_active=_session_is_live(row, now),
        )
        for row in rows
    ]


def revoke_sessions(session: Session, user_id: int, actor: AuthContext, client: ClientInfo) -> int:
    """Sign a person out everywhere. Returns how many sign-ins were ended."""
    user = get_user(session, user_id)
    now = auth_service.utcnow()
    revoked = _revoke_sessions(session, user.id, now)
    if revoked:
        audit_service.record(
            session,
            audit_service.SESSIONS_REVOKED,
            now=now,
            user_id=user.id,
            username=user.username,
            ip_address=client.ip_address,
            request_id=client.request_id,
            detail={"by": actor.user.id, "count": revoked},
        )
    session.flush()
    return revoked


def _start_of_day(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def list_audit_events(
    session: Session,
    params: PageParams,
    *,
    user_id: int | None,
    event: str | None,
    date_from: date | None,
    date_to: date | None,
) -> tuple[list[AuditEvent], int]:
    """The audit trail, newest first. Dates are whole UTC days and include both ends."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise DomainRuleViolation(
            "date_from must not be after date_to",
            details=[{"field": "date_from", "issue": "Later than date_to"}],
        )
    stmt = select(AuditEvent)
    if user_id is not None:
        stmt = stmt.where(AuditEvent.user_id == user_id)
    if event:
        stmt = stmt.where(AuditEvent.event == event)
    if date_from is not None:
        stmt = stmt.where(AuditEvent.created_at >= _start_of_day(date_from))
    if date_to is not None:
        stmt = stmt.where(AuditEvent.created_at < _start_of_day(date_to + timedelta(days=1)))
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return list(rows), total
