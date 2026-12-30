from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import ReviewRating, UserRole
from app.schemas.common import PageMeta


class CreateReviewRequest(BaseModel):
    rating: ReviewRating
    comment: str = Field(default="", max_length=500)

    @field_validator("comment")
    @classmethod
    def strip_comment(cls, value: str) -> str:
        return value.strip()


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    reviewer_id: int
    reviewee_id: int
    rating: ReviewRating
    comment: str
    created_at: datetime


class UserReviewItemOut(BaseModel):
    id: int
    task_id: int
    task_title: str
    game_name: str
    server_name: str
    reviewer_id: int
    reviewer_nickname: str
    rating: ReviewRating
    comment: str
    created_at: datetime


class UserPublicProfileOut(BaseModel):
    id: int
    nickname: str
    role: UserRole
    is_banned: bool
    created_at: datetime
    completed_as_poster: int
    completed_as_booster: int
    good_review_count: int
    bad_review_count: int
    total_reviews: int
    good_rate: float | None = Field(
        default=None,
        description="好评率百分比（0-100）；0 评价时返回 null 防止除零",
    )
    cancel_after_match_count: int
    reviews: list[UserReviewItemOut]
    reviews_meta: PageMeta
