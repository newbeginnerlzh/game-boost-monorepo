from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.content_filter import validate_public_text_field
from app.core.enums import ErrorCode, ReviewRating, TaskStatus, UserRole
from app.core.errors import AppError
from app.db.base import utc_now
from app.models.game_option import GameOption
from app.models.review import Review
from app.models.task import Task
from app.models.user import User
from app.schemas.common import PageMeta
from app.schemas.review import (
    CreateReviewRequest,
    ReviewOut,
    UserPublicProfileOut,
    UserReviewItemOut,
)


async def create_task_review(
    db: AsyncSession,
    current_user: User,
    task_id: int,
    payload: CreateReviewRequest,
) -> ReviewOut:
    if payload.comment:
        validate_public_text_field("评价内容", payload.comment)

    task = await db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if task is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="任务不存在", status_code=404)

    if task.status != TaskStatus.COMPLETED.value or task.accepted_booster_id is None:
        await db.rollback()
        raise AppError(
            code=ErrorCode.INVALID_STATE_TRANSITION,
            message="仅已完成状态的任务支持双向互评",
            status_code=409,
        )

    if current_user.id == task.poster_id:
        reviewee_id = task.accepted_booster_id
    elif current_user.id == task.accepted_booster_id:
        reviewee_id = task.poster_id
    else:
        await db.rollback()
        raise AppError(
            code=ErrorCode.FORBIDDEN,
            message="仅任务发单人与中选打手可互评",
            status_code=403,
        )

    reviewee = await db.scalar(
        select(User)
        .where(User.id == reviewee_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if reviewee is None:
        await db.rollback()
        raise AppError(code=ErrorCode.NOT_FOUND, message="被评价用户不存在", status_code=404)

    review = Review(
        task_id=task.id,
        reviewer_id=current_user.id,
        reviewee_id=reviewee_id,
        rating=payload.rating.value,
        comment=payload.comment,
    )
    db.add(review)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            code=ErrorCode.DUPLICATE_RESOURCE,
            message="你已评价过该任务，每人每单仅限评价 1 次",
            status_code=409,
        ) from exc

    # Invariant #4: Reviews ONLY update good/bad counters; completed counts settle in /complete
    if payload.rating == ReviewRating.GOOD:
        reviewee.good_review_count += 1
    else:
        reviewee.bad_review_count += 1
    reviewee.updated_at = utc_now()

    await db.commit()
    await db.refresh(review)
    return ReviewOut.model_validate(review)


async def get_user_public_profile(
    db: AsyncSession,
    user_id: int,
    *,
    page: int = 1,
    page_size: int = 10,
) -> UserPublicProfileOut:
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code=ErrorCode.NOT_FOUND, message="用户不存在", status_code=404)

    total_reviews = user.good_review_count + user.bad_review_count
    good_rate: float | None = (
        round((user.good_review_count / total_reviews) * 100, 1) if total_reviews > 0 else None
    )

    reviews_total = (
        await db.scalar(select(func.count(Review.id)).where(Review.reviewee_id == user.id))
    ) or 0

    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            select(Review, Task.title, GameOption.game_name, GameOption.server_name, User.nickname)
            .join(Task, Review.task_id == Task.id)
            .join(GameOption, Task.game_option_id == GameOption.id)
            .join(User, Review.reviewer_id == User.id)
            .where(Review.reviewee_id == user.id)
            .order_by(Review.created_at.desc(), Review.id.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).all()

    review_items = [
        UserReviewItemOut(
            id=rev.id,
            task_id=rev.task_id,
            task_title=task_title,
            game_name=game_name,
            server_name=server_name,
            reviewer_id=rev.reviewer_id,
            reviewer_nickname=reviewer_nickname,
            rating=ReviewRating(rev.rating),
            comment=rev.comment,
            created_at=rev.created_at,
        )
        for rev, task_title, game_name, server_name, reviewer_nickname in rows
    ]

    return UserPublicProfileOut(
        id=user.id,
        nickname=user.nickname,
        role=UserRole(user.role),
        is_banned=user.is_banned,
        created_at=user.created_at,
        completed_as_poster=user.completed_as_poster,
        completed_as_booster=user.completed_as_booster,
        good_review_count=user.good_review_count,
        bad_review_count=user.bad_review_count,
        total_reviews=total_reviews,
        good_rate=good_rate,
        cancel_after_match_count=user.cancel_after_match_count,
        reviews=review_items,
        reviews_meta=PageMeta(page=page, page_size=page_size, total=reviews_total),
    )
