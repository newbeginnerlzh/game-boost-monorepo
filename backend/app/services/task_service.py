from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.content_filter import validate_public_task_text
from app.core.enums import (
    AllowedAction,
    ApplicationCloseReason,
    ApplicationStatus,
    ErrorCode,
    ReviewRating,
    TaskStatus,
    TaskVisibility,
    UserRole,
    ViewerRole,
)
from app.core.errors import AppError
from app.core.security import decrypt_contact, encrypt_contact, verify_turnstile_token
from app.core.state_machine import MAX_TASK_REOPEN_COUNT
from app.models.game_option import GameOption
from app.models.review import Review
from app.models.task import Task
from app.models.task_application import TaskApplication
from app.models.user import User
from app.schemas.common import PageMeta
from app.schemas.contract import (
    MatchedContactOut,
    TaskDetailCapabilitiesOut,
    TaskOwnApplicationSummaryOut,
    TaskPublicOut,
    TaskReviewSummaryOut,
)
from app.schemas.task import (
    GameOptionOut,
    TaskCreateRequest,
    TaskEditDraftOut,
    TaskListOut,
    TaskUpdateRequest,
)


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _to_public_task(task: Task, poster: User, game: GameOption) -> TaskPublicOut:
    return TaskPublicOut(
        id=task.id,
        poster_id=task.poster_id,
        poster_nickname=poster.nickname,
        game_option_id=task.game_option_id,
        game_name=game.game_name,
        server_name=game.server_name,
        title=task.title,
        description=task.description,
        reward_note=task.reward_note,
        status=TaskStatus(task.status),
        visibility=TaskVisibility(task.visibility),
        reopen_count=task.reopen_count,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


async def _require_active_game_option(db: AsyncSession, game_option_id: int) -> GameOption:
    game = await db.scalar(
        select(GameOption).where(
            GameOption.id == game_option_id,
            GameOption.is_active.is_(True),
        )
    )
    if game is None:
        raise AppError(
            code=ErrorCode.NOT_FOUND,
            message="所选游戏或区服不存在或已停用",
            status_code=404,
        )
    return game


async def list_active_game_options(db: AsyncSession) -> list[GameOptionOut]:
    rows = (
        await db.scalars(
            select(GameOption)
            .where(GameOption.is_active.is_(True))
            .order_by(GameOption.sort_order.asc(), GameOption.id.asc())
        )
    ).all()
    return [GameOptionOut.model_validate(row) for row in rows]


async def list_public_tasks(
    db: AsyncSession,
    *,
    game_name: str | None = None,
    game_option_id: int | None = None,
    status_filter: TaskStatus | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> TaskListOut:
    conditions = [Task.visibility == TaskVisibility.VISIBLE.value]
    if game_option_id is not None:
        conditions.append(Task.game_option_id == game_option_id)
    if game_name:
        conditions.append(GameOption.game_name == game_name.strip())
    if status_filter is not None:
        conditions.append(Task.status == status_filter.value)
    if keyword and keyword.strip():
        escaped = f"%{_escape_like(keyword.strip())}%"
        conditions.append(
            or_(
                Task.title.like(escaped, escape="\\"),
                Task.description.like(escaped, escape="\\"),
            )
        )

    total = (
        await db.scalar(
            select(func.count(Task.id))
            .select_from(Task)
            .join(GameOption, Task.game_option_id == GameOption.id)
            .where(*conditions)
        )
        or 0
    )

    offset = (page - 1) * page_size
    stmt = (
        select(Task, User, GameOption)
        .join(User, Task.poster_id == User.id)
        .join(GameOption, Task.game_option_id == GameOption.id)
        .where(*conditions)
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).all()
    items = [_to_public_task(task, poster, game) for task, poster, game in rows]

    return TaskListOut(
        items=items,
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


async def create_task(
    db: AsyncSession,
    current_user: User,
    payload: TaskCreateRequest,
    *,
    remote_ip: str | None = None,
) -> TaskPublicOut:
    await verify_turnstile_token(payload.turnstile_token, remote_ip=remote_ip)
    validate_public_task_text(
        title=payload.title,
        description=payload.description,
        reward_note=payload.reward_note,
    )
    game = await _require_active_game_option(db, payload.game_option_id)

    task = Task(
        poster_id=current_user.id,
        game_option_id=game.id,
        title=payload.title,
        description=payload.description,
        reward_note=payload.reward_note,
        poster_contact=encrypt_contact(payload.poster_contact),
        status=TaskStatus.OPEN.value,
        visibility=TaskVisibility.VISIBLE.value,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return _to_public_task(task, current_user, game)


async def _load_editable_task_for_poster(
    db: AsyncSession,
    current_user: User,
    task_id: int,
    *,
    for_update: bool = False,
) -> Task:
    if for_update:
        task = await db.scalar(
            select(Task)
            .where(Task.id == task_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    else:
        task = await db.get(Task, task_id)
    if task is None:
        raise AppError(
            code=ErrorCode.NOT_FOUND,
            message="任务不存在",
            status_code=404,
        )
    if task.poster_id != current_user.id:
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅发单人本人可编辑该任务",
            status_code=403,
        )
    if task.status != TaskStatus.OPEN.value or task.visibility != TaskVisibility.VISIBLE.value:
        if for_update:
            await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="仅招募中且正常展示的任务允许编辑",
            status_code=409,
        )
    return task


async def get_task_edit_draft(
    db: AsyncSession,
    current_user: User,
    task_id: int,
) -> TaskEditDraftOut:
    task = await _load_editable_task_for_poster(db, current_user, task_id)
    return TaskEditDraftOut(
        id=task.id,
        game_option_id=task.game_option_id,
        title=task.title,
        description=task.description,
        reward_note=task.reward_note,
        poster_contact=decrypt_contact(task.poster_contact),
        status=TaskStatus(task.status),
        visibility=TaskVisibility(task.visibility),
    )


async def update_task(
    db: AsyncSession,
    current_user: User,
    task_id: int,
    payload: TaskUpdateRequest,
) -> TaskPublicOut:
    # Lock task row so PATCH cannot race against concurrent POST /accept
    task = await _load_editable_task_for_poster(db, current_user, task_id, for_update=True)

    next_title = payload.title if payload.title is not None else task.title
    next_description = payload.description if payload.description is not None else task.description
    next_reward_note = payload.reward_note if payload.reward_note is not None else task.reward_note
    validate_public_task_text(
        title=next_title,
        description=next_description,
        reward_note=next_reward_note,
    )

    if payload.game_option_id is not None:
        game = await _require_active_game_option(db, payload.game_option_id)
        task.game_option_id = game.id
    else:
        game = await db.get(GameOption, task.game_option_id)
        assert game is not None

    task.title = next_title
    task.description = next_description
    task.reward_note = next_reward_note
    if payload.poster_contact is not None:
        task.poster_contact = encrypt_contact(payload.poster_contact)

    await db.commit()
    await db.refresh(task)
    return _to_public_task(task, current_user, game)


async def get_task_detail(
    db: AsyncSession,
    task_id: int,
    current_user: User | None,
) -> TaskDetailCapabilitiesOut:
    row = (
        await db.execute(
            select(Task, User, GameOption)
            .join(User, Task.poster_id == User.id)
            .join(GameOption, Task.game_option_id == GameOption.id)
            .where(Task.id == task_id)
        )
    ).first()
    if row is None:
        raise AppError(
            code=ErrorCode.NOT_FOUND,
            message="任务不存在",
            status_code=404,
        )

    task, poster, game = row
    is_poster = current_user is not None and current_user.id == task.poster_id
    is_matched_booster = (
        current_user is not None
        and task.accepted_booster_id is not None
        and current_user.id == task.accepted_booster_id
    )
    is_admin = current_user is not None and current_user.role == UserRole.ADMIN.value

    # Load viewer's own latest application (if logged in and not poster)
    my_app_row: TaskApplication | None = None
    if current_user is not None and not is_poster:
        my_app_row = await db.scalar(
            select(TaskApplication)
            .where(
                TaskApplication.task_id == task.id,
                TaskApplication.applicant_id == current_user.id,
            )
            .order_by(TaskApplication.created_at.desc(), TaskApplication.id.desc())
            .limit(1)
        )

    has_pending_app = (
        my_app_row is not None and my_app_row.status == ApplicationStatus.PENDING.value
    )

    # Hide AUTO_HIDDEN / REMOVED tasks from uninvolved viewers
    if task.visibility != TaskVisibility.VISIBLE.value and not (
        is_poster or is_matched_booster or is_admin or has_pending_app
    ):
        raise AppError(
            code=ErrorCode.NOT_FOUND,
            message="任务不存在或已下架",
            status_code=404,
        )

    if current_user is None:
        viewer_role = ViewerRole.GUEST
    elif is_poster:
        viewer_role = ViewerRole.POSTER
    elif is_matched_booster:
        viewer_role = ViewerRole.MATCHED_BOOSTER
    elif is_admin:
        viewer_role = ViewerRole.ADMIN
    elif has_pending_app:
        viewer_role = ViewerRole.APPLICANT
    else:
        viewer_role = ViewerRole.STRANGER

    task_status = TaskStatus(task.status)
    task_vis = TaskVisibility(task.visibility)

    allowed_actions: list[AllowedAction] = []
    if viewer_role == ViewerRole.POSTER:
        if task_status == TaskStatus.OPEN:
            if task_vis == TaskVisibility.VISIBLE:
                allowed_actions.extend(
                    [AllowedAction.EDIT, AllowedAction.ACCEPT_APPLICANT, AllowedAction.CANCEL]
                )
            else:
                allowed_actions.append(AllowedAction.CANCEL)
        elif task_status == TaskStatus.IN_PROGRESS:
            allowed_actions.extend(
                [AllowedAction.COMPLETE, AllowedAction.CANCEL, AllowedAction.VIEW_CONTACT]
            )
            if task_vis == TaskVisibility.VISIBLE and task.reopen_count < MAX_TASK_REOPEN_COUNT:
                allowed_actions.append(AllowedAction.REOPEN)
        elif task_status == TaskStatus.COMPLETED:
            allowed_actions.extend([AllowedAction.VIEW_CONTACT, AllowedAction.REVIEW])
    elif viewer_role == ViewerRole.MATCHED_BOOSTER:
        if task_status == TaskStatus.IN_PROGRESS:
            allowed_actions.extend([AllowedAction.VIEW_CONTACT, AllowedAction.REPORT])
        elif task_status == TaskStatus.COMPLETED:
            allowed_actions.extend(
                [AllowedAction.VIEW_CONTACT, AllowedAction.REVIEW, AllowedAction.REPORT]
            )
    elif viewer_role == ViewerRole.APPLICANT:
        if task_status == TaskStatus.OPEN:
            allowed_actions.append(AllowedAction.WITHDRAW)
            if task_vis == TaskVisibility.VISIBLE:
                allowed_actions.append(AllowedAction.REPORT)
    elif viewer_role == ViewerRole.STRANGER and task_vis == TaskVisibility.VISIBLE:
        if task_status == TaskStatus.OPEN:
            allowed_actions.extend([AllowedAction.APPLY, AllowedAction.REPORT])
        else:
            allowed_actions.append(AllowedAction.REPORT)

    matched_booster_user: User | None = None
    if task.accepted_booster_id is not None:
        matched_booster_user = await db.get(User, task.accepted_booster_id)

    # Invariant #3: Strictly construct MatchedContactOut ONLY for authorized matched parties
    matched_contact: MatchedContactOut | None = None
    if (
        AllowedAction.VIEW_CONTACT in allowed_actions
        and task_status in (TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED)
        and viewer_role in (ViewerRole.POSTER, ViewerRole.MATCHED_BOOSTER)
        and task.matched_application_id is not None
    ):
        matched_app = await db.get(TaskApplication, task.matched_application_id)
        if matched_app is not None:
            matched_contact = MatchedContactOut(
                poster_contact=decrypt_contact(task.poster_contact),
                booster_contact=decrypt_contact(matched_app.applicant_contact),
            )

    counterparty_is_banned = False
    if task_status == TaskStatus.IN_PROGRESS:
        if viewer_role == ViewerRole.POSTER and matched_booster_user is not None:
            counterparty_is_banned = matched_booster_user.is_banned
        elif viewer_role == ViewerRole.MATCHED_BOOSTER:
            counterparty_is_banned = poster.is_banned

    my_application = (
        TaskOwnApplicationSummaryOut(
            id=my_app_row.id,
            status=ApplicationStatus(my_app_row.status),
            close_reason=(
                ApplicationCloseReason(my_app_row.close_reason) if my_app_row.close_reason else None
            ),
            pitch_message=my_app_row.pitch_message,
            created_at=my_app_row.created_at,
        )
        if my_app_row is not None
        else None
    )

    my_review_submitted = False
    task_reviews: list[TaskReviewSummaryOut] = []
    if task_status == TaskStatus.COMPLETED:
        review_rows = (
            await db.execute(
                select(Review, User.nickname)
                .join(User, Review.reviewer_id == User.id)
                .where(Review.task_id == task.id)
                .order_by(Review.created_at.asc())
            )
        ).all()
        task_reviews = [
            TaskReviewSummaryOut(
                id=rev.id,
                reviewer_id=rev.reviewer_id,
                reviewer_nickname=rev_nick,
                rating=ReviewRating(rev.rating),
                comment=rev.comment,
                created_at=rev.created_at,
            )
            for rev, rev_nick in review_rows
        ]
        if current_user is not None:
            my_review_submitted = any(r.reviewer_id == current_user.id for r in task_reviews)
            if my_review_submitted and AllowedAction.REVIEW in allowed_actions:
                allowed_actions.remove(AllowedAction.REVIEW)

    return TaskDetailCapabilitiesOut(
        task=_to_public_task(task, poster, game),
        viewer_role=viewer_role,
        allowed_actions=allowed_actions,
        matched_contact=matched_contact,
        matched_booster_id=task.accepted_booster_id,
        matched_booster_nickname=(
            matched_booster_user.nickname if matched_booster_user is not None else None
        ),
        my_application=my_application,
        counterparty_is_banned=counterparty_is_banned,
        my_review_submitted=my_review_submitted,
        task_reviews=task_reviews,
    )
