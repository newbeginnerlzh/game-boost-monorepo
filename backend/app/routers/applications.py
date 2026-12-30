from fastapi import APIRouter

from app.core.deps import CurrentUser, DbSession
from app.schemas.matching import ApplicationSelfOut
from app.services.matching_service import withdraw_application

applications_router = APIRouter(prefix="/applications", tags=["applications"])


@applications_router.post(
    "/{application_id}/withdraw",
    response_model=ApplicationSelfOut,
    operation_id="withdrawApplication",
)
async def withdraw_my_application(
    application_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> ApplicationSelfOut:
    return await withdraw_application(db, current_user, application_id)
