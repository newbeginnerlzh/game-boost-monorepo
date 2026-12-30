from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.enums import (
    AuditActorType,
    ReportHandleStatus,
    TaskStatus,
    TaskVisibility,
    UserRole,
)
from app.schemas.common import PageMeta


class CreateReportRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("举报理由至少需要 5 个字符")
        return cleaned


class ReportSubmitOut(BaseModel):
    id: int
    target_task_id: int
    reporter_id: int
    reason: str
    reporter_account_age_ok: bool
    handle_status: ReportHandleStatus
    auto_hidden_triggered: bool
    created_at: datetime


class AdminActionNoteRequest(BaseModel):
    note: str = Field(default="", max_length=300)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str) -> str:
        return value.strip()


class AdminReportItemOut(BaseModel):
    id: int
    target_task_id: int
    task_title: str
    task_status: TaskStatus
    task_visibility: TaskVisibility
    poster_id: int
    poster_nickname: str
    reporter_id: int
    reporter_nickname: str
    reporter_account_age_ok: bool
    reason: str
    handle_status: ReportHandleStatus
    valid_pending_report_count: int
    handled_by: int | None = None
    handled_at: datetime | None = None
    created_at: datetime


class AdminReportListOut(BaseModel):
    items: list[AdminReportItemOut]
    meta: PageMeta


class AdminUserItemOut(BaseModel):
    id: int
    username: str
    nickname: str
    role: UserRole
    is_banned: bool
    completed_as_poster: int
    completed_as_booster: int
    good_review_count: int
    bad_review_count: int
    cancel_after_match_count: int
    created_at: datetime


class AdminUserListOut(BaseModel):
    items: list[AdminUserItemOut]
    meta: PageMeta


class AdminActionResultOut(BaseModel):
    ok: bool = True
    message: str
    affected_count: int = 0


class AuditLogItemOut(BaseModel):
    id: int
    actor_id: int | None = None
    actor_nickname: str | None = None
    actor_type: AuditActorType
    action: str
    target_type: str
    target_id: int
    detail: dict[str, Any] | None = None
    request_id: str | None = None
    created_at: datetime


class AuditLogListOut(BaseModel):
    items: list[AuditLogItemOut]
    meta: PageMeta


class AdminGameOptionOut(BaseModel):
    id: int
    game_name: str
    server_name: str
    is_active: bool
    sort_order: int
    task_count: int
    created_at: datetime


class AdminGameCreateRequest(BaseModel):
    game_name: str = Field(min_length=1, max_length=64)
    server_name: str = Field(min_length=1, max_length=64)
    sort_order: int = Field(default=100, ge=0, le=9999)
    is_active: bool = True

    @field_validator("game_name", "server_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("名称不能为空白字符")
        return cleaned


class AdminGameUpdateRequest(BaseModel):
    game_name: str | None = Field(default=None, min_length=1, max_length=64)
    server_name: str | None = Field(default=None, min_length=1, max_length=64)
    sort_order: int | None = Field(default=None, ge=0, le=9999)
    is_active: bool | None = None

    @field_validator("game_name", "server_name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("名称不能为空白字符")
        return cleaned

    @model_validator(mode="after")
    def require_any_change(self) -> "AdminGameUpdateRequest":
        if all(
            v is None for v in (self.game_name, self.server_name, self.sort_order, self.is_active)
        ):
            raise ValueError("请至少提供一项修改")
        return self
