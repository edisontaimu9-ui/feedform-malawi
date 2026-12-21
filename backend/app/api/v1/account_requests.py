"""Deciding on requests for an account. Every route here is for administrators."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.access import AS_ADMIN
from app.api.deps import ClientDep, DbSession
from app.db.models.auth import AccountRequest
from app.schemas.common import DbId, Page, PageParams
from app.schemas.user import AccountRequestOut, ApproveRequest, RequestStatus
from app.services import account_request_service as svc
from app.services.auth_service import AuthContext

router = APIRouter(prefix="/account-requests", tags=["account requests"])
Paging = Annotated[PageParams, Depends()]


@router.get("", response_model=Page[AccountRequestOut], dependencies=[AS_ADMIN])
def list_requests(
    session: DbSession, params: Paging, status: RequestStatus = "pending"
) -> Page[AccountRequestOut]:
    """Requests for an account, oldest first. Waiting requests unless another status is asked."""
    items, total = svc.list_requests(session, params, status)
    return Page(
        items=[AccountRequestOut.model_validate(i) for i in items],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("/{request_id}/approve", response_model=AccountRequestOut)
def approve_request(
    request_id: DbId,
    data: ApproveRequest,
    session: DbSession,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> AccountRequest:
    """Create the account with the chosen role. The person signs in with the password they chose."""
    request = svc.approve(session, request_id, data.role, context, client)
    session.commit()
    return request


@router.post("/{request_id}/reject", response_model=AccountRequestOut)
def reject_request(
    request_id: DbId,
    session: DbSession,
    context: Annotated[AuthContext, AS_ADMIN],
    client: ClientDep,
) -> AccountRequest:
    request = svc.reject(session, request_id, context, client)
    session.commit()
    return request
