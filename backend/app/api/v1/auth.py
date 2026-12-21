from fastapi import APIRouter, Response

from app.api.deps import AuthDep, ClientDep, DbSession
from app.core.config import get_settings
from app.schemas.auth import (
    AuthUser,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    RegistrationReceived,
)
from app.services import account_request_service, auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

# The cookie is only sent to the API, never with requests for the web pages.
_COOKIE_PATH = "/api"


@router.post("/login", response_model=AuthUser)
def login(
    body: LoginRequest, response: Response, session: DbSession, client: ClientDep
) -> AuthUser:
    """Sign in. Sets the session cookie (HttpOnly, SameSite=Strict, Secure over HTTPS)."""
    user, token = auth_service.login(session, body.username, body.password, client)
    response.set_cookie(
        auth_service.SESSION_COOKIE,
        token,
        max_age=int(auth_service.SESSION_MAX.total_seconds()),
        path=_COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=get_settings().cookie_secure,
    )
    return AuthUser.model_validate(user)


@router.post("/register", response_model=RegistrationReceived, status_code=201)
def register(body: RegisterRequest, session: DbSession, client: ClientDep) -> RegistrationReceived:
    """Ask for an account. Public, but it only adds a request: nobody can sign in until an
    administrator approves it."""
    account_request_service.register(
        session, body.username, body.display_name, body.password, client
    )
    session.commit()
    return RegistrationReceived(status="pending", message=account_request_service.RECEIVED_MESSAGE)


@router.post("/logout", status_code=204, response_class=Response)
def logout(response: Response, context: AuthDep, session: DbSession, client: ClientDep) -> None:
    auth_service.logout(session, context, client)
    response.delete_cookie(
        auth_service.SESSION_COOKIE,
        path=_COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=get_settings().cookie_secure,
    )


@router.get("/me", response_model=AuthUser)
def me(context: AuthDep) -> AuthUser:
    return AuthUser.model_validate(context.user)


@router.post("/change-password", status_code=204, response_class=Response)
def change_password(
    body: ChangePasswordRequest, context: AuthDep, session: DbSession, client: ClientDep
) -> None:
    auth_service.change_password(session, context, body.current_password, body.new_password, client)
