from fastapi import APIRouter, Response

from app.api.deps import AuthDep, ClientDep, DbSession
from app.core.config import get_settings
from app.schemas.auth import AuthUser, ChangePasswordRequest, LoginRequest
from app.services import auth_service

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
