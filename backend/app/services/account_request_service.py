"""Asking for an account, and an administrator deciding (design: docs/AUTHENTICATION.md).

A request is not an account. The person has no row in `users` until an administrator approves, so
nothing about a pending request can sign in. The password the person chose is kept only as a
hash while the request is pending: approval copies it to the new account (the person already
chose their own password, so there is no temporary one), rejection throws it away.
"""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import passwords
from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError, TooManyAttemptsError
from app.db.models.auth import AccountRequest, AuditEvent, User
from app.schemas.common import PageParams
from app.services import audit_service, auth_service
from app.services.auth_service import AuthContext, ClientInfo

# One address may ask this many times an hour (a refused request counts as an ask), so the form
# cannot be used to fill the list or to find out which names are taken.
ADDRESS_LIMIT = 5
ADDRESS_WINDOW = timedelta(hours=1)
# However many addresses are used, the waiting list stops here until an administrator clears it.
MAX_PENDING = 100

RECEIVED_MESSAGE = (
    "Your request was received. An administrator must approve it before you can sign in."
)
_ASKED = (audit_service.ACCOUNT_REQUESTED, audit_service.ACCOUNT_REQUEST_REFUSED)


def _too_many(message: str) -> TooManyAttemptsError:
    return TooManyAttemptsError(
        message, headers={"Retry-After": str(int(ADDRESS_WINDOW.total_seconds()))}
    )


def register(
    session: Session, username: str, display_name: str, password: str, client: ClientInfo
) -> None:
    """Record a request (the caller commits). Anyone may ask; nothing is created but the request."""
    now = auth_service.utcnow()
    if client.ip_address is not None:
        asked = session.execute(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.event.in_(_ASKED),
                AuditEvent.ip_address == client.ip_address,
                AuditEvent.created_at > now - ADDRESS_WINDOW,
            )
        ).scalar_one()
        if asked >= ADDRESS_LIMIT:
            raise _too_many("Too many account requests from this address; try again later")

    name = auth_service.normalise_username(username)
    if not auth_service.USERNAME_PATTERN.fullmatch(name):
        raise DomainRuleViolation(
            "Username must be 3 to 60 characters: letters, digits, '.', '_' or '-', "
            "starting with a letter or digit",
            details=[{"field": "username", "issue": "Not a valid username"}],
        )
    shown = auth_service.clean_display_name(display_name)
    auth_service.check_password_rules(password, username=name, field="password")

    pending = session.execute(
        select(func.count()).select_from(AccountRequest).where(AccountRequest.status == "pending")
    ).scalar_one()
    if pending >= MAX_PENDING:
        raise _too_many("Account requests are not being accepted right now; ask an administrator")

    taken = (
        session.execute(select(User.id).where(User.username == name)).first() is not None
        or session.execute(
            select(AccountRequest.id).where(
                AccountRequest.username == name, AccountRequest.status == "pending"
            )
        ).first()
        is not None
    )
    if taken:
        # Written down and committed before refusing, so that probing names counts against the
        # address limit above.
        audit_service.record(
            session,
            audit_service.ACCOUNT_REQUEST_REFUSED,
            now=now,
            username=name,
            ip_address=client.ip_address,
            request_id=client.request_id,
            detail={"reason": "username_taken"},
        )
        session.commit()
        raise ConflictError(
            "That username is not available; choose another",
            details=[{"field": "username", "issue": "Not available"}],
        )

    request = AccountRequest(
        username=name,
        display_name=shown,
        password_hash=passwords.hash_password(password),
        status="pending",
        requested_at=now,
        ip_address=client.ip_address,
    )
    session.add(request)
    session.flush()
    audit_service.record(
        session,
        audit_service.ACCOUNT_REQUESTED,
        now=now,
        username=name,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"request_id": request.id},
    )


def list_requests(
    session: Session, params: PageParams, status: str
) -> tuple[list[AccountRequest], int]:
    """Oldest first, so the person who has waited longest is at the top."""
    stmt = select(AccountRequest)
    if status != "all":
        stmt = stmt.where(AccountRequest.status == status)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(AccountRequest.requested_at, AccountRequest.id)
        .offset(params.offset)
        .limit(params.page_size)
    ).all()
    return list(rows), total


def _get_pending(session: Session, request_id: int) -> AccountRequest:
    request = session.execute(
        select(AccountRequest).where(AccountRequest.id == request_id).with_for_update()
    ).scalar_one_or_none()
    if request is None:
        raise NotFoundError("Account request not found")
    if request.status != "pending":
        raise ConflictError(f"This request was already {request.status}")
    return request


def approve(
    session: Session, request_id: int, role: str, actor: AuthContext, client: ClientInfo
) -> AccountRequest:
    """Make the account, with the role chosen here and the password the person chose."""
    # The role is one of ROLES: the request schema only accepts those, and the table checks it.
    request = _get_pending(session, request_id)
    assert request.password_hash is not None  # guaranteed by the table for a pending request
    if session.execute(select(User.id).where(User.username == request.username)).first():
        raise ConflictError(
            "An account with this username now exists; reject this request",
        )
    now = auth_service.utcnow()
    user = User(
        username=request.username,
        display_name=request.display_name,
        password_hash=request.password_hash,
        role=role,
        must_change_password=False,
        password_changed_at=now,
    )
    session.add(user)
    session.flush()
    request.status = "approved"
    request.password_hash = None
    request.decided_at = now
    request.decided_by_id = actor.user.id
    request.decided_role = role
    audit_service.record(
        session,
        audit_service.ACCOUNT_APPROVED,
        now=now,
        user_id=user.id,
        username=user.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"role": role, "by": actor.user.id, "account_request_id": request.id},
    )
    session.flush()
    return request


def reject(
    session: Session, request_id: int, actor: AuthContext, client: ClientInfo
) -> AccountRequest:
    """Turn the request down and throw away the password hash. The name may ask again."""
    request = _get_pending(session, request_id)
    now = auth_service.utcnow()
    request.status = "rejected"
    request.password_hash = None
    request.decided_at = now
    request.decided_by_id = actor.user.id
    audit_service.record(
        session,
        audit_service.ACCOUNT_REJECTED,
        now=now,
        username=request.username,
        ip_address=client.ip_address,
        request_id=client.request_id,
        detail={"by": actor.user.id, "account_request_id": request.id},
    )
    session.flush()
    return request
