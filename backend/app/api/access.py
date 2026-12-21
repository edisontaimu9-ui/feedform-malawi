"""Who may call what (Phase 10B2c). Design: docs/AUTHENTICATION.md.

Every route names the lowest role it needs with one of `AS_VIEWER`, `AS_NUTRITIONIST` or
`AS_ADMIN`, or is on the short public list below. The test `test_access_10b2c.py` reads the
whole API and fails for a route that is on neither, so a new endpoint cannot be left open by
mistake. Nothing is allowed by default: a role this file does not know gets nothing.
"""

from dataclasses import dataclass
from typing import Any

from fastapi import Depends, Request

from app.api.deps import AuthDep
from app.core.config import get_settings
from app.core.errors import ClientHeaderMissingError, ForbiddenError, PasswordChangeRequiredError
from app.services.auth_service import AuthContext

VIEWER = "viewer"
NUTRITIONIST = "nutritionist"
ADMIN = "admin"

# Least to most powerful. A role includes everything the roles before it may do.
_RANK = {VIEWER: 0, NUTRITIONIST: 1, ADMIN: 2}

# A browser adds a custom header to a cross-site request only if the CORS allow-list permits it,
# so asking for this header on every request that changes something stops cross-site forgery.
CLIENT_HEADER = "X-FeedForm-Client"
CLIENT_HEADER_VALUE = "1"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Routes that need no login (the paths are relative to the API prefix). The test checks this list
# against the real API, so it cannot drift.
PUBLIC_ROUTES = frozenset(
    {
        ("GET", "/health"),
        ("GET", "/health/ready"),
        ("GET", "/meta/version"),
        ("POST", "/auth/login"),
        ("POST", "/auth/register"),
    }
)
# Routes for any signed-in person, whatever their role, including one who must still change a
# temporary password (they have to be able to do exactly this, and sign out).
SIGNED_IN_ROUTES = frozenset(
    {
        ("POST", "/auth/logout"),
        ("GET", "/auth/me"),
        ("POST", "/auth/change-password"),
    }
)


@dataclass(frozen=True)
class AuditTarget:
    """Left on the request for the code that writes the audit trail once the response is known."""

    user_id: int
    username: str
    route: str | None


def has_role(role: str, minimum: str) -> bool:
    """True when `role` is at least `minimum`. An unknown role is never enough."""
    if role not in _RANK or minimum not in _RANK:
        return False
    return _RANK[role] >= _RANK[minimum]


def require_client_header(request: Request) -> None:
    """Refuse any request that changes data unless it carries `X-FeedForm-Client: 1`."""
    if (
        request.method not in SAFE_METHODS
        and request.headers.get(CLIENT_HEADER) != CLIENT_HEADER_VALUE
    ):
        raise ClientHeaderMissingError(f"Requests that change data must send {CLIENT_HEADER}: 1")


def require_role(minimum: str) -> Any:
    """A dependency that lets through a signed-in person whose role is at least `minimum`."""
    if minimum not in _RANK:
        raise ValueError(f"Unknown role: {minimum}")

    def check(request: Request, context: AuthDep) -> AuthContext:
        user = context.user
        # Before anything else, a person with a temporary password may only change it.
        if user.must_change_password:
            raise PasswordChangeRequiredError(
                "You must change your password before you can use the application"
            )
        if not has_role(user.role, minimum):
            raise ForbiddenError(f"This needs the {minimum} role or higher; you are {user.role}")
        # What a person with at least the nutritionist role does with POST, PUT, PATCH or DELETE
        # changes data; the audit trail records it when the request succeeds.
        if request.method not in SAFE_METHODS and has_role(minimum, NUTRITIONIST):
            route_path = getattr(request.scope.get("route"), "path", None)
            request.state.audit_target = AuditTarget(
                user_id=user.id,
                username=user.username,
                # The route as written in the code, e.g. /suppliers/{supplier_id}, so that all
                # changes to one kind of record can be found whatever the id.
                route=None
                if route_path is None
                else route_path.removeprefix(get_settings().api_v1_prefix),
            )
        return context

    check.__name__ = f"require_{minimum}"
    return Depends(check)


AS_VIEWER = require_role(VIEWER)
AS_NUTRITIONIST = require_role(NUTRITIONIST)
AS_ADMIN = require_role(ADMIN)
