from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.enums import ErrorCode


class ErrorResponse(BaseModel):
    code: ErrorCode
    message: str
    request_id: str
    details: Any = None


class PageMeta(BaseModel):
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    app_name: str
    env: str
    version: str


class ReadyResponse(BaseModel):
    status: Literal["ready", "degraded"]
    database: Literal["ok", "error"]
    database_dialect: Literal["mysql"]
    detail: str | None = None
