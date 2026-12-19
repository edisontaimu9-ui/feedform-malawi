"""Reading the audit trail (Phase 10B2d). For administrators; nothing here can change it."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.access import AS_ADMIN
from app.api.deps import DbSession
from app.schemas.common import DbId, Page, PageParams
from app.schemas.user import AuditEventOut
from app.services import user_service as svc

router = APIRouter(prefix="/audit-events", tags=["audit"])
Paging = Annotated[PageParams, Depends()]


@router.get("", response_model=Page[AuditEventOut], dependencies=[AS_ADMIN])
def list_audit_events(
    session: DbSession,
    params: Paging,
    user_id: DbId | None = None,
    event: Annotated[str | None, Query(max_length=40)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[AuditEventOut]:
    """Newest first. `date_from` and `date_to` are UTC days and both are included."""
    items, total = svc.list_audit_events(
        session, params, user_id=user_id, event=event, date_from=date_from, date_to=date_to
    )
    return Page(
        items=[AuditEventOut.model_validate(i) for i in items],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )
