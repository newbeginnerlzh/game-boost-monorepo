from typing import Annotated

from fastapi import APIRouter, Query

from app.core.deps import CurrentUser, DbSession
from app.core.enums import ApplicationStatus, TaskStatus
from app.schemas.matching import MyApplicationListOut, MyTaskListOut
from app.services.matching_service import list_my_applications, list_my_tasks

me_router = APIRouter(prefix="/me", tags=["me"])


@me_router.get(
    "/tasks",
    response_model=MyTaskListOut,
    operation_id="listMyTasks",
)
async def my_tasks(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> MyTaskListOut:
    return await list_my_tasks(
        db,
        current_user,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@me_router.get(
    "/applications",
    response_model=MyApplicationListOut,
    operation_id="listMyApplications",
)
async def my_applications(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> MyApplicationListOut:
    return await list_my_applications(
        db,
        current_user,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
