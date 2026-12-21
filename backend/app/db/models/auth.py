"""Users, login sessions and the audit trail (Phase 10B2a).

Design (docs/AUTHENTICATION.md): a person logs in with a username and password and receives a
random session token in an HttpOnly cookie. Only the SHA-256 hash of the token is stored, so a
copy of the database cannot be used to log in. A session can be revoked at any time. Nobody is
created by a migration: there is no default account and no default password.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.models.ingredient import _in_list

# Least to most powerful. What each may do is in docs/AUTHENTICATION.md.
ROLES = ("viewer", "nutritionist", "admin")


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in_list("role", ROLES), name="role_valid"),
        CheckConstraint("char_length(username) BETWEEN 3 AND 60", name="username_length"),
        # Usernames are stored in lower case, so a plain unique constraint is case-insensitive.
        CheckConstraint("username = lower(username)", name="username_lowercase"),
        CheckConstraint("char_length(display_name) BETWEEN 1 AND 100", name="display_name_length"),
        CheckConstraint("failed_login_count >= 0", name="failed_logins_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    # "scrypt$N$r$p$salt$hash" (see the password module). Never returned by the API.
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # Set when an administrator creates or resets the account: the person must choose their own.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AccountRequest(Base):
    """Somebody asked for an account and is waiting for an administrator to decide.

    Nothing here can sign in: the person has no row in `users` until an administrator approves
    the request. The password the person chose is kept only as a hash, only while the request is
    pending, and is copied to the new account on approval or thrown away on rejection.
    """

    __tablename__ = "account_requests"
    __table_args__ = (
        CheckConstraint(
            _in_list("status", ("pending", "approved", "rejected")), name="status_valid"
        ),
        CheckConstraint("char_length(username) BETWEEN 3 AND 60", name="username_length"),
        CheckConstraint("username = lower(username)", name="username_lowercase"),
        CheckConstraint("char_length(display_name) BETWEEN 1 AND 100", name="display_name_length"),
        CheckConstraint(
            "decided_role IS NULL OR " + _in_list("decided_role", ROLES), name="decided_role_valid"
        ),
        # A pending request carries the hash; a decided one does not.
        CheckConstraint(
            "(status = 'pending') = (password_hash IS NOT NULL)", name="hash_only_while_pending"
        ),
        CheckConstraint(
            "(status = 'pending') = (decided_at IS NULL)", name="decided_when_not_pending"
        ),
        # One open request per name; a rejected name may ask again.
        Index(
            "uq_account_requests_pending_username",
            "username",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_account_requests_status_requested_at", "status", "requested_at"),
        Index("ix_account_requests_decided_by_id", "decided_by_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60))
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(10), default="pending", server_default="pending")
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_role: Mapped[str | None] = mapped_column(String(20), nullable=True)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        Index("ix_user_sessions_user_id", "user_id"),
        Index("ix_user_sessions_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # SHA-256 (hex) of the random token in the person's cookie. The token is never stored.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)


class AuditEvent(Base):
    """Who did what, and when. Append-only: the application only ever inserts rows."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_created_at", "created_at"),
        Index("ix_audit_events_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Kept when the user is deleted, together with the name they had at the time.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    username: Mapped[str | None] = mapped_column(String(60), nullable=True)
    event: Mapped[str] = mapped_column(String(40))
    method: Mapped[str | None] = mapped_column(String(10), nullable=True)
    path: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status_code: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
