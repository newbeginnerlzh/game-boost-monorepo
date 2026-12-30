import logging
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings, get_settings
from app.core.enums import ErrorCode
from app.core.errors import _build_error_response, register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.core.security import _build_contact_cipher
from app.db.session import engine
from app.routers.admin import admin_router
from app.routers.applications import applications_router
from app.routers.auth import auth_router
from app.routers.games import games_router
from app.routers.health import health_router, meta_router
from app.routers.me import me_router
from app.routers.tasks import tasks_router
from app.routers.users import users_router

logger = logging.getLogger(__name__)
_SAFE_REQ_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info("Application startup complete")
    yield
    await engine.dispose()
    logger.info("Application shutdown complete")


def _validate_production_settings(cfg: Settings) -> None:
    if not cfg.is_production:
        return
    if cfg.DEBUG:
        raise RuntimeError("DEBUG must be false when APP_ENV=production")
    if len(cfg.SECRET_KEY) < 32 or "dev-only" in cfg.SECRET_KEY.lower():
        raise RuntimeError("SECRET_KEY must be a strong random secret (>=32 chars) in production")
    if not cfg.CORS_ORIGINS or any(origin == "*" for origin in cfg.CORS_ORIGINS):
        raise RuntimeError("CORS_ORIGINS must specify explicit allowed origins in production")
    # Ensure CONTACT_ENCRYPTION_KEY is explicitly configured and valid Fernet key(s)
    _build_contact_cipher(cfg)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    _validate_production_settings(cfg)
    configure_logging(debug=cfg.DEBUG and not cfg.is_production)

    app = FastAPI(
        title=cfg.APP_NAME,
        version="0.1.0",
        docs_url=None if cfg.is_production else "/docs",
        redoc_url=None if cfg.is_production else "/redoc",
        openapi_url=None if cfg.is_production else "/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        incoming = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming if _SAFE_REQ_ID_RE.match(incoming) else uuid4().hex
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        try:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    if int(content_length) > cfg.MAX_REQUEST_BODY_BYTES:
                        return _build_error_response(
                            status_code=413,
                            code=ErrorCode.VALIDATION_ERROR,
                            message="请求体过大，请精简提交内容",
                        )
                except ValueError:
                    return _build_error_response(
                        status_code=400,
                        code=ErrorCode.VALIDATION_ERROR,
                        message="无效的 Content-Length 请求头",
                    )

            if request.method in ("POST", "PUT", "PATCH"):
                body = await request.body()
                if len(body) > cfg.MAX_REQUEST_BODY_BYTES:
                    return _build_error_response(
                        status_code=413,
                        code=ErrorCode.VALIDATION_ERROR,
                        message="请求体过大，请精简提交内容",
                    )

            response: Response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if cfg.is_production:
                response.headers["Strict-Transport-Security"] = (
                    "max-age=31536000; includeSubDomains"
                )
                response.headers["Content-Security-Policy"] = (
                    "default-src 'none'; frame-ancestors 'none'"
                )
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "%s %s -> %s (%.2fms)",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(
        app,
        expose_debug_details=cfg.DEBUG and not cfg.is_production,
    )

    app.include_router(health_router)
    app.include_router(meta_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(auth_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(games_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(tasks_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(applications_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(me_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(users_router, prefix=cfg.API_V1_PREFIX)
    app.include_router(admin_router, prefix=cfg.API_V1_PREFIX)
    return app


app = create_app()
