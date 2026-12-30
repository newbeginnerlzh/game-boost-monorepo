from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.enums import (
    AllowedAction,
    ApplicationCloseReason,
    ApplicationStatus,
    ErrorCode,
    ReportHandleStatus,
    ReviewRating,
    TaskStatus,
    TaskVisibility,
    UserRole,
    ViewerRole,
)
from app.core.errors import AppError
from app.core.state_machine import (
    APPLICATION_ALLOWED_TRANSITIONS,
    AUTO_HIDE_REPORT_THRESHOLD,
    MAX_TASK_REOPEN_COUNT,
    REPORT_ACCOUNT_MIN_AGE_HOURS,
    TASK_ALLOWED_TRANSITIONS,
)
from app.db.session import ping_db
from app.schemas.auth import PublicConfigOut
from app.schemas.common import HealthResponse, ReadyResponse
from app.schemas.contract import ContractsSnapshotOut

health_router = APIRouter(tags=["health"])
meta_router = APIRouter(prefix="/meta", tags=["meta"])


@health_router.get("/healthz", response_model=HealthResponse, operation_id="getHealthz")
async def healthz() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        env=settings.APP_ENV,
        version="0.1.0",
    )


@health_router.get(
    "/readyz",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse}},
    operation_id="getReadyz",
)
async def readyz(request: Request) -> ReadyResponse | JSONResponse:
    ok, err = await ping_db()
    if ok:
        return ReadyResponse(
            status="ready",
            database="ok",
            database_dialect="mysql",
            detail=None,
        )
    # Hide internal exception class names in production
    is_prod = request.app.openapi_url is None
    payload = ReadyResponse(
        status="degraded",
        database="error",
        database_dialect="mysql",
        detail=None if is_prod else err,
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(mode="json"),
    )


@meta_router.get(
    "/contracts",
    response_model=ContractsSnapshotOut,
    operation_id="getContractsSnapshot",
)
async def get_contracts(request: Request) -> ContractsSnapshotOut:
    # Do not expose internal anti-abuse thresholds in production
    if request.app.openapi_url is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="Not Found", status_code=404)
    return ContractsSnapshotOut(
        api_version="v1.1",
        user_roles=list(UserRole),
        task_statuses=list(TaskStatus),
        task_visibilities=list(TaskVisibility),
        application_statuses=list(ApplicationStatus),
        application_close_reasons=list(ApplicationCloseReason),
        review_ratings=list(ReviewRating),
        report_handle_statuses=list(ReportHandleStatus),
        viewer_roles=list(ViewerRole),
        allowed_actions=list(AllowedAction),
        error_codes=list(ErrorCode),
        task_transitions={k: sorted(v) for k, v in TASK_ALLOWED_TRANSITIONS.items()},
        application_transitions={k: sorted(v) for k, v in APPLICATION_ALLOWED_TRANSITIONS.items()},
        max_task_reopen_count=MAX_TASK_REOPEN_COUNT,
        auto_hide_report_threshold=AUTO_HIDE_REPORT_THRESHOLD,
        report_account_min_age_hours=REPORT_ACCOUNT_MIN_AGE_HOURS,
    )


@meta_router.get(
    "/public-config",
    response_model=PublicConfigOut,
    operation_id="getPublicConfig",
)
async def get_public_config() -> PublicConfigOut:
    settings = get_settings()
    return PublicConfigOut(
        invite_code_required=settings.INVITE_CODE_REQUIRED,
        turnstile_enabled=settings.TURNSTILE_ENABLED,
    )
