"""The audit trail (Phase 10B2b): who did what, and when. Rows are only ever inserted."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.models.auth import AuditEvent

# Event names. The login code writes the first seven; DATA_CHANGED is written once per
# successful change to data (10B2c); the last four are what an administrator does to accounts
# (10B2d).
LOGIN = "login"
LOGIN_FAILED = "login_failed"
ACCOUNT_LOCKED = "account_locked"
LOGOUT = "logout"
PASSWORD_CHANGED = "password_changed"
PASSWORD_CHANGE_FAILED = "password_change_failed"
USER_CREATED = "user_created"
DATA_CHANGED = "data_changed"
USER_UPDATED = "user_updated"
PASSWORD_RESET = "password_reset"
ACCOUNT_UNLOCKED = "account_unlocked"
SESSIONS_REVOKED = "sessions_revoked"
# Asking for an account, and what an administrator decides about it.
ACCOUNT_REQUESTED = "account_requested"
ACCOUNT_REQUEST_REFUSED = "account_request_refused"
ACCOUNT_APPROVED = "account_approved"
ACCOUNT_REJECTED = "account_rejected"


def record(
    session: Session,
    event: str,
    *,
    now: datetime,
    user_id: int | None = None,
    username: str | None = None,
    ip_address: str | None = None,
    request_id: str | None = None,
    method: str | None = None,
    path: str | None = None,
    status_code: int | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """Add one event to the session. The caller commits, together with whatever it records."""
    session.add(
        AuditEvent(
            created_at=now,
            user_id=user_id,
            username=username,
            event=event,
            method=method,
            path=None if path is None else path[:300],
            status_code=status_code,
            request_id=request_id,
            ip_address=ip_address,
            detail=detail,
        )
    )


def record_data_change(
    session: Session,
    *,
    user_id: int,
    username: str,
    method: str,
    path: str,
    status_code: int,
    route: str | None,
    ip_address: str | None,
    request_id: str | None,
) -> None:
    """One event for a successful change to data, committed on its own."""
    record(
        session,
        DATA_CHANGED,
        now=datetime.now(UTC),
        user_id=user_id,
        username=username,
        ip_address=ip_address,
        request_id=request_id,
        method=method,
        path=path,
        status_code=status_code,
        detail=None if route is None else {"route": route},
    )
    session.commit()
