from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ErrorCode, UserRole
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User

_bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[AsyncSession, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]


async def _load_verified_user(token: str, db: AsyncSession) -> User:
    payload = decode_access_token(token)
    raw_sub = payload.get("sub")
    raw_ver = payload.get("ver")
    try:
        user_id = int(str(raw_sub))
        token_ver = int(str(raw_ver))
    except (TypeError, ValueError) as exc:
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="登录凭证格式无效，请重新登录",
            status_code=401,
        ) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="账号不存在或登录凭证已失效",
            status_code=401,
        )
    if user.is_banned:
        raise AppError(
            code=ErrorCode.ACCOUNT_BANNED,
            message="该账号已被封禁，无法继续操作",
            status_code=403,
        )
    if user.token_version != token_ver:
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="登录凭证已失效（密码已变更或被强制下线），请重新登录",
            status_code=401,
        )
    return user


async def get_current_user(credentials: BearerCredentials, db: DbSession) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError(
            code=ErrorCode.UNAUTHORIZED,
            message="请先登录后再操作",
            status_code=401,
        )
    return await _load_verified_user(credentials.credentials, db)


async def get_optional_current_user(credentials: BearerCredentials, db: DbSession) -> User | None:
    if credentials is None or not credentials.credentials:
        return None
    return await _load_verified_user(credentials.credentials, db)


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalCurrentUser = Annotated[User | None, Depends(get_optional_current_user)]


async def require_admin(current_user: CurrentUser) -> User:
    if current_user.role != UserRole.ADMIN.value:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅管理员可执行此操作",
            status_code=403,
        )
    return current_user


AdminUser = Annotated[User, Depends(require_admin)]
