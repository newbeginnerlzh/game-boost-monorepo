import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_ROOT_DIR / ".env", _BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "Game Boost Matchmaking Platform"
    APP_ENV: Literal["development", "test", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = (
        "mysql+aiomysql://root:dev_root_password@127.0.0.1:3306/game_boost_dev?charset=utf8mb4"
    )
    TEST_DATABASE_URL: str = (
        "mysql+aiomysql://root:dev_root_password@127.0.0.1:3306/game_boost_test?charset=utf8mb4"
    )
    DATABASE_SSL_REQUIRED: bool = False

    SECRET_KEY: str = "dev-only-change-this-to-a-long-random-secret-key-min-32-chars"
    # Fernet key(s), comma-separated for rotation; required explicitly in production
    CONTACT_ENCRYPTION_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080
    ADMIN_TOKEN_EXPIRE_MINUTES: int = 240

    INVITE_CODE_REQUIRED: bool = True
    DEFAULT_INVITE_CODE: str = "V1-BETA-2026"
    TURNSTILE_ENABLED: bool = False
    TURNSTILE_SECRET_KEY: str = ""

    # Proxy & Request Hardening
    TRUSTED_PROXY_COUNT: int = 0
    MAX_REQUEST_BODY_BYTES: int = 65536
    MAX_POSTER_CANCEL_AFTER_MATCH: int = 5

    # Sliding-window rate limiting (single-process in-memory; keep 1 worker on free tier)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_MAX_BUCKETS: int = 10000
    RATE_LIMIT_LOGIN_PER_MIN: int = 10
    RATE_LIMIT_LOGIN_USER_PER_MIN: int = 8
    RATE_LIMIT_REGISTER_PER_MIN: int = 20
    RATE_LIMIT_TASK_CREATE_PER_MIN: int = 10
    RATE_LIMIT_TASK_EDIT_PER_MIN: int = 20
    RATE_LIMIT_APPLY_PER_MIN: int = 20
    RATE_LIMIT_SEARCH_PER_MIN: int = 30
    RATE_LIMIT_PROFILE_PER_MIN: int = 60
    RATE_LIMIT_REPORT_PER_DAY: int = 10

    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    SEED_ADMIN_USERNAME: str = "admin"
    SEED_ADMIN_PASSWORD: str = "ChangeMe123!"
    SEED_ADMIN_NICKNAME: str = "系统管理员"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                parsed = json.loads(stripped)
                if not isinstance(parsed, list):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of strings")
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def sync_database_url(self) -> str:
        """Return PyMySQL connection URL for synchronous Alembic migrations."""
        return self.DATABASE_URL.replace("mysql+aiomysql://", "mysql+pymysql://", 1)

    @property
    def sync_test_database_url(self) -> str:
        return self.TEST_DATABASE_URL.replace("mysql+aiomysql://", "mysql+pymysql://", 1)


@lru_cache
def get_settings() -> Settings:
    return Settings()
