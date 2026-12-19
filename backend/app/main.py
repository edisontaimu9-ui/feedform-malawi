import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app import __version__
from app.api.access import CLIENT_HEADER, AuditTarget, require_client_header
from app.api.deps import get_client_info
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.security import BodyLimitMiddleware, SecurityHeadersMiddleware, resolve_request_id
from app.db.session import open_session
from app.services import audit_service

logger = logging.getLogger("feedform.request")


def _write_data_change(
    app: FastAPI, request: Request, target: AuditTarget, status_code: int
) -> None:
    client = get_client_info(request)
    with open_session(app.dependency_overrides) as session:
        audit_service.record_data_change(
            session,
            user_id=target.user_id,
            username=target.username,
            method=request.method,
            path=request.url.path,
            status_code=status_code,
            route=target.route,
            ip_address=client.ip_address,
            request_id=client.request_id,
        )


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.app_debug)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = resolve_request_id(request.headers.get("X-Request-ID"))
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        target: AuditTarget | None = getattr(request.state, "audit_target", None)
        if target is not None and 200 <= response.status_code < 300:
            # The change is already saved, so a failure here must not turn a success into an
            # error that makes the person try again. It is logged loudly instead.
            try:
                await run_in_threadpool(
                    _write_data_change, request.app, request, target, response.status_code
                )
            except Exception:
                logger.exception(
                    "Audit trail write failed for %s %s", request.method, request.url.path
                )
        logger.info(
            "%s %s -> %s (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started) * 1000,
        )
        return response

    # Added from the inside out: the size limit sits inside CORS (so a refusal still carries the
    # CORS headers the browser needs to read it) and the security headers wrap everything.
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        # The sign-in cookie is sent from a development server on another port, so credentials
        # are allowed; that is safe only with an explicit list of origins, never "*".
        allow_credentials=True,
        allow_headers=["Content-Type", "X-Request-ID", CLIENT_HEADER],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    register_exception_handlers(app)
    app.include_router(
        api_router,
        prefix=settings.api_v1_prefix,
        dependencies=[Depends(require_client_header)],
    )
    return app


app = create_app()
