from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.content_filter import validate_public_text_field
from app.core.enums import (
    ApplicationCloseReason,
    ApplicationStatus,
    AuditActorType,
    ErrorCode,
    TaskStatus,
    TaskVisibility,
    UserRole,
)
from app.core.errors import AppError
from app.core.security import encrypt_contact
from app.core.state_machine import MAX_TASK_REOPEN_COUNT
from app.db.base import utc_now
from app.models.game_option import GameOption
from app.models.task import Task
from app.models.task_application import TaskApplication
from app.models.user import User
from app.schemas.common import PageMeta
from app.schemas.contract import TaskDetailCapabilitiesOut
from app.schemas.matching import (
    ApplicationSelfOut,
    ApplyTaskRequest,
    MyApplicationItemOut,
    MyApplicationListOut,
    MyTaskItemOut,
    MyTaskListOut,
    PosterApplicationItemOut,
)
from app.services.moderation_service import append_audit_log
from app.services.task_service import _to_public_task, get_task_detail


async def apply_for_task(
    db: AsyncSession,
    current_user: User,
    task_id: int,
    payload: ApplyTaskRequest,
) -> ApplicationSelfOut:
    validate_public_text_field("申请说明", payload.pitch_message)

    # Lock task row first (Invariant #6) so status cannot flip to IN_PROGRESS mid-apply
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)
    if task.poster_id == current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="不能申请自己发布的任务",
            status_code=403,
        )
    if task.status != TaskStatus.OPEN.value or task.visibility != TaskVisibility.VISIBLE.value:
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="当前任务不在招募中，无法提交申请",
            status_code=409,
        )

    application = TaskApplication(
        task_id=task.id,
        applicant_id=current_user.id,
        applicant_contact=encrypt_contact(payload.applicant_contact),
        pitch_message=payload.pitch_message,
        status=ApplicationStatus.PENDING.value,
    )
    db.add(application)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="你对该任务已有进行中的申请，请勿重复提交",
            status_code=409,
        ) from exc

    await db.refresh(application)
    return ApplicationSelfOut.model_validate(application)


async def withdraw_application(
    db: AsyncSession,
    current_user: User,
    application_id: int,
) -> ApplicationSelfOut:
    # Step 1: Discover task_id without holding lock, then lock in fixed order:
    # tasks PK row FIRST -> task_applications PK row SECOND (prevents TOCTOU & deadlock!)
    app_meta = (
        await db.execute(
            select(TaskApplication.task_id, TaskApplication.applicant_id).where(
                TaskApplication.id == application_id
            )
        )
    ).first()
    if app_meta is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="申请记录不存在", status_code=404)

    task_id, applicant_id = app_meta
    if applicant_id != current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅申请者本人可撤回该申请",
            status_code=403,
        )

    # Lock parent task first (strictly matches accept_application lock order)
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)

    app_row = await db.scalar(
        select(TaskApplication)
        .where(TaskApplication.id == application_id, TaskApplication.task_id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if app_row is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="申请记录不存在", status_code=404)

    if app_row.status != ApplicationStatus.PENDING.value:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="仅待选状态的申请可以撤回（可能已被选定或已关闭）",
            status_code=409,
        )

    app_row.status = ApplicationStatus.WITHDRAWN.value
    app_row.updated_at = utc_now()
    await db.commit()
    await db.refresh(app_row)
    return ApplicationSelfOut.model_validate(app_row)


async def list_task_applications_for_poster(
    db: AsyncSession,
    current_user: User,
    task_id: int,
) -> list[PosterApplicationItemOut]:
    task = await db.get(Task, task_id)
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)

    if task.poster_id != current_user.id and current_user.role != UserRole.ADMIN.value:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅发单人本人可查看该任务的申请列表",
            status_code=403,
        )

    status_priority = case(
        (TaskApplication.status == ApplicationStatus.ACCEPTED.value, 0),
        (TaskApplication.status == ApplicationStatus.PENDING.value, 1),
        else_=2,
    )
    rows = (
        await db.execute(
            select(TaskApplication, User)
            .join(User, TaskApplication.applicant_id == User.id)
            .where(TaskApplication.task_id == task_id)
            .order_by(status_priority.asc(), TaskApplication.created_at.desc())
        )
    ).all()

    return [
        PosterApplicationItemOut(
            id=app_row.id,
            task_id=app_row.task_id,
            applicant_id=app_row.applicant_id,
            applicant_nickname=applicant.nickname,
            applicant_completed_as_booster=applicant.completed_as_booster,
            applicant_good_review_count=applicant.good_review_count,
            applicant_bad_review_count=applicant.bad_review_count,
            pitch_message=app_row.pitch_message,
            status=ApplicationStatus(app_row.status),
            close_reason=(
                ApplicationCloseReason(app_row.close_reason) if app_row.close_reason else None
            ),
            created_at=app_row.created_at,
        )
        for app_row, applicant in rows
    ]


async def accept_application(
    db: AsyncSession,
    current_user: User,
    task_id: int,
    application_id: int,
) -> TaskDetailCapabilitiesOut:
    # Invariant #6: Lock tasks PK row FIRST, then task_applications PK row
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)
    if task.poster_id != current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅发单人本人可选定打手",
            status_code=403,
        )
    if task.visibility != TaskVisibility.VISIBLE.value or task.status != TaskStatus.OPEN.value:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="任务当前状态不可选定打手（可能已选人或已下架）",
            status_code=409,
        )

    # Anti-contact-harvesting circuit breaker for excessive post-match cancels/reopens
    max_cancels = get_settings().MAX_POSTER_CANCEL_AFTER_MATCH
    if current_user.cancel_after_match_count >= max_cancels:
        append_audit_log(
            db,
            actor_id=None,
            actor_type=AuditActorType.SYSTEM,
            action="CONTACT_HARVEST_GUARD_BLOCKED",
            target_type="user",
            target_id=current_user.id,
            detail={
                "task_id": task_id,
                "cancel_after_match_count": current_user.cancel_after_match_count,
                "limit": max_cancels,
            },
        )
        await db.commit()
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="你历史匹配后取消/重开次数过多，系统已暂时限制选人解锁联系方式，请联系管理员核查",
            status_code=403,
        )

    target_app = await db.scalar(
        select(TaskApplication)
        .where(
            TaskApplication.id == application_id,
            TaskApplication.task_id == task_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if target_app is None:
        await db.rollback()
        raise AppError(code=ErrorCode.NOT_FOUND, message="目标申请记录不存在", status_code=404)
    if target_app.status != ApplicationStatus.PENDING.value:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="该申请已失效或已被申请者撤回，无法选定",
            status_code=409,
        )

    applicant = await db.get(User, target_app.applicant_id)
    if applicant is None or applicant.is_banned:
        await db.rollback()
        raise AppError(
            code=ErrorCode.CONFLICT,
            message="该申请者账号已被封禁，无法选定",
            status_code=409,
        )

    now = utc_now()
    # Conditional update on target application (guards against TOCTOU)
    app_res = await db.execute(
        update(TaskApplication)
        .where(
            TaskApplication.id == application_id,
            TaskApplication.task_id == task_id,
            TaskApplication.status == ApplicationStatus.PENDING.value,
        )
        .values(status=ApplicationStatus.ACCEPTED.value, updated_at=now)
    )
    if app_res.rowcount != 1:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="申请状态已变化，选定失败，请刷新重试",
            status_code=409,
        )

    # Batch reject all remaining PENDING applications on the same task
    await db.execute(
        update(TaskApplication)
        .where(
            TaskApplication.task_id == task_id,
            TaskApplication.id != application_id,
            TaskApplication.status == ApplicationStatus.PENDING.value,
        )
        .values(
            status=ApplicationStatus.REJECTED.value,
            close_reason=ApplicationCloseReason.OTHER_SELECTED.value,
            updated_at=now,
        )
    )

    # Conditional update on task row (guards against concurrent double-assign)
    task_res = await db.execute(
        update(Task)
        .where(
            Task.id == task_id,
            Task.status == TaskStatus.OPEN.value,
            Task.visibility == TaskVisibility.VISIBLE.value,
        )
        .values(
            status=TaskStatus.IN_PROGRESS.value,
            matched_application_id=application_id,
            accepted_booster_id=target_app.applicant_id,
            updated_at=now,
        )
    )
    if task_res.rowcount != 1:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="任务已被其他操作修改，请刷新后重试",
            status_code=409,
        )

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.CONFLICT,
            message="并发选人冲突，该任务已存在中选打手",
            status_code=409,
        ) from exc

    return await get_task_detail(db, task_id, current_user)


async def complete_task(
    db: AsyncSession,
    current_user: User,
    task_id: int,
) -> TaskDetailCapabilitiesOut:
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)
    if task.poster_id != current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅发单人本人可确认任务完成",
            status_code=403,
        )
    if task.status != TaskStatus.IN_PROGRESS.value or task.accepted_booster_id is None:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="仅进行中的任务可以确认完成",
            status_code=409,
        )

    # Lock poster & booster rows in deterministic PK order to avoid deadlocks
    user_ids = sorted({task.poster_id, task.accepted_booster_id})
    locked_users = (
        await db.scalars(
            select(User).where(User.id.in_(user_ids)).order_by(User.id.asc()).with_for_update()
        )
    ).all()
    user_map = {u.id: u for u in locked_users}

    poster = user_map.get(task.poster_id)
    booster = user_map.get(task.accepted_booster_id)
    if poster is None or booster is None:
        await db.rollback()
        raise AppError(code=ErrorCode.CONFLICT, message="关联账号数据异常", status_code=409)

    now = utc_now()
    # Invariant #4: Completed counts settle ONCE here, decoupled from reviews
    poster.completed_as_poster += 1
    poster.updated_at = now
    booster.completed_as_booster += 1
    booster.updated_at = now

    task.status = TaskStatus.COMPLETED.value
    task.completed_at = now
    task.updated_at = now

    await db.commit()
    return await get_task_detail(db, task_id, current_user)


async def reopen_task(
    db: AsyncSession,
    current_user: User,
    task_id: int,
) -> TaskDetailCapabilitiesOut:
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)
    if task.poster_id != current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅发单人本人可重开任务",
            status_code=403,
        )
    if (
        task.status != TaskStatus.IN_PROGRESS.value
        or task.visibility != TaskVisibility.VISIBLE.value
    ):
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="仅正常展示且进行中的任务可以重开",
            status_code=409,
        )
    if task.reopen_count >= MAX_TASK_REOPEN_COUNT:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message=f"单条任务最多重开 {MAX_TASK_REOPEN_COUNT} 次，已达上限",
            status_code=409,
        )

    now = utc_now()
    if task.matched_application_id is not None:
        await db.execute(
            update(TaskApplication)
            .where(
                TaskApplication.id == task.matched_application_id,
                TaskApplication.task_id == task.id,
            )
            .values(
                status=ApplicationStatus.REJECTED.value,
                close_reason=ApplicationCloseReason.TASK_REOPENED.value,
                updated_at=now,
            )
        )

    poster = await db.scalar(select(User).where(User.id == task.poster_id).with_for_update())
    if poster is not None:
        poster.cancel_after_match_count += 1
        poster.updated_at = now

    task.status = TaskStatus.OPEN.value
    task.matched_application_id = None
    task.accepted_booster_id = None
    task.reopen_count += 1
    task.updated_at = now

    await db.commit()
    return await get_task_detail(db, task_id, current_user)


async def cancel_task(
    db: AsyncSession,
    current_user: User,
    task_id: int,
) -> TaskDetailCapabilitiesOut:
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)
    if task.poster_id != current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅发单人本人可取消任务",
            status_code=403,
        )
    if task.status not in (TaskStatus.OPEN.value, TaskStatus.IN_PROGRESS.value):
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="已终结的任务无法再次取消",
            status_code=409,
        )

    now = utc_now()
    was_in_progress = task.status == TaskStatus.IN_PROGRESS.value

    await db.execute(
        update(TaskApplication)
        .where(
            TaskApplication.task_id == task.id,
            TaskApplication.status.in_(
                [ApplicationStatus.PENDING.value, ApplicationStatus.ACCEPTED.value]
            ),
        )
        .values(
            status=ApplicationStatus.REJECTED.value,
            close_reason=ApplicationCloseReason.TASK_CANCELLED.value,
            updated_at=now,
        )
    )

    if was_in_progress:
        poster = await db.scalar(select(User).where(User.id == task.poster_id).with_for_update())
        if poster is not None:
            poster.cancel_after_match_count += 1
            poster.updated_at = now

    task.status = TaskStatus.CANCELLED.value
    task.matched_application_id = None
    task.accepted_booster_id = None
    task.cancelled_at = now
    task.updated_at = now

    await db.commit()
    return await get_task_detail(db, task_id, current_user)


async def list_my_tasks(
    db: AsyncSession,
    current_user: User,
    *,
    status_filter: TaskStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> MyTaskListOut:
    conditions = [Task.poster_id == current_user.id]
    if status_filter is not None:
        conditions.append(Task.status == status_filter.value)

    total = (await db.scalar(select(func.count(Task.id)).where(*conditions))) or 0

    pending_count_sq = (
        select(
            TaskApplication.task_id.label("task_id"),
            func.count(TaskApplication.id).label("pending_cnt"),
        )
        .where(TaskApplication.status == ApplicationStatus.PENDING.value)
        .group_by(TaskApplication.task_id)
        .subquery()
    )

    offset = (page - 1) * page_size
    stmt = (
        select(
            Task,
            GameOption,
            func.coalesce(pending_count_sq.c.pending_cnt, 0),
            User.nickname,
        )
        .join(GameOption, Task.game_option_id == GameOption.id)
        .outerjoin(pending_count_sq, Task.id == pending_count_sq.c.task_id)
        .outerjoin(User, Task.accepted_booster_id == User.id)
        .where(*conditions)
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()

    items = [
        MyTaskItemOut(
            task=_to_public_task(task, current_user, game),
            pending_application_count=int(pending_cnt),
            matched_booster_nickname=booster_nickname,
        )
        for task, game, pending_cnt, booster_nickname in rows
    ]
    return MyTaskListOut(items=items, meta=PageMeta(page=page, page_size=page_size, total=total))


async def list_my_applications(
    db: AsyncSession,
    current_user: User,
    *,
    status_filter: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> MyApplicationListOut:
    conditions = [TaskApplication.applicant_id == current_user.id]
    if status_filter is not None:
        conditions.append(TaskApplication.status == status_filter.value)

    total = (await db.scalar(select(func.count(TaskApplication.id)).where(*conditions))) or 0

    offset = (page - 1) * page_size
    stmt = (
        select(TaskApplication, Task, GameOption, User.nickname)
        .join(Task, TaskApplication.task_id == Task.id)
        .join(GameOption, Task.game_option_id == GameOption.id)
        .join(User, Task.poster_id == User.id)
        .where(*conditions)
        .order_by(TaskApplication.created_at.desc(), TaskApplication.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()

    items = [
        MyApplicationItemOut(
            id=app_row.id,
            task_id=task.id,
            task_title=task.title,
            game_name=game.game_name,
            server_name=game.server_name,
            reward_note=task.reward_note,
            task_status=TaskStatus(task.status),
            task_visibility=TaskVisibility(task.visibility),
            poster_nickname=poster_nickname,
            pitch_message=app_row.pitch_message,
            status=ApplicationStatus(app_row.status),
            close_reason=(
                ApplicationCloseReason(app_row.close_reason) if app_row.close_reason else None
            ),
            created_at=app_row.created_at,
            updated_at=app_row.updated_at,
        )
        for app_row, task, game, poster_nickname in rows
    ]
    return MyApplicationListOut(
        items=items,
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )
