from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.content_filter import validate_public_text_field
from app.core.enums import ErrorCode, UserRole
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    verify_invite_code,
    verify_password,
    verify_turnstile_token,
)
from app.db.base import utc_now
from app.models.user import User
from app.schemas.auth import (
    AuthTokenOut,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UpdateNicknameRequest,
    UserMeOut,
)

# Precomputed Argon2 hash used to equalize login response timing for non-existent usernames
_DUMMY_PASSWORD_HASH = hash_password("timing-side-channel-equalization-dummy")


async def register_user(
    db: AsyncSession,
    payload: RegisterRequest,
    *,
    remote_ip: str | None = None,
) -> AuthTokenOut:
    verify_invite_code(payload.invite_code)
    await verify_turnstile_token(payload.turnstile_token, remote_ip=remote_ip)
    validate_public_text_field("站内昵称", payload.nickname)

    normalized_username = payload.username.lower()
    existing = await db.scalar(select(User.id).where(User.username == normalized_username))
    if existing is not None:
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="该用户名已被注册，请更换后重试",
            status_code=409,
        )

    user = User(
        username=normalized_username,
        nickname=payload.nickname,
        password_hash=hash_password(payload.password),
        role=UserRole.USER.value,
        is_banned=False,
        token_version=1,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="该用户名已被注册，请更换后重试",
            status_code=409,
        ) from exc

    await db.refresh(user)
    token = create_access_token(
        user_id=user.id,
        token_version=user.token_version,
        role=user.role,
    )
    return AuthTokenOut(access_token=token, user=UserMeOut.model_validate(user))


async def login_user(db: AsyncSession, payload: LoginRequest) -> AuthTokenOut:
    normalized_username = payload.username.strip().lower()
    user = await db.scalar(select(User).where(User.username == normalized_username))
    if user is None:
        # Equalize Argon2 verification cost to mitigate username timing enumeration
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="用户名或密码错误",
            status_code=401,
        )
    if not verify_password(payload.password, user.password_hash):
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="用户名或密码错误",
            status_code=401,
        )
    if user.is_banned:
        raise AppError(
            code=ErrorCode.ACCOUNT_BANNED,
            message="该账号已被封禁，无法登录",
            status_code=403,
        )

    token = create_access_token(
        user_id=user.id,
        token_version=user.token_version,
        role=user.role,
    )
    return AuthTokenOut(access_token=token, user=UserMeOut.model_validate(user))


async def update_my_nickname(
    db: AsyncSession,
    current_user: User,
    payload: UpdateNicknameRequest,
) -> UserMeOut:
    validate_public_text_field("站内昵称", payload.nickname)

    user = await db.scalar(
        select(User)
        .where(User.id == current_user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise AppError(code=ErrorCode.UNAUTHORIZED, message="账号不存在", status_code=401)

    user.nickname = payload.nickname
    user.updated_at = utc_now()
    await db.commit()
    await db.refresh(user)
    return UserMeOut.model_validate(user)


async def change_my_password(
    db: AsyncSession,
    current_user: User,
    payload: ChangePasswordRequest,
) -> AuthTokenOut:
    if payload.current_password == payload.new_password:
        raise AppError(
            code=ErrorCode.VALIDATION_ERROR,
            message="新密码不能与当前密码相同",
            status_code=400,
        )

    user = await db.scalar(
        select(User)
        .where(User.id == current_user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise AppError(code=ErrorCode.UNAUTHORIZED, message="账号不存在", status_code=401)

    if not verify_password(payload.current_password, user.password_hash):
        await db.rollback()
        raise AppError(
            code=ErrorCode.VALIDATION_ERROR,
            message="当前密码不正确",
            status_code=400,
        )

    # Invariant #5: Bump token_version to revoke all previously issued JWTs immediately
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    user.updated_at = utc_now()
    await db.commit()
    await db.refresh(user)

    fresh_token = create_access_token(
        user_id=user.id,
        token_version=user.token_version,
        role=user.role,
    )
    return AuthTokenOut(access_token=fresh_token, user=UserMeOut.model_validate(user))
