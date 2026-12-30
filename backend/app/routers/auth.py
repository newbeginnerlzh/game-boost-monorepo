from fastapi import APIRouter, Depends, Request, status

from app.core.config import get_settings
from app.core.deps import CurrentUser, DbSession
from app.core.rate_limit import enforce_rate_limit, extract_client_ip, ip_rate_limit_dependency
from app.schemas.auth import (
    AuthTokenOut,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UpdateNicknameRequest,
    UserMeOut,
)
from app.services.auth_service import (
    change_my_password,
    login_user,
    register_user,
    update_my_nickname,
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])

_register_rate_limit = ip_rate_limit_dependency(
    scope="auth_register",
    limit_getter=lambda: get_settings().RATE_LIMIT_REGISTER_PER_MIN,
    window_seconds=60,
)
_login_rate_limit = ip_rate_limit_dependency(
    scope="auth_login",
    limit_getter=lambda: get_settings().RATE_LIMIT_LOGIN_PER_MIN,
    window_seconds=60,
)


@auth_router.post(
    "/register",
    response_model=AuthTokenOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_register_rate_limit)],
    operation_id="registerUser",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: DbSession,
) -> AuthTokenOut:
    remote_ip = extract_client_ip(request)
    return await register_user(db, payload, remote_ip=remote_ip)


@auth_router.post(
    "/login",
    response_model=AuthTokenOut,
    dependencies=[Depends(_login_rate_limit)],
    operation_id="loginUser",
)
async def login(payload: LoginRequest, db: DbSession) -> AuthTokenOut:
    # Secondary per-username rate limit to mitigate distributed credential stuffing
    enforce_rate_limit(
        scope="auth_login_user",
        subject=payload.username.strip().lower(),
        limit=get_settings().RATE_LIMIT_LOGIN_USER_PER_MIN,
        window_seconds=60,
    )
    return await login_user(db, payload)


@auth_router.get(
    "/me",
    response_model=UserMeOut,
    operation_id="getCurrentUser",
)
async def me(current_user: CurrentUser) -> UserMeOut:
    return UserMeOut.model_validate(current_user)


@auth_router.patch(
    "/me/nickname",
    response_model=UserMeOut,
    operation_id="updateMyNickname",
)
async def patch_my_nickname(
    payload: UpdateNicknameRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> UserMeOut:
    enforce_rate_limit(
        scope="auth_update_nickname",
        subject=str(current_user.id),
        limit=5,
        window_seconds=60,
    )
    return await update_my_nickname(db, current_user, payload)


@auth_router.post(
    "/me/change-password",
    response_model=AuthTokenOut,
    operation_id="changeMyPassword",
)
async def post_change_password(
    payload: ChangePasswordRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> AuthTokenOut:
    enforce_rate_limit(
        scope="auth_change_password",
        subject=str(current_user.id),
        limit=5,
        window_seconds=60,
    )
    return await change_my_password(db, current_user, payload)
