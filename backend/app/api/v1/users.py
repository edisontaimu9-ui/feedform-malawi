"""User administration (Phase 10B2d). Every route here is for administrators."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.access import AS_ADMIN
from app.api.deps import ClientDep, DbSession
from app.db.models.auth import User
from app.schemas.common import DbId, Page, PageParams
from app.schemas.user import (
    PasswordReset,
    Role,
    SessionOut,
    UserCreate,
    UserOut,
    UserStatus,
    UserUpdate,
)
from app.services import user_service as svc
from app.services.auth_service import AuthContext

router = APIRouter(prefix="/users", tags=["users"])
Paging = Annotated[PageParams, Depends()]


@router.get("", response_model=Page[UserOut], dependencies=[AS_ADMIN])
def list_users(
    session: DbSession,
    params: Paging,
    q: str | None = None,
    role: Role | None = None,
    status: UserStatus = "all",
) -> Page[UserOut]:
    items, total = svc.list_users(session, params, q, role, status)
    return Page(
        items=[UserOut.model_validate(i) for i in items],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("", response_model=UserOut, status_code=201)
def create_user(
    data: UserCreate,
    session: DbSession,
    response: Response,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> User:
    """Add an account with a temporary password; the person must choose their own."""
    user = svc.create_user(session, data, context, client)
    session.commit()
    response.headers["Location"] = f"/users/{user.id}"
    return user


@router.get("/{user_id}", response_model=UserOut, dependencies=[AS_ADMIN])
def read_user(user_id: DbId, session: DbSession) -> User:
    return svc.get_user(session, user_id)


@router.patch("/{user_id}", response_model=UserOut)
def patch_user(
    user_id: DbId,
    data: UserUpdate,
    session: DbSession,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> User:
    """Change the display name, the role or whether the account is active.

    The last active administrator cannot be deactivated or demoted (409).
    """
    user = svc.update_user(session, user_id, data, context, client)
    session.commit()
    return user


@router.post("/{user_id}/reset-password", response_model=UserOut)
def reset_password(
    user_id: DbId,
    data: PasswordReset,
    session: DbSession,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> User:
    """Set a new temporary password, end the person's sign-ins and lift any lock."""
    user = svc.reset_password(session, user_id, data.password, context, client)
    session.commit()
    return user


@router.post("/{user_id}/unlock", response_model=UserOut)
def unlock_user(
    user_id: DbId,
    session: DbSession,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> User:
    user = svc.unlock_user(session, user_id, context, client)
    session.commit()
    return user


@router.get("/{user_id}/sessions", response_model=list[SessionOut], dependencies=[AS_ADMIN])
def list_sessions(user_id: DbId, session: DbSession) -> list[SessionOut]:
    return svc.list_sessions(session, user_id)


@router.delete("/{user_id}/sessions", status_code=204)
def revoke_sessions(
    user_id: DbId,
    session: DbSession,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> Response:
    """Sign the person out everywhere."""
    svc.revoke_sessions(session, user_id, context, client)
    session.commit()
    return Response(status_code=204)
