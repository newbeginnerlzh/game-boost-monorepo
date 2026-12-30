from datetime import timedelta
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.enums import (
    ApplicationCloseReason,
    ApplicationStatus,
    AuditActorType,
    ErrorCode,
    ReportHandleStatus,
    TaskStatus,
    TaskVisibility,
    UserRole,
)
from app.core.errors import AppError
from app.core.logging import request_id_ctx
from app.core.state_machine import AUTO_HIDE_REPORT_THRESHOLD, REPORT_ACCOUNT_MIN_AGE_HOURS
from app.db.base import utc_now
from app.models.audit_log import AuditLog
from app.models.game_option import GameOption
from app.models.report import Report
from app.models.task import Task
from app.models.task_application import TaskApplication
from app.models.user import User
from app.schemas.common import PageMeta
from app.schemas.moderation import (
    AdminActionResultOut,
    AdminGameCreateRequest,
    AdminGameOptionOut,
    AdminGameUpdateRequest,
    AdminReportItemOut,
    AdminReportListOut,
    AdminUserItemOut,
    AdminUserListOut,
    AuditLogItemOut,
    AuditLogListOut,
    CreateReportRequest,
    ReportSubmitOut,
)


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def append_audit_log(
    db: AsyncSession,
    *,
    actor_id: int | None,
    actor_type: AuditActorType,
    action: str,
    target_type: str,
    target_id: int,
    detail: dict[str, Any] | None = None,
) -> None:
    """Invariant #7: Append immutable audit entry within the same transaction."""
    db.add(
        AuditLog(
            actor_id=actor_id,
            actor_type=actor_type.value,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail,
            request_id=request_id_ctx.get(),
        )
    )


async def submit_task_report(
    db: AsyncSession,
    current_user: User,
    task_id: int,
    payload: CreateReportRequest,
) -> ReportSubmitOut:
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)
    if task.poster_id == current_user.id:
        await db.rollback()
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="不能举报自己发布的任务",
            status_code=403,
        )

    now = utc_now()
    account_age_ok = (now - current_user.created_at) >= timedelta(
        hours=REPORT_ACCOUNT_MIN_AGE_HOURS
    )

    report = Report(
        target_task_id=task.id,
        reporter_id=current_user.id,
        reason=payload.reason,
        reporter_account_age_ok=account_age_ok,
        handle_status=ReportHandleStatus.PENDING.value,
    )
    db.add(report)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="你已举报过该任务，请勿重复提交",
            status_code=409,
        ) from exc

    # Count distinct valid (account age >= 24h) PENDING reports on this task
    valid_count = (
        await db.scalar(
            select(func.count(Report.id)).where(
                Report.target_task_id == task.id,
                Report.handle_status == ReportHandleStatus.PENDING.value,
                Report.reporter_account_age_ok.is_(True),
            )
        )
    ) or 0

    auto_hidden_triggered = False
    if (
        valid_count >= AUTO_HIDE_REPORT_THRESHOLD
        and task.visibility == TaskVisibility.VISIBLE.value
    ):
        task.visibility = TaskVisibility.AUTO_HIDDEN.value
        task.updated_at = now
        auto_hidden_triggered = True
        append_audit_log(
            db,
            actor_id=None,
            actor_type=AuditActorType.SYSTEM,
            action="TASK_AUTO_HIDDEN",
            target_type="task",
            target_id=task.id,
            detail={
                "valid_report_count": int(valid_count),
                "threshold": AUTO_HIDE_REPORT_THRESHOLD,
                "trigger_report_id": report.id,
            },
        )

    await db.commit()
    await db.refresh(report)
    return ReportSubmitOut(
        id=report.id,
        target_task_id=report.target_task_id,
        reporter_id=report.reporter_id,
        reason=report.reason,
        reporter_account_age_ok=report.reporter_account_age_ok,
        handle_status=ReportHandleStatus(report.handle_status),
        auto_hidden_triggered=auto_hidden_triggered,
        created_at=report.created_at,
    )


async def list_admin_reports(
    db: AsyncSession,
    *,
    handle_status: ReportHandleStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> AdminReportListOut:
    conditions = []
    if handle_status is not None:
        conditions.append(Report.handle_status == handle_status.value)

    total = (await db.scalar(select(func.count(Report.id)).where(*conditions))) or 0

    valid_cnt_sq = (
        select(
            Report.target_task_id.label("task_id"),
            func.count(Report.id).label("valid_cnt"),
        )
        .where(
            Report.handle_status == ReportHandleStatus.PENDING.value,
            Report.reporter_account_age_ok.is_(True),
        )
        .group_by(Report.target_task_id)
        .subquery()
    )

    poster_alias = aliased(User)
    reporter_alias = aliased(User)

    offset = (page - 1) * page_size
    stmt = (
        select(
            Report,
            Task,
            poster_alias.nickname,
            reporter_alias.nickname,
            func.coalesce(valid_cnt_sq.c.valid_cnt, 0),
        )
        .join(Task, Report.target_task_id == Task.id)
        .join(poster_alias, Task.poster_id == poster_alias.id)
        .join(reporter_alias, Report.reporter_id == reporter_alias.id)
        .outerjoin(valid_cnt_sq, Task.id == valid_cnt_sq.c.task_id)
        .where(*conditions)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()

    items = [
        AdminReportItemOut(
            id=rep.id,
            target_task_id=rep.target_task_id,
            task_title=task.title,
            task_status=TaskStatus(task.status),
            task_visibility=TaskVisibility(task.visibility),
            poster_id=task.poster_id,
            poster_nickname=poster_nick,
            reporter_id=rep.reporter_id,
            reporter_nickname=reporter_nick,
            reporter_account_age_ok=rep.reporter_account_age_ok,
            reason=rep.reason,
            handle_status=ReportHandleStatus(rep.handle_status),
            valid_pending_report_count=int(valid_cnt),
            handled_by=rep.handled_by,
            handled_at=rep.handled_at,
            created_at=rep.created_at,
        )
        for rep, task, poster_nick, reporter_nick, valid_cnt in rows
    ]
    return AdminReportListOut(
        items=items,
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


async def admin_dismiss_report(
    db: AsyncSession,
    admin_user: User,
    report_id: int,
    *,
    note: str = "",
) -> AdminActionResultOut:
    report = await db.get(Report, report_id)
    if report is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="举报记录不存在", status_code=404)

    task = await db.scalar(
        select(Task)
        .where(Task.id == report.target_task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="关联任务不存在", status_code=404)

    now = utc_now()
    res = await db.execute(
        update(Report)
        .where(
            Report.target_task_id == task.id,
            Report.handle_status == ReportHandleStatus.PENDING.value,
        )
        .values(
            handle_status=ReportHandleStatus.DISMISSED.value,
            handled_by=admin_user.id,
            handled_at=now,
        )
    )

    restored = False
    if task.visibility == TaskVisibility.AUTO_HIDDEN.value:
        task.visibility = TaskVisibility.VISIBLE.value
        task.updated_at = now
        restored = True

    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="REPORT_DISMISSED",
        target_type="task",
        target_id=task.id,
        detail={
            "trigger_report_id": report_id,
            "dismissed_count": int(res.rowcount or 0),
            "restored_visibility": restored,
            "note": note,
        },
    )
    await db.commit()
    return AdminActionResultOut(
        message="已驳回该任务待审举报" + ("并恢复大厅展示" if restored else ""),
        affected_count=int(res.rowcount or 0),
    )


async def admin_force_remove_task(
    db: AsyncSession,
    admin_user: User,
    task_id: int,
    *,
    note: str = "",
) -> AdminActionResultOut:
    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)

    now = utc_now()
    previous_visibility = task.visibility
    task.visibility = TaskVisibility.REMOVED.value
    task.updated_at = now

    closed_apps = await db.execute(
        update(TaskApplication)
        .where(
            TaskApplication.task_id == task.id,
            TaskApplication.status == ApplicationStatus.PENDING.value,
        )
        .values(
            status=ApplicationStatus.REJECTED.value,
            close_reason=ApplicationCloseReason.ADMIN_REMOVED.value,
            updated_at=now,
        )
    )

    resolved_reports = await db.execute(
        update(Report)
        .where(
            Report.target_task_id == task.id,
            Report.handle_status == ReportHandleStatus.PENDING.value,
        )
        .values(
            handle_status=ReportHandleStatus.ACTION_TAKEN.value,
            handled_by=admin_user.id,
            handled_at=now,
        )
    )

    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="TASK_FORCE_REMOVED",
        target_type="task",
        target_id=task.id,
        detail={
            "previous_visibility": previous_visibility,
            "closed_pending_apps": int(closed_apps.rowcount or 0),
            "resolved_reports": int(resolved_reports.rowcount or 0),
            "note": note,
        },
    )
    await db.commit()
    return AdminActionResultOut(
        message="任务已强制下架并关闭待选申请",
        affected_count=1,
    )


async def list_admin_users(
    db: AsyncSession,
    *,
    keyword: str | None = None,
    is_banned: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> AdminUserListOut:
    conditions = []
    if is_banned is not None:
        conditions.append(User.is_banned.is_(is_banned))
    if keyword and keyword.strip():
        escaped = f"%{_escape_like(keyword.strip())}%"
        conditions.append(
            or_(
                User.username.like(escaped, escape="\\"),
                User.nickname.like(escaped, escape="\\"),
            )
        )

    total = (await db.scalar(select(func.count(User.id)).where(*conditions))) or 0
    offset = (page - 1) * page_size
    users = (
        await db.scalars(
            select(User)
            .where(*conditions)
            .order_by(User.created_at.desc(), User.id.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).all()

    items = [
        AdminUserItemOut(
            id=u.id,
            username=u.username,
            nickname=u.nickname,
            role=UserRole(u.role),
            is_banned=u.is_banned,
            completed_as_poster=u.completed_as_poster,
            completed_as_booster=u.completed_as_booster,
            good_review_count=u.good_review_count,
            bad_review_count=u.bad_review_count,
            cancel_after_match_count=u.cancel_after_match_count,
            created_at=u.created_at,
        )
        for u in users
    ]
    return AdminUserListOut(items=items, meta=PageMeta(page=page, page_size=page_size, total=total))


async def admin_ban_user(
    db: AsyncSession,
    admin_user: User,
    target_user_id: int,
    *,
    note: str = "",
) -> AdminActionResultOut:
    if target_user_id == admin_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="不能封禁当前管理员自己",
            status_code=403,
        )

    target = await db.scalar(
        select(User)
        .where(User.id == target_user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if target is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="目标用户不存在", status_code=404)
    if target.role == UserRole.ADMIN.value:
        await db.rollback()
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="禁止通过管理界面封禁其他管理员账号",
            status_code=403,
        )

    now = utc_now()
    # Invariant #5: Immediate JWT revocation via is_banned + token_version bump
    target.is_banned = True
    target.token_version += 1
    target.updated_at = now

    # Cascade remove & cancel all OPEN tasks created by the banned user
    open_task_ids = list(
        (
            await db.scalars(
                select(Task.id)
                .where(Task.poster_id == target.id, Task.status == TaskStatus.OPEN.value)
                .with_for_update()
            )
        ).all()
    )

    if open_task_ids:
        await db.execute(
            update(Task)
            .where(Task.id.in_(open_task_ids))
            .values(
                visibility=TaskVisibility.REMOVED.value,
                status=TaskStatus.CANCELLED.value,
                cancelled_at=now,
                updated_at=now,
            )
        )
        await db.execute(
            update(TaskApplication)
            .where(
                TaskApplication.task_id.in_(open_task_ids),
                TaskApplication.status == ApplicationStatus.PENDING.value,
            )
            .values(
                status=ApplicationStatus.REJECTED.value,
                close_reason=ApplicationCloseReason.USER_BANNED.value,
                updated_at=now,
            )
        )

    # Also close any PENDING applications submitted by the banned user on other tasks
    closed_own_apps = await db.execute(
        update(TaskApplication)
        .where(
            TaskApplication.applicant_id == target.id,
            TaskApplication.status == ApplicationStatus.PENDING.value,
        )
        .values(
            status=ApplicationStatus.REJECTED.value,
            close_reason=ApplicationCloseReason.USER_BANNED.value,
            updated_at=now,
        )
    )

    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="USER_BANNED",
        target_type="user",
        target_id=target.id,
        detail={
            "username": target.username,
            "removed_open_task_ids": open_task_ids,
            "closed_pending_applications": int(closed_own_apps.rowcount or 0),
            "note": note,
        },
    )
    await db.commit()
    return AdminActionResultOut(
        message=f"已封禁用户 {target.nickname}，联动下架 {len(open_task_ids)} 条招募中任务",
        affected_count=len(open_task_ids),
    )


async def admin_unban_user(
    db: AsyncSession,
    admin_user: User,
    target_user_id: int,
    *,
    note: str = "",
) -> AdminActionResultOut:
    target = await db.scalar(
        select(User)
        .where(User.id == target_user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if target is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="目标用户不存在", status_code=404)

    target.is_banned = False
    target.updated_at = utc_now()

    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="USER_UNBANNED",
        target_type="user",
        target_id=target.id,
        detail={"username": target.username, "note": note},
    )
    await db.commit()
    return AdminActionResultOut(
        message=f"已解除用户 {target.nickname} 的封禁状态", affected_count=1
    )


async def list_audit_logs(
    db: AsyncSession,
    *,
    target_type: str | None = None,
    action: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> AuditLogListOut:
    conditions = []
    if target_type and target_type.strip():
        conditions.append(AuditLog.target_type == target_type.strip())
    if action and action.strip():
        conditions.append(AuditLog.action == action.strip())

    total = (await db.scalar(select(func.count(AuditLog.id)).where(*conditions))) or 0
    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            select(AuditLog, User.nickname)
            .outerjoin(User, AuditLog.actor_id == User.id)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).all()

    items = [
        AuditLogItemOut(
            id=log.id,
            actor_id=log.actor_id,
            actor_nickname=actor_nick,
            actor_type=AuditActorType(log.actor_type),
            action=log.action,
            target_type=log.target_type,
            target_id=log.target_id,
            detail=log.detail,
            request_id=log.request_id,
            created_at=log.created_at,
        )
        for log, actor_nick in rows
    ]
    return AuditLogListOut(items=items, meta=PageMeta(page=page, page_size=page_size, total=total))


async def list_admin_game_options(db: AsyncSession) -> list[AdminGameOptionOut]:
    task_cnt_sq = (
        select(
            Task.game_option_id.label("gid"),
            func.count(Task.id).label("task_cnt"),
        )
        .group_by(Task.game_option_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(GameOption, func.coalesce(task_cnt_sq.c.task_cnt, 0))
            .outerjoin(task_cnt_sq, GameOption.id == task_cnt_sq.c.gid)
            .order_by(GameOption.sort_order.asc(), GameOption.id.asc())
        )
    ).all()
    return [
        AdminGameOptionOut(
            id=opt.id,
            game_name=opt.game_name,
            server_name=opt.server_name,
            is_active=opt.is_active,
            sort_order=opt.sort_order,
            task_count=int(cnt),
            created_at=opt.created_at,
        )
        for opt, cnt in rows
    ]


async def admin_create_game_option(
    db: AsyncSession,
    admin_user: User,
    payload: AdminGameCreateRequest,
) -> AdminGameOptionOut:
    opt = GameOption(
        game_name=payload.game_name,
        server_name=payload.server_name,
        sort_order=payload.sort_order,
        is_active=payload.is_active,
    )
    db.add(opt)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="该游戏与区服组合已存在，请勿重复添加",
            status_code=409,
        ) from exc

    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="GAME_OPTION_CREATED",
        target_type="game_option",
        target_id=opt.id,
        detail={
            "game_name": opt.game_name,
            "server_name": opt.server_name,
            "sort_order": opt.sort_order,
            "is_active": opt.is_active,
        },
    )
    await db.commit()
    await db.refresh(opt)
    return AdminGameOptionOut(
        id=opt.id,
        game_name=opt.game_name,
        server_name=opt.server_name,
        is_active=opt.is_active,
        sort_order=opt.sort_order,
        task_count=0,
        created_at=opt.created_at,
    )


async def admin_update_game_option(
    db: AsyncSession,
    admin_user: User,
    game_option_id: int,
    payload: AdminGameUpdateRequest,
) -> AdminGameOptionOut:
    opt = await db.scalar(
        select(GameOption)
        .where(GameOption.id == game_option_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if opt is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="游戏区服配置不存在", status_code=404)

    changes: dict[str, Any] = {}
    if payload.game_name is not None:
        opt.game_name = payload.game_name
        changes["game_name"] = payload.game_name
    if payload.server_name is not None:
        opt.server_name = payload.server_name
        changes["server_name"] = payload.server_name
    if payload.sort_order is not None:
        opt.sort_order = payload.sort_order
        changes["sort_order"] = payload.sort_order
    if payload.is_active is not None:
        opt.is_active = payload.is_active
        changes["is_active"] = payload.is_active

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="修改后的游戏与区服组合已存在",
            status_code=409,
        ) from exc

    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="GAME_OPTION_UPDATED",
        target_type="game_option",
        target_id=opt.id,
        detail=changes,
    )
    task_count = (
        await db.scalar(select(func.count(Task.id)).where(Task.game_option_id == opt.id))
    ) or 0
    await db.commit()
    await db.refresh(opt)
    return AdminGameOptionOut(
        id=opt.id,
        game_name=opt.game_name,
        server_name=opt.server_name,
        is_active=opt.is_active,
        sort_order=opt.sort_order,
        task_count=int(task_count),
        created_at=opt.created_at,
    )


async def admin_delete_game_option(
    db: AsyncSession,
    admin_user: User,
    game_option_id: int,
) -> AdminActionResultOut:
    opt = await db.scalar(
        select(GameOption)
        .where(GameOption.id == game_option_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if opt is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="游戏区服配置不存在", status_code=404)

    task_count = (
        await db.scalar(select(func.count(Task.id)).where(Task.game_option_id == opt.id))
    ) or 0
    if task_count > 0:
        await db.rollback()
        raise AppError(
            code=ErrorCode.CONFLICT,
            message=f"该区服下已有 {task_count} 条历史任务，禁止物理删除，请改为「停用」",
            status_code=409,
        )

    snapshot = {"game_name": opt.game_name, "server_name": opt.server_name}
    await db.delete(opt)
    append_audit_log(
        db,
        actor_id=admin_user.id,
        actor_type=AuditActorType.ADMIN,
        action="GAME_OPTION_DELETED",
        target_type="game_option",
        target_id=game_option_id,
        detail=snapshot,
    )
    await db.commit()
    return AdminActionResultOut(
        message=f"已删除游戏区服：{snapshot['game_name']} · {snapshot['server_name']}",
        affected_count=1,
    )
