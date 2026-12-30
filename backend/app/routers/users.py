from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import get_settings
from app.core.deps import DbSession
from app.core.rate_limit import ip_rate_limit_dependency
from app.schemas.review import UserPublicProfileOut
from app.services.review_service import get_user_public_profile

users_router = APIRouter(prefix="/users", tags=["users"])

_profile_rate_limit = ip_rate_limit_dependency(
    scope="user_public_profile",
    limit_getter=lambda: get_settings().RATE_LIMIT_PROFILE_PER_MIN,
    window_seconds=60,
)


@users_router.get(
    "/{user_id}/profile",
    response_model=UserPublicProfileOut,
    dependencies=[Depends(_profile_rate_limit)],
    operation_id="getUserPublicProfile",
)
async def user_public_profile(
    user_id: int,
    db: DbSession,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> UserPublicProfileOut:
    return await get_user_public_profile(db, user_id, page=page, page_size=page_size)
