from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import TaskStatus, TaskVisibility
from app.schemas.common import PageMeta
from app.schemas.contract import TaskPublicOut


class GameOptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    game_name: str
    server_name: str
    sort_order: int


class TaskCreateRequest(BaseModel):
    game_option_id: int = Field(gt=0)
    title: str = Field(min_length=4, max_length=120)
    description: str = Field(min_length=10, max_length=3000)
    reward_note: str = Field(min_length=1, max_length=120)
    poster_contact: str = Field(min_length=3, max_length=120)
    accepted_disclaimer: Literal[True] = Field(description="发单前必须勾选免责与防诈骗告知")
    turnstile_token: str | None = Field(default=None, max_length=2048)

    @field_validator("title", "description", "reward_note", "poster_contact")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned


class TaskUpdateRequest(BaseModel):
    game_option_id: int | None = Field(default=None, gt=0)
    title: str | None = Field(default=None, min_length=4, max_length=120)
    description: str | None = Field(default=None, min_length=10, max_length=3000)
    reward_note: str | None = Field(default=None, min_length=1, max_length=120)
    poster_contact: str | None = Field(default=None, min_length=3, max_length=120)

    @field_validator("title", "description", "reward_note", "poster_contact")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned

    @model_validator(mode="after")
    def ensure_at_least_one_field(self) -> "TaskUpdateRequest":
        if all(
            v is None
            for v in (
                self.game_option_id,
                self.title,
                self.description,
                self.reward_note,
                self.poster_contact,
            )
        ):
            raise ValueError("请至少修改一个字段")
        return self


class TaskEditDraftOut(BaseModel):
    """Owner-only editable payload for an OPEN & VISIBLE task."""

    id: int
    game_option_id: int
    title: str
    description: str
    reward_note: str
    poster_contact: str
    status: TaskStatus
    visibility: TaskVisibility


class TaskListOut(BaseModel):
    items: list[TaskPublicOut]
    meta: PageMeta
