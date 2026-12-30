from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.core.config import get_settings
from app.core.deps import CurrentUser, DbSession, OptionalCurrentUser
from app.core.enums import TaskStatus
from app.core.rate_limit import enforce_rate_limit, extract_client_ip
from app.schemas.contract import TaskDetailCapabilitiesOut, TaskPublicOut
from app.schemas.matching import (
    AcceptApplicationRequest,
    ApplicationSelfOut,
    ApplyTaskRequest,
    PosterApplicationItemOut,
)
from app.schemas.moderation import CreateReportRequest, ReportSubmitOut
from app.schemas.review import CreateReviewRequest, ReviewOut
from app.schemas.task import (
    TaskCreateRequest,
    TaskEditDraftOut,
    TaskListOut,
    TaskUpdateRequest,
)
from app.services.matching_service import (
    accept_application,
    apply_for_task,
    cancel_task,
    complete_task,
    list_task_applications_for_poster,
    reopen_task,
)
from app.services.moderation_service import submit_task_report
from app.services.review_service import create_task_review
from app.services.task_service import (
    create_task,
    get_task_detail,
    get_task_edit_draft,
    list_public_tasks,
    update_task,
)

tasks_router = APIRouter(prefix="/tasks", tags=["tasks"])


@tasks_router.get(
    "",
    response_model=TaskListOut,
    operation_id="listTasks",
)
async def list_tasks(
    request: Request,
    db: DbSession,
    game_name: Annotated[str | None, Query(max_length=64)] = None,
    game_option_id: Annotated[int | None, Query(gt=0)] = None,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    keyword: Annotated[str | None, Query(max_length=64)] = None,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> TaskListOut:
    if keyword and keyword.strip():
        enforce_rate_limit(
            scope="task_keyword_search",
            subject=extract_client_ip(request),
            limit=get_settings().RATE_LIMIT_SEARCH_PER_MIN,
            window_seconds=60,
        )
    return await list_public_tasks(
        db,
        game_name=game_name,
        game_option_id=game_option_id,
        status_filter=status_filter,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )


@tasks_router.post(
    "",
    response_model=TaskPublicOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTask",
)
async def publish_task(
    payload: TaskCreateRequest,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskPublicOut:
    enforce_rate_limit(
        scope="task_create",
        subject=str(current_user.id),
        limit=get_settings().RATE_LIMIT_TASK_CREATE_PER_MIN,
        window_seconds=60,
    )
    remote_ip = extract_client_ip(request)
    return await create_task(db, current_user, payload, remote_ip=remote_ip)


@tasks_router.get(
    "/{task_id}",
    response_model=TaskDetailCapabilitiesOut,
    operation_id="getTaskDetail",
)
async def task_detail(
    task_id: int,
    current_user: OptionalCurrentUser,
    db: DbSession,
) -> TaskDetailCapabilitiesOut:
    return await get_task_detail(db, task_id, current_user)


@tasks_router.get(
    "/{task_id}/edit-draft",
    response_model=TaskEditDraftOut,
    operation_id="getTaskEditDraft",
)
async def task_edit_draft(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskEditDraftOut:
    return await get_task_edit_draft(db, current_user, task_id)


@tasks_router.patch(
    "/{task_id}",
    response_model=TaskPublicOut,
    operation_id="updateTask",
)
async def edit_task(
    task_id: int,
    payload: TaskUpdateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskPublicOut:
    enforce_rate_limit(
        scope="task_edit",
        subject=str(current_user.id),
        limit=get_settings().RATE_LIMIT_TASK_EDIT_PER_MIN,
        window_seconds=60,
    )
    return await update_task(db, current_user, task_id, payload)


@tasks_router.post(
    "/{task_id}/applications",
    response_model=ApplicationSelfOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="applyForTask",
)
async def submit_application(
    task_id: int,
    payload: ApplyTaskRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> ApplicationSelfOut:
    enforce_rate_limit(
        scope="task_apply",
        subject=str(current_user.id),
        limit=get_settings().RATE_LIMIT_APPLY_PER_MIN,
        window_seconds=60,
    )
    return await apply_for_task(db, current_user, task_id, payload)


@tasks_router.get(
    "/{task_id}/applications",
    response_model=list[PosterApplicationItemOut],
    operation_id="listTaskApplications",
)
async def task_applications(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> list[PosterApplicationItemOut]:
    return await list_task_applications_for_poster(db, current_user, task_id)


@tasks_router.post(
    "/{task_id}/accept",
    response_model=TaskDetailCapabilitiesOut,
    operation_id="acceptTaskApplication",
)
async def accept_task_applicant(
    task_id: int,
    payload: AcceptApplicationRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskDetailCapabilitiesOut:
    return await accept_application(db, current_user, task_id, payload.application_id)


@tasks_router.post(
    "/{task_id}/complete",
    response_model=TaskDetailCapabilitiesOut,
    operation_id="completeTask",
)
async def mark_task_completed(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskDetailCapabilitiesOut:
    return await complete_task(db, current_user, task_id)


@tasks_router.post(
    "/{task_id}/reopen",
    response_model=TaskDetailCapabilitiesOut,
    operation_id="reopenTask",
)
async def reopen_matched_task(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskDetailCapabilitiesOut:
    return await reopen_task(db, current_user, task_id)


@tasks_router.post(
    "/{task_id}/cancel",
    response_model=TaskDetailCapabilitiesOut,
    operation_id="cancelTask",
)
async def cancel_user_task(
    task_id: int,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskDetailCapabilitiesOut:
    return await cancel_task(db, current_user, task_id)


@tasks_router.post(
    "/{task_id}/reviews",
    response_model=ReviewOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTaskReview",
)
async def review_completed_task(
    task_id: int,
    payload: CreateReviewRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> ReviewOut:
    return await create_task_review(db, current_user, task_id, payload)


@tasks_router.post(
    "/{task_id}/reports",
    response_model=ReportSubmitOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="reportTask",
)
async def report_suspicious_task(
    task_id: int,
    payload: CreateReportRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> ReportSubmitOut:
    enforce_rate_limit(
        scope="task_report_daily",
        subject=str(current_user.id),
        limit=get_settings().RATE_LIMIT_REPORT_PER_DAY,
        window_seconds=86400,
    )
    return await submit_task_report(db, current_user, task_id, payload)
