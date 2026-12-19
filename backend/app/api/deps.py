import ipaddress
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import UnauthenticatedError
from app.db.session import get_db
from app.services import auth_service
from app.services.auth_service import AuthContext, ClientInfo

DbSession = Annotated[Session, Depends(get_db)]


def get_client_info(request: Request) -> ClientInfo:
    """The caller's address, browser and request id, for sessions and the audit trail."""
    ip_address: str | None = None
    header = get_settings().client_ip_header.strip()
    if header:
        # Several proxies add to this header; the last value is the one our own proxy wrote.
        last = request.headers.get(header, "").split(",")[-1].strip()
        try:
            ip_address = str(ipaddress.ip_address(last))
        except ValueError:
            ip_address = None
    if ip_address is None and request.client is not None:
        ip_address = request.client.host[:45]
    return ClientInfo(
        ip_address=ip_address,
        user_agent=request.headers.get("user-agent"),
        request_id=getattr(request.state, "request_id", None),
    )


def get_auth_context(request: Request, session: DbSession) -> AuthContext:
    """The signed-in person, from the session cookie. 401 when there is none or it has ended."""
    token = request.cookies.get(auth_service.SESSION_COOKIE)
    context = auth_service.authenticate(session, token) if token else None
    if context is None:
        raise UnauthenticatedError("Sign in to continue")
    return context


ClientDep = Annotated[ClientInfo, Depends(get_client_info)]
AuthDep = Annotated[AuthContext, Depends(get_auth_context)]
