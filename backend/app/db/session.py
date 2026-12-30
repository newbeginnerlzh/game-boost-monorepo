import ssl
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


def create_engine_from_url(
    database_url: str,
    *,
    echo: bool = False,
    ssl_required: bool = False,
) -> AsyncEngine:
    connect_args: dict[str, object] = {}
    if ssl_required:
        connect_args["ssl"] = ssl.create_default_context()
    return create_async_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args=connect_args,
    )


_settings = get_settings()
engine: AsyncEngine = create_engine_from_url(
    _settings.DATABASE_URL,
    echo=_settings.DEBUG and _settings.APP_ENV == "development",
    ssl_required=_settings.DATABASE_SSL_REQUIRED,
)
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session


async def ping_db(target_engine: AsyncEngine | None = None) -> tuple[bool, str | None]:
    active_engine = target_engine or engine
    try:
        async with active_engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            ok = result.scalar() == 1
            return ok, None if ok else "Unexpected ping response"
    except Exception as exc:
        return False, type(exc).__name__
