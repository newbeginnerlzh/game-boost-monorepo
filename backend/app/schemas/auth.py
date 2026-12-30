from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import UserRole


class RegisterRequest(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9_]+$",
        description="登录用户名（3-32位字母、数字或下划线）",
    )
    nickname: str = Field(min_length=2, max_length=32, description="站内展示昵称")
    password: str = Field(min_length=8, max_length=64, description="登录密码（至少8位）")
    invite_code: str | None = Field(default=None, max_length=64)
    turnstile_token: str | None = Field(default=None, max_length=2048)

    @field_validator("username", "nickname")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空白字符")
        return cleaned


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=64)


class UserMeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    role: UserRole
    completed_as_poster: int
    completed_as_booster: int
    good_review_count: int
    bad_review_count: int
    created_at: datetime


class AuthTokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserMeOut


class PublicConfigOut(BaseModel):
    invite_code_required: bool
    turnstile_enabled: bool


class UpdateNicknameRequest(BaseModel):
    nickname: str = Field(min_length=2, max_length=32, description="新的站内展示昵称")

    @field_validator("nickname")
    @classmethod
    def strip_nickname(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("展示昵称至少需要 2 个有效字符")
        return cleaned


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=64)
