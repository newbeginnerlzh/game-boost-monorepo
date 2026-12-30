from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import (
    ApplicationCloseReason,
    ApplicationStatus,
    TaskStatus,
    TaskVisibility,
)
from app.schemas.common import PageMeta
from app.schemas.contract import TaskPublicOut


class ApplyTaskRequest(BaseModel):
    applicant_contact: str = Field(min_length=3, max_length=120)
    pitch_message: str = Field(min_length=4, max_length=500)

    @field_validator("applicant_contact", "pitch_message")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned


class AcceptApplicationRequest(BaseModel):
    application_id: int = Field(gt=0)


class ApplicationSelfOut(BaseModel):
    """Applicant's own application record (excludes other users' private data)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: int
    applicant_id: int
    pitch_message: str
    status: ApplicationStatus
    close_reason: ApplicationCloseReason | None = None
    created_at: datetime
    updated_at: datetime


class PosterApplicationItemOut(BaseModel):
    """Application item visible to the poster — strictly excludes applicant_contact."""

    id: int
    task_id: int
    applicant_id: int
    applicant_nickname: str
    applicant_completed_as_booster: int
    applicant_good_review_count: int
    applicant_bad_review_count: int
    pitch_message: str
    status: ApplicationStatus
    close_reason: ApplicationCloseReason | None = None
    created_at: datetime


class MyTaskItemOut(BaseModel):
    task: TaskPublicOut
    pending_application_count: int
    matched_booster_nickname: str | None = None


class MyTaskListOut(BaseModel):
    items: list[MyTaskItemOut]
    meta: PageMeta


class MyApplicationItemOut(BaseModel):
    id: int
    task_id: int
    task_title: str
    game_name: str
    server_name: str
    reward_note: str
    task_status: TaskStatus
    task_visibility: TaskVisibility
    poster_nickname: str
    pitch_message: str
    status: ApplicationStatus
    close_reason: ApplicationCloseReason | None = None
    created_at: datetime
    updated_at: datetime


class MyApplicationListOut(BaseModel):
    items: list[MyApplicationItemOut]
    meta: PageMeta
