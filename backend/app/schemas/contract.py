from datetime import datetime

from pydantic import BaseModel

from app.core.enums import (
    AllowedAction,
    ApplicationCloseReason,
    ApplicationStatus,
    ErrorCode,
    ReportHandleStatus,
    ReviewRating,
    TaskStatus,
    TaskVisibility,
    UserRole,
    ViewerRole,
)


class TaskPublicOut(BaseModel):
    """Public task DTO — intentionally excludes poster_contact at the type level."""

    id: int
    poster_id: int
    poster_nickname: str
    game_option_id: int
    game_name: str
    server_name: str
    title: str
    description: str
    reward_note: str
    status: TaskStatus
    visibility: TaskVisibility
    reopen_count: int
    created_at: datetime
    updated_at: datetime


class MatchedContactOut(BaseModel):
    """Contact DTO constructed only after strict authorization for matched parties."""

    poster_contact: str
    booster_contact: str


class TaskOwnApplicationSummaryOut(BaseModel):
    """Viewer's own latest application summary on this task (never another user's)."""

    id: int
    status: ApplicationStatus
    close_reason: ApplicationCloseReason | None = None
    pitch_message: str
    created_at: datetime


class TaskReviewSummaryOut(BaseModel):
    id: int
    reviewer_id: int
    reviewer_nickname: str
    rating: ReviewRating
    comment: str
    created_at: datetime


class TaskDetailCapabilitiesOut(BaseModel):
    """Frozen capability contract returned by GET /tasks/{id}."""

    task: TaskPublicOut
    viewer_role: ViewerRole
    allowed_actions: list[AllowedAction]
    matched_contact: MatchedContactOut | None = None
    matched_booster_id: int | None = None
    matched_booster_nickname: str | None = None
    my_application: TaskOwnApplicationSummaryOut | None = None
    counterparty_is_banned: bool = False
    my_review_submitted: bool = False
    task_reviews: list[TaskReviewSummaryOut] = []


class ContractsSnapshotOut(BaseModel):
    """Exposes frozen V1.1 enums, state transitions, and invariant thresholds in OpenAPI."""

    api_version: str
    user_roles: list[UserRole]
    task_statuses: list[TaskStatus]
    task_visibilities: list[TaskVisibility]
    application_statuses: list[ApplicationStatus]
    application_close_reasons: list[ApplicationCloseReason]
    review_ratings: list[ReviewRating]
    report_handle_statuses: list[ReportHandleStatus]
    viewer_roles: list[ViewerRole]
    allowed_actions: list[AllowedAction]
    error_codes: list[ErrorCode]
    task_transitions: dict[TaskStatus, list[TaskStatus]]
    application_transitions: dict[ApplicationStatus, list[ApplicationStatus]]
    max_task_reopen_count: int
    auto_hide_report_threshold: int
    report_account_min_age_hours: int
